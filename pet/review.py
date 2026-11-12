"""每日陪伴小结：把 memory 里的数字算成一张小卡。

气泡说一句话（opening），卡片展示今天的四项、认识天数、亲密度和最近 7 天。
只在手动打开时出现，不联网、不截图、不写第二个文件。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .bubble import BG, BORDER, FONT_FAMILY, TEXT
from .lines.review import closing as closing_line
from .lines.review import is_fresh, opening as opening_line
from .memory import Memory
from .persona import postprocess
from .win_effects import apply_clean_window

CARD_WIDTH = 320
CARD_HEIGHT = 280
MARGIN = 18.0
WEEK_DAYS = 7

MUTED = "#8A8375"
TRACK = "#E4DCD0"
BAR_PAST = "#C9B39F"
DIVIDER = "#D9CFC3"
WEEKDAY = "一二三四五六日"


def fit_text(text: str, point_size: float, width: float) -> str:
    """按字号量宽度，超了就省略号截断——卡片里所有文字都走这里。"""
    font = QFont(FONT_FAMILY)
    font.setPointSizeF(point_size)
    return QFontMetricsF(font).elidedText(text, Qt.ElideRight, width)


def duration_text(seconds: float) -> str:
    minutes = int(seconds // 60)
    if seconds <= 0:
        return "0 分钟"
    if minutes <= 0:
        return "不到 1 分钟"
    hours, rest = divmod(minutes, 60)
    if hours <= 0:
        return f"{minutes} 分钟"
    return f"{hours} 小时" if rest == 0 else f"{hours} 小时 {rest} 分钟"


def minutes_cell(seconds: float) -> str:
    minutes = int(seconds // 60)
    if seconds > 0 and minutes == 0:
        return "<1分"
    hours, rest = divmod(minutes, 60)
    if hours <= 0:
        return f"{minutes}分"
    return f"{hours}时" if rest == 0 else f"{hours}时{rest:02d}"


def streak_days(memory: Memory, now: float) -> int:
    days = set(memory.days_seen)
    cursor = datetime.fromtimestamp(now).date()
    if cursor.isoformat() not in days:
        cursor -= timedelta(days=1)
    count = 0
    while cursor.isoformat() in days:
        count += 1
        cursor -= timedelta(days=1)
    return count


@dataclass(frozen=True)
class ReviewData:
    date_label: str
    days_known: int
    streak: int
    relationship: str
    affection: int
    minutes: int
    minutes_label: str
    pats: int
    pokes: int
    chats: int
    focus: int
    week_minutes: list[int]
    week_labels: list[str]
    week_total_minutes: int
    week_average: int
    week_pats: int
    week_pokes: int
    week_chats: int
    week_focus: int
    week_line: str
    today_line: str
    empty: bool
    opening: str
    closing: str


def summarize(memory: Memory, now: float) -> ReviewData:
    stats = memory.day(now)
    days = memory.recent_days(now, WEEK_DAYS)
    week_seconds = sum(day.seconds for _, day in days)
    week_pats = sum(day.pats for _, day in days)
    week_pokes = sum(day.pokes for _, day in days)
    week_chats = sum(day.chats for _, day in days)
    week_focus = sum(day.focus for _, day in days)
    active = [day for _, day in days if day.seconds > 0]
    week_average = int(week_seconds // 60) // max(1, len(active))
    empty = is_fresh(stats)

    if week_seconds <= 0 and week_pats + week_pokes + week_chats + week_focus == 0:
        week_line = "7 天：还没有记录"
    else:
        week_line = (
            f"7 天：{duration_text(week_seconds)} · 摸头 {week_pats} 次 · "
            f"戳 {week_pokes} 次 · 专注 {week_focus} 次"
        )

    moment = datetime.fromtimestamp(now)
    date_label = f"{moment.month} 月 {moment.day} 日 · 周{WEEKDAY[moment.weekday()]}"
    return ReviewData(
        date_label=date_label,
        days_known=memory.days_known,
        streak=streak_days(memory, now),
        relationship=memory.relationship_label,
        affection=max(0, min(100, int(memory.affection))),
        minutes=int(stats.seconds // 60),
        minutes_label=minutes_cell(stats.seconds),
        pats=int(stats.pats),
        pokes=int(stats.pokes),
        chats=int(stats.chats),
        focus=int(stats.focus),
        week_minutes=[int(day.seconds // 60) for _, day in days],
        week_labels=[WEEKDAY[date.fromisoformat(key).weekday()] for key, _ in days],
        week_total_minutes=int(week_seconds // 60),
        week_average=week_average,
        week_pats=int(week_pats),
        week_pokes=int(week_pokes),
        week_chats=int(week_chats),
        week_focus=int(week_focus),
        week_line=week_line,
        today_line=(
            f"今天：陪我 {duration_text(stats.seconds)} · 摸头 {stats.pats} 次 · "
            f"戳 {stats.pokes} 次 · 对话 {stats.chats} 次 · 专注 {stats.focus} 次"
        ),
        empty=empty,
        opening=postprocess(opening_line(stats, now), memory, now),
        closing=postprocess(closing_line(stats, now), memory, now),
    )


class ReviewCard(QWidget):
    """贴着宠物的小结卡：不抢焦点，点一下自己关掉。"""

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.NoDropShadowWindowHint
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.NoFocus)
        self.setFixedSize(CARD_WIDTH, CARD_HEIGHT)
        self._data: ReviewData | None = None

    @property
    def data(self) -> ReviewData | None:
        return self._data

    def show_review(self, data: ReviewData) -> None:
        self._data = data
        self.setToolTip(data.today_line)
        self.update()
        self.show()
        self.raise_()

    def move_near(self, pet_rect, screen_rect) -> None:
        width = self.width()
        height = self.height()
        margin = 8
        left = pet_rect.center().x() - width // 2
        top = pet_rect.top() + 18 - height
        if top < screen_rect.top() + margin:
            top = pet_rect.top() + 304 + 6
        left = max(screen_rect.left() + margin, min(left, screen_rect.right() - width - margin))
        top = max(screen_rect.top() + margin, min(top, screen_rect.bottom() - height - margin))
        self.move(int(left), int(top))

    def mousePressEvent(self, event) -> None:
        self.hide()
        event.accept()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_clean_window(int(self.winId()))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 0))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.setPen(QPen(QColor(BORDER), 1.5))
        painter.setBrush(QColor(BG))
        painter.drawRoundedRect(
            QRectF(0.75, 0.75, CARD_WIDTH - 1.5, CARD_HEIGHT - 1.5), 12, 12
        )
        if self._data is None:
            return
        self._draw_content(painter, self._data)

    def _draw_content(self, painter: QPainter, data: ReviewData) -> None:
        content_width = CARD_WIDTH - MARGIN * 2

        self._text(painter, "今天的小橘", MARGIN, 14, content_width, 11, TEXT)
        self._text(
            painter, data.date_label, MARGIN, 14, content_width, 8.5, MUTED, Qt.AlignRight
        )
        painter.setPen(QPen(QColor(DIVIDER), 1.0))
        painter.drawLine(QPointF(MARGIN, 42), QPointF(CARD_WIDTH - MARGIN, 42))

        badge_w, badge_h = 50.0, 20.0
        badge_x = CARD_WIDTH - MARGIN - badge_w
        painter.setPen(QPen(QColor(BORDER), 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(QRectF(badge_x, 48, badge_w, badge_h), 10, 10)
        self._text(
            painter, data.relationship, badge_x, 48, badge_w, 8.5, BORDER, Qt.AlignHCenter
        )
        self._text(
            painter,
            f"认识第 {data.days_known} 天 · 连续 {data.streak} 天",
            MARGIN,
            48,
            badge_x - MARGIN - 6,
            9,
            TEXT,
        )

        self._text(painter, f"亲密度 {data.affection} / 100", MARGIN, 74, content_width, 9, TEXT)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(TRACK))
        painter.drawRoundedRect(QRectF(MARGIN, 94, content_width, 6), 3, 3)
        fill = content_width * data.affection / 100.0
        if fill > 0:
            painter.setBrush(QColor(BORDER))
            painter.drawRoundedRect(QRectF(MARGIN, 94, fill, 6), 3, 3)

        columns = (
            ("陪伴", data.minutes_label),
            ("摸头", str(data.pats)),
            ("对话", str(data.chats)),
            ("专注", str(data.focus)),
        )
        column_width = content_width / 4
        for index, (label, value) in enumerate(columns):
            x = MARGIN + column_width * index
            self._text(painter, value, x, 106, column_width, 12.5, TEXT, Qt.AlignHCenter)
            self._text(painter, label, x, 126, column_width, 8, MUTED, Qt.AlignHCenter)

        self._draw_week(painter, data)

        self._text(painter, data.week_line, MARGIN, 214, content_width, 8.5, TEXT)
        self._text(painter, data.closing, MARGIN, 234, content_width, 9.5, TEXT, Qt.AlignHCenter)
        self._text(
            painter, "只记在这台电脑上", MARGIN, 256, content_width, 8, MUTED, Qt.AlignHCenter
        )

    def _draw_week(self, painter: QPainter, data: ReviewData) -> None:
        content_width = CARD_WIDTH - MARGIN * 2
        baseline = 192.0
        max_height = 34.0
        slot = content_width / WEEK_DAYS
        peak = max(data.week_minutes) if data.week_minutes else 0

        painter.setPen(QPen(QColor(TRACK), 1.0))
        painter.drawLine(QPointF(MARGIN, baseline), QPointF(CARD_WIDTH - MARGIN, baseline))
        painter.setPen(Qt.NoPen)

        last = len(data.week_minutes) - 1
        for index, minutes in enumerate(data.week_minutes):
            if peak > 0 and minutes > 0:
                height = max(3.0, max_height * minutes / peak)
                x = MARGIN + slot * index + (slot - 16) / 2
                painter.setBrush(QColor(BORDER if index == last else BAR_PAST))
                painter.drawRoundedRect(QRectF(x, baseline - height, 16, height), 2.5, 2.5)
        for index, label in enumerate(data.week_labels):
            x = MARGIN + slot * index
            color = BORDER if index == last else MUTED
            self._text(painter, label, x, 194, slot, 8, color, Qt.AlignHCenter)

    def _text(
        self,
        painter: QPainter,
        text: str,
        x: float,
        top: float,
        width: float,
        point_size: float,
        color: str,
        align=Qt.AlignLeft,
    ) -> None:
        font = QFont(FONT_FAMILY)
        font.setPointSizeF(point_size)
        metrics = QFontMetricsF(font)
        fitted = fit_text(text, point_size, width)
        painter.setFont(font)
        painter.setPen(QPen(QColor(color)))
        text_width = metrics.horizontalAdvance(fitted)
        draw_x = x
        if align & Qt.AlignHCenter:
            draw_x = x + (width - text_width) / 2
        elif align & Qt.AlignRight:
            draw_x = x + width - text_width
        painter.drawText(QPointF(draw_x, top + metrics.ascent()), fitted)
