"""Match ordinary input locally, retaining only positions in saved sequences."""
import os
from collections import defaultdict

from .storage import SYSTEM


def path_key(path):
    return os.path.normcase(os.path.abspath(path))


class UsageMatcher:
    def __init__(self, shortcuts, applications):
        self.chords = defaultdict(lambda: defaultdict(set))
        self.sequences = defaultdict(dict)
        self.reset()
        for shortcut in shortcuts:
            if shortcut.reference_only:
                continue
            app = applications.get(shortcut.app_id)
            if shortcut.app_id == SYSTEM:
                scopes = {SYSTEM}
            elif app:
                scopes = {path_key(p) for p in (app.executable, *app.aliases) if p}
            else:
                continue
            for scope in scopes:
                if shortcut.keys[0] == -1:
                    node = self.sequences[scope]
                    for code in shortcut.keys[1:]:
                        node = node.setdefault(chr(code), {})
                    node.setdefault(None, set()).add(shortcut.id)
                else:
                    self.chords[scope][frozenset(shortcut.keys)].add(shortcut.id)

    def reset(self):
        self.context = None
        self.prefixes = []

    def match(self, keys, foreground, read_char):
        if not foreground or not foreground.executable or foreground.pid == os.getpid():
            self.reset()
            return set()
        path = path_key(foreground.executable)
        context = (path, foreground.pid)
        if context != self.context:
            self.reset()
            self.context = context
        matches = set()
        starts = []
        for scope in (SYSTEM, path):
            matches.update(self.chords.get(scope, {}).get(frozenset(keys), ()))
            if scope in self.sequences:
                starts.append(self.sequences[scope])
        if starts:
            char = read_char()
            self.prefixes = [node[char] for node in self.prefixes + starts if char in node]
            for node in self.prefixes:
                matches.update(node.get(None, ()))
        return matches
