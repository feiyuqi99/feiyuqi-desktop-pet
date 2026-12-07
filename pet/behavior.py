from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass
from datetime import datetime

from .actions import ALL_ACTIONS
from .animation import BODY, FACE, FEET, HAND, HEAD, SKIRT

IDLE = "idle"
WANDER = "wander"
DRAG = "drag"
POKE = "poke"
PET = "pet"
ANNOYED = "annoyed"
NAP = "nap"
SLEEP = "sleep"
FALL = "fall"
ACTION = "action"

SQUASH_ATTACK = 0.22
MUSIC_LEAN_BASE = 0.35
MUSIC_LEAN_ENERGY = 0.35

PART_EVENTS = {
    HEAD: "pet",
    FACE: "face_poke",
    BODY: "click",
    HAND: "high_five",
    SKIRT: "skirt",
    FEET: "feet",
}
PART_MODES = {HEAD: PET, FACE: PET, BODY: POKE, HAND: PET, SKIRT: ANNOYED, FEET: POKE}
PART_EXPRESSIONS = {
    HEAD: "heart",
    FACE: "blush",
    BODY: "neutral",
    HAND: "sparkle",
    SKIRT: "annoyed",
    FEET: "surprised",
}


@dataclass
class BehaviorContext:
    now: float
    time_band: str
    activity: str
    idle_seconds: float
    quiet: bool
    mood: int
    gap: float = 0.0
    pet_x: float = 0.0
    screen_left: float = 0.0
    screen_right: float = 1920.0
    music_active: bool = False
    music_energy: float = 0.0
    music_pulse: float = 0.0
    music_tempo: float = 0.0
    ambient: str = ""


@dataclass
class PetState:
    mode: str = IDLE
    frame: str = "idle"
    facing: int = 1
    bob: float = 0.0
    tilt: float = 0.0
    scale: float = 1.0
    zzz: bool = False
    move_speed: float = 0.0
    expression: str = "neutral"
    hop: float = 0.0
    squash_x: float = 1.0
    squash_y: float = 1.0
    note: bool = False
    music_phase: float = 0.0
    music_energy: float = 0.0
    action: str = ""
    prop: str = ""
    action_progress: float = 0.5
    action_scale: float = 1.0
    ambient: str = ""


@dataclass
class Action:
    kind: str
    event: str = ""


class Behavior:
    def __init__(self, rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()
        self.mode = IDLE
        self.mode_until = 0.0
        self.annoyed_until = 0.0
        self.blink_until = 0.0
        self.blink_again_at = 0.0
        self.next_blink = 0.0
        self.next_wander = 0.0
        self.wander_until = 0.0
        self.wander_target = 0.0
        self.wander_pause_at = 0.0
        self.wander_pause_until = 0.0
        self.next_micro = 0.0
        self.micro_until = 0.0
        self.micro_kind = ""
        self.poke_times: deque[float] = deque()
        self.last_input = 0.0
        self.last_tick = 0.0
        self.was_away = False
        self.was_away_long = False
        self.stretch_until = 0.0
        self.wobble_until = 0.0
        self.drag_tilt = 0.0
        self.drag_vy = 0.0
        self.drag_started_at = 0.0
        self.drag_holder_notified = False
        self.music_hop_at = -100.0
        self.music_phase = 0.0
        self.music_tempo = 90.0
        self.last_activity = "other"
        self.pending: list[Action] = []
        self.expression = "neutral"
        self.expression_until = 0.0
        self.say_times = 0
        self.next_lonely = 0.0
        self.action_kind = ""
        self.action_until = 0.0
        self.action_started_at = 0.0
        self.action_scale = 1.0
        self.action_expression = ""
        self.action_durations = {
            spec.id: spec.duration for spec in ALL_ACTIONS.values()
        }
        self.action_specs = ALL_ACTIONS
        self.walk_dir = 1
        self.action_props = {
            "drink",
            "eat",
            "umbrella",
            "read",
            "comb",
            "brush_teeth",
            "draw",
            "write",
            "type",
            "phone",
            "wish",
        }
        self.hop_started = 0.0
        self.hop_until = 0.0
        self.hop_height = 0.0
        self.squash_until = 0.0
        self.squash_started_at = 0.0

    def _ensure_timers(self, now: float) -> None:
        if self.next_blink <= 0:
            self.next_blink = now + self.rng.uniform(2, 5)
            self.next_wander = now + self.rng.uniform(30, 90)
            self.next_micro = now + self.rng.uniform(20, 50)
            self.next_lonely = now + self.rng.uniform(900, 1800)
            self.last_input = now

    def _queue(self, event: str) -> None:
        self.pending.append(Action("speak", event))

    def drain(self) -> list[Action]:
        actions, self.pending = self.pending, []
        return actions

    def force_speak(self, event: str) -> None:
        self._queue(event)

    def interrupt(self) -> None:
        if self.mode == WANDER:
            self.mode = IDLE
            self.wander_pause_at = 0.0
            self.wander_pause_until = 0.0

    def set_drag_motion(self, vx: float, vy: float) -> None:
        target = max(-12.0, min(12.0, -vx * 0.02))
        self.drag_tilt += (target - self.drag_tilt) * 0.35
        self.drag_vy = vy

    def _set_expression(self, name: str, until: float) -> None:
        self.expression = name
        self.expression_until = until

    def express(self, name: str, now: float, seconds: float = 1.5) -> None:
        if self.mode in (SLEEP, NAP):
            return
        self._set_expression(name, now + seconds)

    def start_action(
        self, kind: str, now: float, quiet: bool = False, force: bool = False
    ) -> bool:
        if kind not in self.action_durations:
            return False
        if self.mode in (DRAG, FALL):
            return False
        spec = self.action_specs[kind]
        if self.mode == ACTION and not force:
            current = self.action_specs.get(self.action_kind)
            if current is not None:
                if not current.interruptible or spec.priority < current.priority:
                    return False
        if self.mode in (SLEEP, NAP):
            self.mode = IDLE
            self.stretch_until = now + 0.35
        self.mode = ACTION
        self.mode_until = 0.0
        self.action_kind = kind
        duration = spec.duration * self.rng.uniform(0.95, 1.05)
        self.action_scale = duration / max(0.05, spec.duration)
        self.action_started_at = now
        self.action_until = now + duration
        self.next_wander = now + self.rng.uniform(30, 90)
        self.next_micro = now + self.rng.uniform(20, 50)
        self.last_input = now
        self.action_expression = spec.expression
        if kind == "walk":
            self.walk_dir = 1 if self.rng.random() < 0.5 else -1
        self._set_expression(
            self.action_expression,
            now + duration,
        )
        if not quiet:
            self._queue(f"action_{kind}")
        return True

    def _hop(self, now: float, height: float = 9.0) -> None:
        self.hop_started = now
        self.hop_until = now + 0.5
        self.hop_height = height

    def _wake(self, now: float, greeting: str = "wake") -> None:
        self.mode = IDLE
        self.mode_until = 0.0
        self.stretch_until = now + 0.35
        self.next_wander = now + self.rng.uniform(30, 90)
        self._queue(greeting)

    def on_click(self, now: float, part: str = BODY) -> None:
        if self.mode in (DRAG, FALL):
            return
        self.last_input = now
        if self.mode == ANNOYED and now < self.annoyed_until:
            return
        while self.poke_times and now - self.poke_times[0] > 4.0:
            self.poke_times.popleft()
        self.poke_times.append(now)

        if part == SKIRT:
            self.mode = ANNOYED
            self.annoyed_until = now + 3.5
            self.mode_until = 0.0
            self.poke_times.clear()
            self._set_expression("annoyed", now + 2.2)
            self._queue("skirt")
            return

        if len(self.poke_times) >= 3:
            self.mode = ANNOYED
            self.annoyed_until = now + 8.0
            self.mode_until = 0.0
            self.poke_times.clear()
            self._set_expression("annoyed", now + 2.5)
            self._queue("annoyed")
            return

        self._set_expression(PART_EXPRESSIONS.get(part, "neutral"), now + 1.2)
        if len(self.poke_times) == 2:
            second = {FACE: "pout", HEAD: "shy", BODY: "confused"}.get(part)
            if second is not None:
                self._set_expression(second, now + 1.2)

        if self.mode in (NAP, SLEEP):
            self._wake(now, "wake")
            return

        self.mode = PART_MODES.get(part, POKE)
        self.mode_until = now + 1.2
        self.next_wander = now + self.rng.uniform(30, 90)
        self.next_micro = now + self.rng.uniform(20, 50)
        if part == FEET:
            self._hop(now, 9.0)
        elif part == HAND:
            self._hop(now, 7.0)
        elif part == HEAD and self.rng.random() < 0.3:
            self._hop(now, 6.0)
        self._queue(PART_EVENTS.get(part, "click"))

    def say(self, now: float) -> None:
        self.last_input = now
        if self.mode in (DRAG, FALL):
            return
        if self.mode in (NAP, SLEEP):
            self.mode = IDLE
            self.stretch_until = now + 0.35
        self.mode = POKE
        self.mode_until = now + 1.2
        self.next_wander = now + self.rng.uniform(30, 90)
        self.say_times += 1
        self._set_expression("wink" if self.say_times % 4 == 0 else "happy", now + 1.2)
        self._queue("talk")

    def on_double_click(self, now: float) -> None:
        if self.mode in (DRAG, FALL):
            return
        if self.mode == ANNOYED and now < self.annoyed_until:
            return
        self.last_input = now
        self.poke_times.clear()
        if self.mode in (NAP, SLEEP):
            self._wake(now, "wake")
            return
        self.mode = POKE
        self.mode_until = now + 1.4
        self.next_wander = now + self.rng.uniform(30, 90)
        self._hop(now, 9.0)
        self._set_expression("sparkle", now + 1.4)
        self._queue("double")

    def on_drag_start(self, now: float) -> None:
        self.last_input = now
        self.poke_times.clear()
        self.mode = DRAG
        self.mode_until = 0.0
        self.drag_tilt = 0.0
        self.drag_vy = 0.0
        self.drag_started_at = now
        self.drag_holder_notified = False
        self.hop_until = 0.0
        self._set_expression("surprised", now + 1.4)
        self._queue("drag_start")

    def on_drag_end(self, now: float, speed: float) -> None:
        self.mode = IDLE
        self.mode_until = now + 0.6
        self.last_input = now
        self.drag_tilt = 0.0
        self.next_wander = now + self.rng.uniform(30, 90)
        self.next_micro = now + self.rng.uniform(20, 50)
        if abs(speed) > 1500:
            self.wobble_until = now + 0.7
            self._set_expression("dizzy", now + 1.6)
            self._queue("drag_fast")
        else:
            self._queue("drag_end")

    def start_fall(self, now: float) -> None:
        self.mode = FALL
        self.mode_until = 0.0
        self.last_input = now
        self.poke_times.clear()
        self.hop_until = 0.0
        self.wobble_until = 0.0
        self.wander_pause_until = 0.0
        self._set_expression("surprised", now + 3.0)

    def land(self, now: float) -> None:
        self.mode = IDLE
        self.mode_until = 0.0
        self.squash_started_at = now
        self.squash_until = now + 0.65
        self.next_wander = now + self.rng.uniform(30, 90)
        self._set_expression("surprised", now + 0.6)
        if self.rng.random() < 0.35:
            self._queue("land")

    def tick(self, ctx: BehaviorContext) -> PetState:
        now = ctx.now
        dt = 0.0 if self.last_tick <= 0 else max(0.0, min(0.1, now - self.last_tick))
        self._ensure_timers(now)
        self.last_tick = now
        speed = 0.0
        facing = 1

        if ctx.idle_seconds >= 600:
            self.was_away = True
            if ctx.idle_seconds >= 1800:
                self.was_away_long = True
        elif ctx.idle_seconds < 5 and self.was_away:
            greeting = "greet_long" if self.was_away_long else "greet_return"
            self.was_away = False
            self.was_away_long = False
            if self.mode == NAP:
                self._wake(now, greeting)

        hour = datetime.fromtimestamp(now).hour
        if self.mode not in (FALL, DRAG):
            if self.mode in (IDLE, WANDER) and 2 <= hour < 6 and ctx.idle_seconds > 300:
                self.mode = SLEEP
                self.mode_until = 0.0
                speed = 0.0
            if self.mode == SLEEP and (not (2 <= hour < 6) or ctx.idle_seconds < 5):
                if ctx.idle_seconds < 5:
                    greeting = "greet_long" if ctx.gap >= 86400 else "greet_return" if ctx.gap >= 1800 else "wake"
                    self._wake(now, greeting)
                else:
                    self.mode = IDLE

            nap_threshold = 300 if ctx.mood < 30 else 600
            if self.mode in (IDLE, WANDER) and ctx.idle_seconds > nap_threshold:
                self.mode = NAP
                self.mode_until = 0.0
                speed = 0.0
            if self.mode == NAP and ctx.idle_seconds < 5:
                self._wake(now, "wake")

        if self.mode == ANNOYED and now >= self.annoyed_until:
            self.mode = IDLE
            self.next_wander = now + self.rng.uniform(30, 90)

        if self.mode in (PET, POKE) and now >= self.mode_until:
            self.mode = IDLE

        if self.mode == ACTION and now >= self.action_until:
            self.mode = IDLE
            self.action_kind = ""
            self.action_started_at = 0.0
            self.action_scale = 1.0
            self.action_expression = ""
            self.next_wander = now + self.rng.uniform(30, 90)

        if self.mode == ACTION and self.action_kind == "walk":
            speed = 55.0 * self.walk_dir

        if self.mode == WANDER:
            if ctx.quiet or ctx.idle_seconds > 600:
                self.mode = IDLE
                speed = 0.0
            elif now < self.wander_pause_until:
                speed = 0.0
            else:
                if self.wander_pause_at and now >= self.wander_pause_at:
                    self.wander_pause_until = now + 0.8
                    self.wander_pause_at = 0.0
                dx = self.wander_target - ctx.pet_x
                if abs(dx) < 4 or now >= self.wander_until:
                    self.mode = IDLE
                    speed = 0.0
                    self.next_wander = now + self.rng.uniform(30, 90)
                    if self.rng.random() < 0.15:
                        self._queue("wander_end")
                else:
                    facing = 1 if dx > 0 else -1
                    speed = 60.0 * facing

        if self.mode == IDLE and not ctx.quiet and now >= self.next_wander and ctx.idle_seconds < 300:
            low = max(ctx.screen_left + 20.0, ctx.screen_left)
            high = max(low + 40.0, ctx.screen_right - 20.0)
            self.wander_target = self.rng.uniform(low, high)
            self.wander_until = now + self.rng.uniform(3, 8)
            self.next_wander = now + self.rng.uniform(30, 90)
            self.wander_pause_until = 0.0
            self.wander_pause_at = now + self.rng.uniform(1, 3) if self.rng.random() < 0.3 else 0.0
            self.mode = WANDER
            dx = self.wander_target - ctx.pet_x
            facing = 1 if dx > 0 else -1
            speed = 60.0 * facing

        if self.mode == IDLE and not ctx.quiet and now >= self.next_micro and now - self.last_input > 5:
            self.micro_kind = self.rng.choice(("look_left", "look_right", "shift", "hair", "yawn", "stretch"))
            self.micro_until = now + self.rng.uniform(0.6, 1.1)
            self.next_micro = now + self.rng.uniform(20, 50)
            if self.rng.random() < 0.3:
                self._set_expression(
                    self.rng.choice(("confused", "expect", "pout")), now + 1.0
                )
        if now >= self.next_lonely and self.mode == IDLE and ctx.idle_seconds > 600:
            self._set_expression("tears", now + 2.5)
            self.next_lonely = now + self.rng.uniform(1200, 2400)
        if now >= self.micro_until:
            self.micro_kind = ""

        if self.mode not in (SLEEP, NAP):
            if now >= self.next_blink:
                self.blink_until = now + 0.12
                self.next_blink = now + self.rng.uniform(3, 7)
                if self.rng.random() < 0.2:
                    self.blink_again_at = now + 0.3
            if self.blink_again_at and now >= self.blink_again_at:
                self.blink_until = now + 0.12
                self.blink_again_at = 0.0
        else:
            self.blink_until = 0.0

        if self.mode in (PET, POKE):
            frame = "happy"
        elif self.mode == ACTION and self.action_kind == "yawn":
            frame = "blink"
        elif self.mode == ACTION and self.action_kind in (
            "stretch",
            "wave",
            "drink",
            "eat",
            "read",
            "umbrella",
        ):
            frame = "happy"
        elif self.mode in (SLEEP, NAP) or now < self.blink_until:
            frame = "blink"
        else:
            frame = "idle"

        music = (
            ctx.music_active
            and not ctx.quiet
            and self.mode in (IDLE, WANDER, PET, POKE)
        )
        if ctx.music_active and not ctx.quiet:
            tempo = ctx.music_tempo if ctx.music_tempo > 0 else 90.0
            tempo = max(60.0, min(120.0, tempo))
            self.music_tempo += (tempo - self.music_tempo) * min(1.0, dt * 2.0)
            self.music_phase += dt * math.tau * self.music_tempo / 120.0
        if music and ctx.music_energy < 0.18 and self.mode in (IDLE, WANDER):
            frame = "blink"

        drag_held = now - self.drag_started_at if self.mode == DRAG else 0.0
        if self.mode == DRAG:
            bob = math.sin(now * math.tau * 1.15) * 1.2 if drag_held > 1.6 else 0.0
        elif self.mode == FALL:
            bob = 0.0
        elif self.mode in (SLEEP, NAP):
            bob = math.sin(now * math.tau / 6.0) * 1.2
        elif self.mode == WANDER:
            bob = math.sin(now * math.tau * 1.5) * 1.3
        else:
            bob = math.sin(now * math.tau / 3.6) * 2.5

        if music:
            bob += math.sin(self.music_phase) * (0.5 + 0.8 * ctx.music_energy)

        tilt = 0.0
        if self.mode == DRAG:
            tilt = self.drag_tilt
            if drag_held > 1.6:
                tilt += math.sin(now * math.tau * 1.2) * 1.6
                if not self.drag_holder_notified and drag_held > 2.4:
                    self.drag_holder_notified = True
                    self._queue("drag_hold")
        elif self.mode in (ANNOYED, FALL):
            tilt = 0.0
        elif self.micro_kind == "look_left":
            tilt = -1.5
        elif self.micro_kind == "look_right":
            tilt = 1.5
        elif self.micro_kind == "shift":
            tilt = 0.8
        elif self.micro_kind == "hair":
            tilt = -0.8
        elif self.mode == WANDER:
            tilt = 1.5 * facing + math.sin(now * math.tau * 1.5) * 1.4
        if music:
            tilt += math.sin(self.music_phase) * (
                MUSIC_LEAN_BASE + MUSIC_LEAN_ENERGY * ctx.music_energy
            )
        if now < self.wobble_until and self.mode != FALL:
            fade = min(1.0, (self.wobble_until - now) / 0.25)
            tilt += math.sin(now * math.tau * 2.0) * 2.5 * fade

        scale = 1.03 if now < self.stretch_until else 1.0 + 0.004 * math.sin(now * math.tau / 3.6)
        if self.micro_kind == "yawn":
            scale = 1.0 + 0.012 * math.sin(now * 9.0) ** 2
        elif self.micro_kind == "stretch":
            stretch = max(0.0, min(1.0, (now - (self.micro_until - 1.1)) / 1.1))
            scale = 1.0 + 0.03 * math.sin(stretch * math.pi)

        expression = "neutral"
        if now < self.expression_until:
            expression = self.expression
        if self.mode in (SLEEP, NAP):
            expression = "sleepy"
        elif self.mode == ANNOYED:
            expression = "annoyed"
        elif self.mode == DRAG:
            if drag_held > 1.8:
                expression = "annoyed"
            elif drag_held > 0.8:
                expression = "sweat"
            else:
                expression = "surprised"
        elif self.mode == ACTION:
            expression = self.action_expression or "neutral"
        elif music and self.mode in (IDLE, WANDER) and now >= self.expression_until:
            if ctx.music_energy >= 0.6:
                expression = "sparkle"
            elif ctx.music_energy >= 0.22:
                expression = "happy"
            else:
                expression = "blush"

        if (
            music
            and ctx.music_pulse > 0.7
            and ctx.music_energy > 0.45
            and now - self.music_hop_at > 3.0
        ):
            self.music_hop_at = now
            self._hop(now, 4.0)

        hop = 0.0
        if self.hop_started < self.hop_until and now < self.hop_until:
            progress = (now - self.hop_started) / max(0.001, self.hop_until - self.hop_started)
            hop = -self.hop_height * math.sin(math.pi * max(0.0, min(1.0, progress)))

        squash_x = 1.0
        squash_y = 1.0
        if now < self.squash_until:
            elapsed = max(0.0, now - self.squash_started_at)
            total = max(0.01, self.squash_until - self.squash_started_at)
            attack = min(1.0, elapsed / SQUASH_ATTACK)
            recover = max(0.0, total - SQUASH_ATTACK)
            decay = max(0.0, 1.0 - max(0.0, elapsed - SQUASH_ATTACK) / recover)
            ease = attack * decay
            squash_y = 1.0 - 0.09 * ease
            squash_x = 1.0 + 0.05 * ease

        if self.mode == DRAG:
            drag_stretch = max(0.0, min(0.12, abs(self.drag_vy) / 4000.0))
            squash_y = 1.0 + drag_stretch
            squash_x = 1.0 - drag_stretch * 0.5
            if drag_held > 1.6:
                pulse = 0.008 * math.sin(now * math.tau * 1.6)
                squash_y += pulse
                squash_x -= pulse * 0.5

        if self.mode == ANNOYED:
            facing = -1
        elif self.mode == WANDER:
            # WANDER 上面已按 dx 赋过 facing，这里保留原值。
            pass
        elif self.mode == ACTION and self.action_kind == "walk":
            # 朝向直接取 walk_dir（speed 由它导出，被边界钳成 0 时也不会翻面）。
            facing = self.walk_dir
        else:
            facing = 1

        if self.last_activity == "meeting" and ctx.activity != "meeting" and not ctx.quiet:
            self._queue("meeting_end")
        self.last_activity = ctx.activity

        action_progress = 0.5
        if self.mode == ACTION and self.action_started_at > 0.0:
            duration = max(0.05, self.action_until - self.action_started_at)
            action_progress = min(1.0, max(0.0, (now - self.action_started_at) / duration))
        ambient = ctx.ambient if self.mode in (IDLE, WANDER) else ""
        prop = (
            self.action_kind
            if self.mode == ACTION and self.action_kind in self.action_props
            else ("read" if ambient == "focus" else "")
        )
        return PetState(
            mode=self.mode,
            frame=frame,
            facing=facing,
            bob=bob,
            tilt=tilt,
            scale=scale,
            zzz=self.mode in (SLEEP, NAP),
            move_speed=speed,
            expression=expression,
            hop=hop,
            squash_x=squash_x,
            squash_y=squash_y,
            note=music,
            music_phase=self.music_phase if music else 0.0,
            music_energy=ctx.music_energy if music else 0.0,
            action=self.action_kind if self.mode == ACTION else "",
            prop=prop,
            action_progress=action_progress,
            action_scale=self.action_scale if self.mode == ACTION else 1.0,
            ambient=ambient,
        )
