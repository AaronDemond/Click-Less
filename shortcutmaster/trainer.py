"""Pure scheduling and matching logic; time/randomness are injectable for testing."""
from dataclasses import dataclass
import os
import random
import time
from .storage import SYSTEM, Shortcut

@dataclass(frozen=True)
class Foreground:
    executable: str
    pid: int
    idle_seconds: float = 0

@dataclass
class Prompt:
    shortcut: Shortcut
    executable: str
    started: float
    deadline: float


def priority_weight(priority):
    # Normalize to 1 at priority 5. At 10 the linear factor is 2, so 2 × 1.625 = 3.25.
    return (priority / 5) * 1.625 ** ((priority - 5) / 5)


def matches_application(app, executable):
    return any(same_executable(path,executable) for path in (app.executable, *app.aliases))


def same_executable(left, right):
    return bool(left and right) and os.path.normcase(os.path.abspath(left)) == os.path.normcase(os.path.abspath(right))


class Trainer:
    CHECK_INTERVAL = 15.0
    COOLDOWN = 60.0
    RESPONSE_WINDOW = 30.0

    def __init__(self, clock=time.monotonic, rng=None, own_pid=None):
        self.clock = clock
        self.rng = rng or random.Random()
        self.own_pid = os.getpid() if own_pid is None else own_pid
        self.pending = None
        self.next_check = self.clock() + self.CHECK_INTERVAL
        self.stable_since = self.clock()
        self.last_app = None
        self.paused = False
        self.favorites_only = False
        self.sequence_buffer = ""
        self.settings={"chance":0.5,"interval":5.0,"apps":None,"seconds":30,"visibility":"show"}

    def configure(self, settings):
        self.settings=settings.copy()
        self.next_check=self.clock()+self.settings["interval"]*60

    @staticmethod
    def practice_candidate(shortcut, favorites_only=False):
        return (shortcut.enabled and not shortcut.muted and shortcut.frequency > 0
                and (not favorites_only or shortcut.favorite))

    def eligible(self, shortcut, foreground, applications):
        if self.paused or not foreground or foreground.pid == self.own_pid or not foreground.executable:
            return False
        if not self.practice_candidate(shortcut, self.favorites_only):
            return False
        app = applications.get(shortcut.app_id)
        return shortcut.app_id == SYSTEM or bool(app and matches_application(app, foreground.executable))

    def cancel(self):
        self.pending = None
        self.sequence_buffer = ""

    def choose_training_shortcut(self, candidates, last_id=None, skipped=False):
        if len(candidates) == 1:
            return candidates[0]
        weights = [priority_weight(s.priority) for s in candidates]
        # Remove the same amount of repeat weight whichever shortcut was last.
        # This preserves long-run priority ratios and avoids repeats for equal ratings.
        if last_id is not None:
            reduction = min(weights)
            for i, shortcut in enumerate(candidates):
                if shortcut.id == last_id:
                    weights[i] = 0 if skipped else weights[i] - reduction
                    break
        return self.rng.choices(candidates, weights=weights, k=1)[0]

    def tick(self, foreground, shortcuts, applications):
        now = self.clock()
        active = (foreground.executable, foreground.pid) if foreground else None
        if active != self.last_app:
            self.last_app = active
            self.stable_since = now
        if self.pending:
            current = next((s for s in shortcuts if s.id == self.pending.shortcut.id), None)
            if (now >= self.pending.deadline or current is None or
                    not self.eligible(current, foreground, applications) or
                    not same_executable(self.pending.executable, foreground.executable)):
                self.cancel()
            return None
        if now < self.next_check:
            return None
        self.next_check = now + self.settings["interval"]*60
        if not foreground or foreground.idle_seconds >= 60 or now - self.stable_since < 5:
            return None
        selected=self.settings.get("apps")
        if selected is not None and not any(a.id in selected and a.id != SYSTEM and
                matches_application(a,foreground.executable) for a in applications.values()):
            return None
        candidates = [s for s in shortcuts if self.eligible(s, foreground, applications)
                      and (selected is None or s.app_id == SYSTEM or s.app_id in selected)]
        if not candidates or self.rng.random() >= self.settings["chance"]:
            return None
        weights = [s.frequency * priority_weight(s.priority) for s in candidates]
        shortcut = self.rng.choices(candidates, weights=weights, k=1)[0]
        self.pending=Prompt(shortcut,foreground.executable,now,now+self.settings["seconds"])
        return self.pending

    def key_pressed(self, keys, foreground, observed_at=None):
        pending = self.pending
        if not pending:
            return None
        now = self.clock() if observed_at is None else observed_at
        if now < pending.started or now >= pending.deadline:
            if now >= pending.deadline:
                self.cancel()
            return None
        if not foreground or foreground.pid == self.own_pid or not same_executable(foreground.executable, pending.executable) or self.paused:
            self.sequence_buffer = ""
            return None
        expected = pending.shortcut.keys
        if expected and expected[0] == -1:
            if len(keys)==1 and keys[0] < -2:
                char=chr(-2-keys[0])
            else:
                char=""
            target = "".join(chr(k) for k in expected[1:])
            self.sequence_buffer = (self.sequence_buffer + char)[-len(target):] if char else ""
            matched = self.sequence_buffer == target
        else:
            matched = set(keys) == set(expected)
        if matched:
            shortcut_id = pending.shortcut.id
            self.cancel()
            return shortcut_id
        return None
