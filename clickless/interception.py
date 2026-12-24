"""Reserve the current answer, with a repeat grace period for automatic practice."""
import os
import threading

from .trainer import same_executable


class PracticeInterception:
    GRACE_SECONDS = 3.0

    def __init__(self):
        self.prompt = None
        self.prefix = ""
        self.grace = 0
        self.lock = threading.Lock()

    def arm(self, prompt, *, training=False):
        with self.lock:
            # A previous answer is ordinary input as soon as the prompt changes.
            self.prompt = prompt
            self.prefix = ""
            self.grace = 0 if training else self.GRACE_SECONDS

    def clear(self):
        with self.lock:
            self.prompt = None
            self.prefix = ""

    def complete(self, prompt, completed_at):
        with self.lock:
            if self.prompt is prompt:
                prompt.deadline = min(prompt.deadline, completed_at)
                self.prefix = ""

    def _active(self, now):
        if self.prompt and now >= self.prompt.deadline + self.grace:
            self.prompt = None
            self.prefix = ""
        return self.prompt

    def needs_characters(self, now):
        with self.lock:
            prompt = self._active(now)
            return bool(prompt and prompt.shortcut.keys[0] == -1)

    def intercept(self, keys, char, foreground, now):
        with self.lock:
            prompt = self._active(now)
            if not prompt:
                return False
            if (not foreground or foreground.pid == os.getpid() or now < prompt.started
                    or not same_executable(prompt.executable, foreground.executable)):
                self.prefix = ""
                return False
            expected = prompt.shortcut.keys
            if expected[0] != -1:
                return frozenset(keys) == frozenset(expected)

            target = "".join(chr(k) for k in expected[1:])
            candidate = self.prefix + char if char else ""
            # Keep the longest possible restart, e.g. "aaa" still ends in "aa"
            # when the trainer is looking for "aab".
            while candidate and not target.startswith(candidate):
                candidate = candidate[1:]
            self.prefix = "" if candidate == target else candidate
            return bool(candidate)
