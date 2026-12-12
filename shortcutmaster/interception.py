"""Reserve prompted input until completion or timeout, plus a grace period."""
import os
import threading

from .trainer import same_executable


class PracticeInterception:
    GRACE_SECONDS = 3.0

    def __init__(self):
        self.windows = []
        self.lock = threading.Lock()

    def arm(self, prompt):
        with self.lock:
            self.windows.append([prompt, ""])

    def clear(self):
        with self.lock:
            self.windows.clear()

    def complete(self, prompt, completed_at):
        with self.lock:
            for window in self.windows:
                if window[0] is prompt:
                    prompt.deadline = min(prompt.deadline, completed_at)
                    window[1] = ""
                    break

    def needs_characters(self, now):
        with self.lock:
            self.windows = [w for w in self.windows if now < w[0].deadline + self.GRACE_SECONDS]
            return any(w[0].shortcut.keys[0] == -1 for w in self.windows)

    def intercept(self, keys, char, foreground, now):
        blocked = False
        with self.lock:
            self.windows = [w for w in self.windows if now < w[0].deadline + self.GRACE_SECONDS]
            for window in self.windows:
                prompt, prefix = window
                if (not foreground or foreground.pid == os.getpid() or now < prompt.started
                        or not same_executable(prompt.executable, foreground.executable)):
                    window[1] = ""
                    continue
                expected = prompt.shortcut.keys
                if expected[0] != -1:
                    blocked |= frozenset(keys) == frozenset(expected)
                    continue
                target = "".join(chr(k) for k in expected[1:])
                candidate = prefix + char if char else ""
                if char and target.startswith(candidate):
                    blocked = True
                    window[1] = "" if candidate == target else candidate
                elif char and target.startswith(char):
                    blocked = True
                    window[1] = "" if char == target else char
                else:
                    window[1] = ""
        return blocked
