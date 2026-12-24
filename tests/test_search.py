import unittest
from threading import Event

from shortcutmaster.search import load_model, rank, semantic_matches


BROWSER = """Restore closed tab|Close tab|Close window|New tab|New window
Open private window|Next tab|Previous tab|Move tab left|Move tab right
Reload page|Hard refresh|Stop loading|Go back|Go forward
Open home page|Focus address bar|Search the web|Find in page|Next match
Previous match|Print page|Save page as|View page source|Open developer tools
Open downloads|Show history|Clear browsing data|Bookmark page|Show bookmarks
Bookmark manager|Toggle bookmarks bar|Zoom in|Zoom out|Reset zoom
Full screen|Exit browser|Open file|Open settings|Show extensions
Copy|Paste|Cut|Select all|Undo
Redo|Delete|Copy link|Paste plain text|Save as
Scroll up|Scroll down|Top of page|Bottom of page|Page down
Page up|Mute audio|Volume up|Volume down|Pause playback
Play media|Next track|Previous track|Screenshot|Lock screen
Switch applications|Show desktop|Open task manager|Minimize window|Maximize window
Snap window left|Snap window right|Open clipboard history|Show notifications|Open explorer"""
ACTIONS = tuple(BROWSER.replace("\n", "|").split("|"))
LABELS = tuple(a.casefold() for a in ACTIONS)


class SearchTests(unittest.TestCase):
    def test_keyword_fallback(self):
        for query in ("restroe tab", "tab restore", "reopen tab", "stor"):
            self.assertEqual(rank(query, LABELS)[0], 0)
        self.assertEqual(rank("close tab", LABELS)[0], 1)
        self.assertEqual(rank("reopne", ["reopen closed tab"]), [0])
        self.assertEqual(rank("", LABELS), list(range(len(LABELS))))

    def test_no_result_cap_or_padding(self):
        labels = ["action"] * 15
        self.assertEqual(len(rank("other task", labels, [0.69] * 15)), 15)
        self.assertEqual(rank("other task", labels, [0.71] + [0.1] * 14), [0])
        self.assertEqual(rank("other task", labels, [0.1] * 15), [])

    def test_offline_model(self):
        self.assertEqual(len(ACTIONS), 75)
        self.assertIsNotNone(load_model())
        for query in ("get my tab back", "i accidentally closed a website", "close tab",
                      "weather tomorrow"):
            hits = semantic_matches(query, LABELS, ACTIONS, Event())
            if query == "weather tomorrow":
                self.assertEqual(hits, [])
            elif query == "close tab":
                self.assertEqual(hits[0], 1)
            else:
                self.assertEqual(hits[0], 0, query)
                if query == "get my tab back":
                    self.assertIn(1, hits)

    def test_cancelled(self):
        stopped = Event()
        stopped.set()
        self.assertIsNone(semantic_matches("tab", LABELS, ACTIONS, stopped))
