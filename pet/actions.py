"""动作注册表：菜单、时长、表情、动作模板与图标特效。"""
from __future__ import annotations

from dataclasses import dataclass

GROUPS = (
    ("daily", "日常"),
    ("social", "互动"),
    ("talent", "才艺"),
    ("mood", "小情绪"),
)


@dataclass(frozen=True)
class ActionSpec:
    id: str
    label: str
    group: str
    duration: float
    expression: str = "neutral"
    motion: str = ""
    effect: str = ""
    raise_arm: bool = False
    priority: int = 10
    interruptible: bool = True
    blend_in: float = 0.15
    blend_out: float = 0.18


# RigMotion 里实现的程序化 secondary motion（空字符串表示只用关键帧）。
SUPPORTED_MOTIONS = frozenset(
    {"", "nod", "shake", "sway", "bounce", "lean", "hands_face", "clap", "dance", "pace"}
)

# 任务/提醒事件对应的动作；None 表示只说话、不播动作。
# 现在只有挥手 / 鼓掌 / 深呼吸有整身逐帧动画，提醒只保留这三个里语义对得上的，
# 其余一律回到"只说话"，不再播看不出变化的骨架动作。
ALERT_ACTIONS: dict[str, str | None] = {
    "pomo_start": None,
    "pomo_break": None,
    "pomo_end": "clap",
    "pomo_break_end": "wave",
    "pomo_missed": None,
    "pomo_stop": None,
    "hourly": None,
    "sit": None,
    "water": None,
    "meal": None,
    "both": None,
}

# 右键菜单只列这三个真正会动的动作；其余 spec 保留给待机小动作与专注循环使用。
MENU_ACTIONS = ("wave", "clap", "breathe")


LEGACY_ACTIONS = (
    ActionSpec("stretch", "伸个懒腰", "daily", 2.2, "happy", effect="sparkle", raise_arm=True),
    ActionSpec("look", "东张西望", "daily", 2.4, "confused", effect="question"),
    ActionSpec("wave", "招招手", "social", 2.0, "wink", effect="sparkle", raise_arm=True),
    ActionSpec("yawn", "打个哈欠", "daily", 2.4, "sleepy", effect="zzz"),
    ActionSpec("drink", "喝口水", "daily", 3.2, "expect", effect="drop"),
    ActionSpec("eat", "吃点心", "daily", 3.0, "happy", effect="sparkle"),
    ActionSpec(
        "umbrella", "撑会儿伞", "daily", 4.0, "shy", effect="drop", raise_arm=True,
        priority=20, interruptible=False,
    ),
    ActionSpec(
        "read", "看会儿书", "talent", 4.0, "expect", effect="dots",
        priority=20, interruptible=False,
    ),
)

NEW_ACTIONS = (
    ActionSpec("comb", "梳梳头", "daily", 2.6, "happy", "hands_face", "sparkle"),
    ActionSpec("wash_face", "洗把脸", "daily", 2.4, "neutral", "hands_face", "drop"),
    ActionSpec("brush_teeth", "刷刷牙", "daily", 2.8, "neutral", "hands_face", "bubble"),
    ActionSpec("tidy_collar", "理理衣领", "daily", 2.0, "shy", "hands_face", "sparkle"),
    ActionSpec("pat_dust", "拍拍灰", "daily", 2.2, "neutral", "bounce", "dust"),
    ActionSpec("look_around", "左右张望", "daily", 2.6, "confused", "sway", "question"),
    ActionSpec("tiptoe", "踮踮脚", "daily", 1.8, "happy", "bounce", "sparkle"),
    ActionSpec("march", "原地踏步", "daily", 3.0, "happy", "pace", "dust"),
    ActionSpec("wave_both", "挥挥双手", "social", 2.2, "wink", "", "sparkle", True),
    ActionSpec("heart_hands", "比个心", "social", 2.4, "heart", "hands_face", "heart"),
    ActionSpec("thumbs_up", "点个赞", "social", 1.8, "happy", "", "sparkle"),
    ActionSpec("v_sign", "比个耶", "social", 1.8, "wink", "", "sparkle", True),
    ActionSpec("head_pat", "摸摸头", "social", 2.4, "shy", "hands_face", "heart"),
    ActionSpec("clap", "鼓鼓掌", "social", 2.0, "happy", "clap", "note"),
    ActionSpec("point", "指一指", "social", 2.0, "expect", "", "arrow", True),
    ActionSpec("sing", "唱首歌", "talent", 3.4, "happy", "sway", "note"),
    ActionSpec(
        "dance", "跳个舞", "talent", 3.6, "happy", "dance", "note",
        priority=20, interruptible=False,
    ),
    ActionSpec("draw", "画个画", "talent", 3.6, "expect", "hands_face", "sparkle"),
    ActionSpec("write", "写写字", "talent", 3.4, "expect", "hands_face", "sparkle"),
    ActionSpec("type", "敲键盘", "talent", 3.0, "expect", "hands_face", "dots"),
    ActionSpec(
        "phone", "看手机", "talent", 4.0, "neutral", "hands_face", "dots",
        priority=20, interruptible=False,
    ),
    ActionSpec("hum", "哼个调", "talent", 3.0, "happy", "sway", "music"),
    ActionSpec("think", "想一想", "mood", 2.8, "confused", "sway", "question"),
    ActionSpec("breathe", "深呼吸", "mood", 3.0, "neutral", effect="cloud"),
    ActionSpec("sigh", "叹口气", "mood", 2.6, "sleepy", "nod", "cloud"),
    ActionSpec("giggle", "偷着乐", "mood", 2.2, "happy", "bounce", "note"),
    ActionSpec("shy", "有点害羞", "mood", 2.6, "shy", "sway", "blush"),
    ActionSpec("pout", "鼓鼓嘴", "mood", 2.2, "pout", "lean", "puff"),
    ActionSpec("surprise", "吓一跳", "mood", 1.6, "surprised", "bounce", "exclaim"),
    ActionSpec("sleepy_nod", "打瞌睡", "mood", 3.0, "sleepy", "nod", "zzz"),
    ActionSpec("wish", "许个愿", "mood", 3.2, "sparkle", "hands_face", "star"),
)

WALK_ACTION = ActionSpec("walk", "走两步", "daily", 4.0, "happy", "pace", "dust")

ALL_ACTIONS = {
    spec.id: spec for spec in (*LEGACY_ACTIONS, *NEW_ACTIONS, WALK_ACTION)
}


def menu_groups() -> list[tuple[str, list[ActionSpec]]]:
    """菜单分组：只包含有整身动画的动作，空分组直接不出现。"""
    result = []
    for key, label in GROUPS:
        items = [
            spec
            for spec in ALL_ACTIONS.values()
            if spec.group == key and spec.id in MENU_ACTIONS
        ]
        if items:
            result.append((label, items))
    return result


def raise_arm_actions() -> set[str]:
    return {spec.id for spec in ALL_ACTIONS.values() if spec.raise_arm}
