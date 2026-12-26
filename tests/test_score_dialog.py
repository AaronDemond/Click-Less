"""Recall-score icon, popup layout, and rating colors.

These checks use a disposable catalog and an offscreen MainWindow. They do not
open the user's database, install a keyboard hook, or run discovery.
"""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from clickless.score_dialog import SCORE_BANDS, ScoreDialog, score_rating, score_rating_color
from clickless.storage import Application, Shortcut, Store
from clickless.theme import color
from clickless.ui import MainWindow
from clickless.widgets import PATHS


EDITOR = Application("editor", "Editor", r"C:\Test\editor.exe")


class ScoreDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "shortcuts.sqlite3")
        self.addCleanup(self.store.close)
        self.store.upsert_apps([EDITOR])
        self.save = Shortcut("save", EDITOR.id, (17, 83), "Save")
        self.store.save(self.save)
        self.window = MainWindow(self.store, monitor=False, discover=False)
        self.addCleanup(self.window.close)
        self.window.show()
        self.app.processEvents()

    def open_scores(self):
        self.window.score_button.click()
        self.app.processEvents()
        dialog = self.window.findChild(ScoreDialog)
        self.assertIsNotNone(dialog)
        self.assertTrue(dialog.isVisible())
        self.addCleanup(dialog.close)
        return dialog

    def record(self, start, outcome, mode="passive"):
        self.store.record_trial(
            self.save.id, mode, "hide", start, start + 400, outcome, 0, 400, 30)

    def test_score_icon_sits_immediately_left_of_help(self):
        """The catalog title bar should offer recall scores beside Help.

        The score control uses the same icon-button size as Help and Settings,
        and its artwork is the angled teacher check mark rather than a target.
        """
        bar = self.window.title_bar
        self.assertEqual(bar.indexOf(self.window.score_button) + 1, bar.indexOf(self.window.help_button))
        self.assertEqual(self.window.score_button.size(), self.window.help_button.size())
        self.assertEqual(self.window.score_button.size(), self.window.settings_button.size())
        self.assertEqual(self.window.score_button.themed_icon.name, "score")
        self.assertEqual(self.window.score_button.accessibleName(), "Recall scores")
        self.assertIn("M5.4 15.6c1.8 1.3", PATHS["score"])
        self.assertNotIn("<circle", PATHS["score"])

    def test_score_popup_shows_both_recall_columns_and_the_color_bar(self):
        """Clicking the score icon opens one window with both overall scores.

        Passive Recall is on the left, Training Recall is on the right, and each
        title sits above a large percentage. The color-range bar sits above Close
        so the rating tiers stay visible under the scores.
        """
        self.record(1_700_000_500_000, "success")
        self.record(1_700_000_500_010, "fail")
        dialog = self.open_scores()

        self.assertEqual(dialog.passive_title.text(), "Passive Recall")
        self.assertEqual(dialog.train_title.text(), "Training Recall")
        self.assertLess(dialog.passive_title.mapTo(dialog, dialog.passive_title.rect().center()).x(),
                        dialog.train_title.mapTo(dialog, dialog.train_title.rect().center()).x())
        self.assertEqual(dialog.passive_value.text(), "50.00%")
        self.assertEqual(dialog.train_value.text(), "no score")
        self.assertIn("font-size: 42px", dialog.passive_value.styleSheet())
        self.assertIs(dialog.layout().itemAt(dialog.layout().count() - 2).widget(), dialog.range_bar)
        close_row = dialog.layout().itemAt(dialog.layout().count() - 1).layout()
        self.assertIs(close_row.itemAt(close_row.count() - 1).widget(), dialog.close_button)
        self.assertEqual(dialog.range_bar.accessibleName(), "Recall score color range")
        self.assertEqual([band[2] for band in SCORE_BANDS],
                         ["red", "yellow", "blue", "green", "purple"])

    def test_percentage_colors_follow_the_rating_bands(self):
        """Each rating band paints the large percentage in its own color.

        Sample scores in 94–100, 85–93, 70–84, 50–69, and 0–49 should resolve
        to purple, green, blue, yellow, and red.
        """
        samples = ((96, "purple"), (88, "green"), (76, "blue"), (55, "yellow"), (40, "red"))
        for percent, rating in samples:
            self.assertEqual(score_rating(percent), rating)
            self.assertTrue(score_rating_color(percent))

        dialog = ScoreDialog(self.window)
        self.addCleanup(dialog.close)
        dialog.show_score(dialog.passive_value, 96, 100)
        self.assertIn(score_rating_color(96), dialog.passive_value.styleSheet())
        dialog.show_score(dialog.passive_value, 40, 100)
        self.assertIn(score_rating_color(40), dialog.passive_value.styleSheet())
        self.assertNotEqual(score_rating_color(96), score_rating_color(40))

    def test_empty_scores_stay_muted_and_an_open_popup_refreshes(self):
        """A mode with no trials shows no score in muted text.

        If the popup is already open when a new scored trial is stored, both
        the percentages and the range-bar markers update from the new totals.
        """
        dialog = self.open_scores()
        self.assertEqual(dialog.passive_value.text(), "no score")
        self.assertEqual(dialog.train_value.text(), "no score")
        self.assertIn(color("muted").name(), dialog.passive_value.styleSheet())
        self.assertIsNone(dialog.range_bar.passive)
        self.assertIsNone(dialog.range_bar.train)

        self.record(1_700_000_600_000, "success")
        self.record(1_700_000_600_010, "success", mode="train")
        self.window.refresh_scores()
        self.assertEqual(dialog.passive_value.text(), "100.00%")
        self.assertEqual(dialog.train_value.text(), "100.00%")
        self.assertEqual(dialog.range_bar.passive, 100.0)
        self.assertEqual(dialog.range_bar.train, 100.0)
        self.assertIn(score_rating_color(100), dialog.passive_value.styleSheet())

    def test_exact_boundary_scores_use_the_lower_rating_band(self):
        """The named thresholds are exclusive at the top of each lower band.

        93 is green rather than purple, 84 is blue rather than green, 69 is
        yellow rather than blue, and 50 stays yellow rather than falling to red.
        """
        self.assertEqual(score_rating(93), "green")
        self.assertEqual(score_rating(94), "purple")
        self.assertEqual(score_rating(84), "blue")
        self.assertEqual(score_rating(85), "green")
        self.assertEqual(score_rating(69), "yellow")
        self.assertEqual(score_rating(70), "blue")
        self.assertEqual(score_rating(50), "yellow")
        self.assertEqual(score_rating(49.99), "red")
