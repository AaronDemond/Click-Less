"""Automatic practice scope selection with real Qt controls and isolated storage."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QListWidget, QPushButton

from clickless.storage import Application, Shortcut, Store
from clickless.trainer import Foreground
from clickless.ui import MainWindow


class PracticeDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        store = Store(":memory:")
        store.upsert_apps([Application(name, name, f"C:/{name}.exe") for name in ("Alpha", "Beta")])
        store.save(Shortcut("a", "Alpha", (17, 65), "Alpha favorite", favorite=True))
        store.save(Shortcut("b", "Beta", (17, 66), "Beta favorite", favorite=True))
        store.save(Shortcut("c", "Beta", (17, 67), "Ordinary"))
        store.save(Shortcut("d", "Alpha", (17, 68), "Disabled", enabled=False, favorite=True))
        store.save(Shortcut("e", "Beta", (17, 69), "Muted", muted=True, favorite=True))
        self.window = MainWindow(store, monitor=False, discover=False)
        self.addCleanup(self.window.close)

    def open_dialog(self, interact):
        # Drive the real buttons synchronously so assertion failures escape the Qt event loop.
        def execute(dialog):
            dialog.show()
            buttons = {b.text(): b for b in dialog.findChildren(QPushButton)}
            apps = dialog.findChild(QListWidget)
            interact(buttons, apps)
            self.assertFalse(dialog.isVisible())
            return dialog.result()

        with patch.object(QDialog, "exec", execute):
            self.window.set_practice_running(True)

    def choose_alpha(self, buttons, apps):
        buttons["Choose apps"].click()
        apps.findItems("Alpha", Qt.MatchExactly)[0].setCheckState(Qt.Checked)
        buttons["Begin"].click()

    def begin_mode(self, name):
        def select(buttons, apps):
            buttons[name].click()
            self.assertFalse(apps.isVisible())
            buttons["Begin"].click()
        self.open_dialog(select)

    def eligible_ids(self):
        # Check each shortcut in its own foreground app, without waiting for a random prompt.
        w = self.window
        self.assertTrue(w.practice_running)
        self.assertIsNone(w.trainer.settings["apps"])
        return {s.id for s in w.shortcuts if w.trainer.eligible(
            s, Foreground(w.apps[s.app_id].executable, 123456), w.apps)}

    def test_all_apps(self):
        """All apps clears an earlier restriction and admits ordinary and favorite rows
        from both applications while still rejecting muted and disabled shortcuts.
        """
        self.open_dialog(self.choose_alpha)
        self.window.set_practice_running(False)
        self.begin_mode("All apps")
        self.assertEqual(self.eligible_ids(), {"a", "b", "c"})

    def test_favorites_across_apps(self):
        """A previous Alpha session must not hide Beta favorites. Ordinary shortcuts
        and favorites that cannot be practiced must stay out of the candidate pool.
        """
        self.open_dialog(self.choose_alpha)
        self.window.set_practice_running(False)
        self.begin_mode("Favorites")
        self.assertEqual(self.eligible_ids(), {"a", "b"})

    def test_first_selection(self):
        """The existing dialog reveals an empty selection on first use. Begin becomes
        available only once a check is made and the trainer receives just that app.
        """
        def select(buttons, apps):
            self.assertFalse(apps.isVisible())
            buttons["Choose apps"].click()
            self.assertTrue(apps.isVisible())
            self.assertTrue(all(apps.item(i).checkState() == Qt.Unchecked for i in range(apps.count())))
            self.assertFalse(buttons["Begin"].isEnabled())
            self.choose_alpha(buttons, apps)
        self.open_dialog(select)
        self.assertEqual(self.window.trainer.settings["apps"], ["Alpha"])

    def test_restore_after_other_modes(self):
        """Reload the persisted settings after both unrestricted modes. The selector
        must still check Alpha alone without making either intervening session limited.
        """
        w = self.window
        self.open_dialog(self.choose_alpha)
        for mode in ("All apps", "Favorites"):
            w.set_practice_running(False)
            self.begin_mode(mode)
            self.assertIsNone(w.trainer.settings["apps"])
        w.set_practice_running(False)
        w.practice_settings = w.store.get_settings()

        def inspect(buttons, apps):
            buttons["Choose apps"].click()
            self.assertEqual([apps.item(i).text() for i in range(apps.count())
                              if apps.item(i).checkState() == Qt.Checked], ["Alpha"])
            buttons["Begin"].click()
        self.open_dialog(inspect)

    def test_cancel_discards_edits(self):
        """Checking Beta then cancelling must leave practice stopped and preserve
        the last confirmed selection in memory and in the database.
        """
        self.open_dialog(self.choose_alpha)
        self.window.set_practice_running(False)

        def cancel(buttons, apps):
            buttons["Choose apps"].click()
            apps.findItems("Beta", Qt.MatchExactly)[0].setCheckState(Qt.Checked)
            buttons["Cancel"].click()
        self.open_dialog(cancel)
        self.assertFalse(self.window.practice_running)
        self.assertEqual(self.window.practice_settings["apps"], ["Alpha"])
        self.assertEqual(self.window.store.get_settings()["apps"], ["Alpha"])

    def test_no_eligible_favorites(self):
        """Disabled or muted favorites alone cannot enable Favorites. The ordinary
        shortcut still permits both unrestricted and custom app selection.
        """
        self.window.shortcuts = [s for s in self.window.shortcuts if s.id in ("c", "d", "e")]

        def inspect(buttons, apps):
            self.assertFalse(buttons["Favorites"].isEnabled())
            self.assertTrue(buttons["All apps"].isEnabled())
            self.assertTrue(buttons["Begin"].isEnabled())
            buttons["Choose apps"].click()
            apps.findItems("Beta", Qt.MatchExactly)[0].setCheckState(Qt.Checked)
            self.assertTrue(buttons["Begin"].isEnabled())
            buttons["Begin"].click()
        self.open_dialog(inspect)
        self.assertEqual(self.window.trainer.settings["apps"], ["Beta"])
