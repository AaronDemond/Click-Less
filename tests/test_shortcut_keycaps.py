"""Exercise the actual catalog widget and Finder delegate using only in-memory rows."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication

from clickless.finder import ShortcutFinder
from clickless.storage import REFERENCE_PREFIX, SYSTEM, Shortcut
from clickless.widgets import KeyCaps


class ShortcutKeycapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def drawing(self, widget, left=0):
        """Record real painter calls during a repaint, independent of installed
        fonts, antialiasing, or the color of the selected Finder row."""
        caps, text = [], []
        draw_cap, draw_text = QPainter.drawRoundedRect, QPainter.drawText

        def cap(painter, rect, rx, ry):
            caps.append((painter.transform().mapRect(rect), rx, ry))
            return draw_cap(painter, rect, rx, ry)

        def label(painter, *args):
            if painter.transform().mapRect(args[0]).left() >= left:
                text.append(args[-1])
            return draw_text(painter, *args)

        with patch.object(QPainter, "drawRoundedRect", cap), patch.object(QPainter, "drawText", label):
            widget.grab()
        for _, rx, ry in caps:
            self.assertGreater(min(rx, ry), 0)
        return caps, text

    def finder_drawing(self, keys, width=720, sequence=False):
        finder = ShortcutFinder()
        self.addCleanup(finder.close)
        row = Shortcut("a", SYSTEM, keys, "Action", sequence_override=sequence)
        finder.present(None, {}, [row])
        finder.resize(width, 480)
        self.app.processEvents()
        tree = finder.results
        caps, text = self.drawing(tree.viewport(), tree.columnViewportPosition(1))
        bounds = tree.visualItemRect(finder.matches[0])
        for rect, _, _ in caps:
            self.assertGreaterEqual(rect.left(), tree.columnViewportPosition(1))
            self.assertLessEqual(rect.right(), bounds.right())
            self.assertLessEqual(rect.bottom(), bounds.bottom())
        return caps, text

    def test_catalog_chord(self):
        """Ctrl+C needs two rounded buttons. The plus sign lives in the gap
        and must never appear as a third key to press."""
        widget = KeyCaps((17, 67))
        widget.resize(220, 32)
        caps, text = self.drawing(widget)
        self.assertEqual(len(caps), 2)
        self.assertCountEqual(text, ["Ctrl", "+", "C"])
        self.assertLess(caps[0][0].right(), caps[1][0].left())

    def test_finder_matches_catalog(self):
        """Compare cap sizes, corner radii and separators across both views.
        Ignore absolute position because Finder aligns shortcuts to the right."""
        keys = (17, 16, 65)
        widget = KeyCaps(keys)
        widget.resize(350, 32)
        catalog, labels = self.drawing(widget)
        finder, text = self.finder_drawing(keys)
        self.assertEqual(len(finder), 3)
        self.assertEqual(text, labels)
        self.assertEqual([(r.size(), x, y) for r, x, y in finder],
                         [(r.size(), x, y) for r, x, y in catalog])

    def test_typed_sequence(self):
        """Typed characters retain case and order, including repeated keys.
        A plus sign here would incorrectly suggest a simultaneous chord."""
        caps, text = self.finder_drawing((-1, *map(ord, "ggA")))
        self.assertEqual(len(caps), 3)
        self.assertEqual(text, list("ggA"))

    def test_narrow_sequence(self):
        """An explicitly practiced long sequence wraps between whole keys.
        All characters must remain inside their row after resizing Finder."""
        value = "abcde12345"
        caps, text = self.finder_drawing((-1, *map(ord, value)), 360, sequence=True)
        self.assertEqual(text, list(value))
        self.assertEqual(len(caps), len(value))
        self.assertGreater(caps[-1][0].top(), caps[0][0].top())
        self.assertTrue(all(rect.size() == caps[0][0].size() for rect, _, _ in caps))

    def test_long_reference(self):
        """A literal reference is one expression even when it contains plus
        signs. Its single rounded cap grows vertically to fit wrapped text."""
        value = "Ctrl+Unknown" * 4
        caps, text = self.finder_drawing((REFERENCE_PREFIX, *map(ord, value)), 360)
        self.assertEqual(text, [value])
        self.assertEqual(len(caps), 1)
        self.assertGreater(caps[0][0].height(), 32)
