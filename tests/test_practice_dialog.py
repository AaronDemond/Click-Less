"""Automatic practice scope selection with real Qt controls and isolated storage."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QLineEdit, QListWidget, QMessageBox, QPushButton,
                               QStyle, QStyleOptionButton)

from clickless.storage import Application, Shortcut, Store
from clickless.theme import color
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

    def keyboard_dialog(self, train, exercise):
        """Use the real popup and inspect focus synchronously, outside Qt's nested loop."""
        def execute(dialog):
            dialog.show()
            dialog.activateWindow()
            self.app.processEvents()
            controls = {b.text(): b for b in dialog.findChildren(QPushButton)}
            controls["Cancel"] = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Cancel)
            controls["list"] = dialog.findChild(QListWidget)
            if train:
                for box in dialog.findChildren(QCheckBox):
                    controls[box.text().split(" mode")[0]] = box
                controls["app"] = dialog.findChild(QComboBox)
                controls["time"] = dialog.findChild(QDoubleSpinBox)
            else:
                controls["search"] = dialog.findChild(QLineEdit)
            exercise(dialog, controls)
            if dialog.isVisible():
                dialog.reject()
            return dialog.result()

        with patch.object(QDialog, "exec", execute), patch.object(QMessageBox, "information"):
            if train:
                self.window.choose_training()
            else:
                self.window.set_practice_running(True)

    def tab(self, controls, *names, reverse=False):
        """Send each key to the current focus owner so skipped stops fail immediately."""
        for name in names:
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Tab,
                           Qt.ShiftModifier if reverse else Qt.NoModifier)
            self.assertIs(self.app.focusWidget(), controls[name], name)

    def test_keyboard_train_cycle(self):
        """Reveal the app picker with Enter and visit every remaining field before wrapping."""
        def exercise(dialog, c):
            self.assertIs(self.app.focusWidget(), c["Favorites only"])
            self.tab(c, "Random app", "Choose app")
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
            self.tab(c, "app", "list", "Select all categories", "Hard", "time",
                     "Start", "Cancel", "Favorites only")
        self.keyboard_dialog(True, exercise)

    def test_keyboard_passive_cycle(self):
        """An unrestricted session skips the hidden picker and wraps from Cancel to All apps."""
        def exercise(dialog, c):
            self.assertIs(self.app.focusWidget(), c["All apps"])
            self.tab(c, "Choose apps", "Favorites", "Begin", "Cancel", "All apps")
        self.keyboard_dialog(False, exercise)

    def test_keyboard_reverse_without_favorites(self):
        """With ordinary shortcuts only, reverse traversal skips Favorites and hidden inputs."""
        self.window.shortcuts = [s for s in self.window.shortcuts if not s.favorite]
        def train(dialog, c):
            self.assertIs(self.app.focusWidget(), c["Random app"])
            self.tab(c, "Cancel", "Start", "time", "Hard", "Select all categories",
                     "list", "Choose app", "Random app", reverse=True)
        def passive(dialog, c):
            self.assertIs(self.app.focusWidget(), c["All apps"])
            self.tab(c, "Cancel", "Begin", "Choose apps", "All apps", reverse=True)
        self.keyboard_dialog(True, train)
        self.keyboard_dialog(False, passive)

    def test_keyboard_train_checkboxes(self):
        """Enter toggles each checkbox in place, even when the categories are repopulated."""
        def exercise(dialog, c):
            for name, path in (("Favorites only", ()), ("Select all categories",
                               ("Random app", "Choose app", "list", "Select all categories")),
                               ("Hard", ("Hard",))):
                self.tab(c, *path)
                before = c[name].isChecked()
                QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
                self.assertNotEqual(c[name].isChecked(), before)
                self.assertIs(self.app.focusWidget(), c[name])
                self.assertTrue(dialog.isVisible())
        self.keyboard_dialog(True, exercise)
        self.assertIsNone(self.window.training_app)

    def test_keyboard_category(self):
        """Unchecking a row clears Select all without advancing focus or accepting Train."""
        def exercise(dialog, c):
            self.tab(c, "Random app", "Choose app", "list")
            row = c["list"].currentItem()
            self.assertEqual(row.checkState(), Qt.Checked)
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
            self.assertEqual(row.checkState(), Qt.Unchecked)
            self.assertFalse(c["Select all categories"].isChecked())
            self.assertIs(self.app.focusWidget(), c["list"])
        self.keyboard_dialog(True, exercise)

    def test_keyboard_choose_apps(self):
        """Choose apps sends focus to search. Only checking a visible result enables Begin."""
        def exercise(dialog, c):
            self.tab(c, "Choose apps")
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
            self.assertIs(self.app.focusWidget(), c["search"])
            self.assertFalse(c["Begin"].isEnabled())
            self.tab(c, "Favorites", "Choose apps", "All apps", reverse=True)
            self.tab(c, "Choose apps", "Favorites", "search")
            QTest.keyClicks(c["search"], "Beta")
            self.tab(c, "list")
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
            self.assertEqual(c["list"].currentItem().text(), "Beta")
            self.assertEqual(c["list"].currentItem().checkState(), Qt.Checked)
            self.tab(c, "Begin", "Cancel", "All apps")
        self.keyboard_dialog(False, exercise)

    def test_keyboard_start_sessions(self):
        """Return must accept both primary actions and start the corresponding session."""
        def exercise(dialog, c):
            self.tab(c, "Cancel", "Start" if "Start" in c else "Begin", reverse=True)
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
            self.assertEqual(dialog.result(), QDialog.Accepted)
        self.keyboard_dialog(False, exercise)
        self.assertTrue(self.window.practice_running)
        self.window.set_practice_running(False)
        self.keyboard_dialog(True, exercise)
        self.assertIsNotNone(self.window.training_app)

    def test_keyboard_cancel_sessions(self):
        """Keypad Enter on Cancel must override any default action in either popup."""
        def exercise(dialog, c):
            self.tab(c, "Cancel", reverse=True)
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Enter, Qt.KeypadModifier)
            self.assertFalse(dialog.isVisible())
            self.assertEqual(dialog.result(), QDialog.Rejected)
        for train in (False, True):
            self.keyboard_dialog(train, exercise)
            self.assertFalse(self.window.practice_running)
            self.assertIsNone(self.window.training_app)

    def multiple_categories(self):
        """Add two Alpha categories while leaving Beta with just Edit."""
        self.window.shortcuts = [*self.window.shortcuts,
            Shortcut("f", "Alpha", (17, 70), "Find", category="Search"),
            Shortcut("g", "Alpha", (17, 71), "Go", category="Navigation")]

    def test_focus_categories_forward(self):
        """Each Tab visits one category in display order before reaching Select all."""
        self.multiple_categories()
        def exercise(dialog, c):
            self.tab(c, "Random app", "Choose app")
            for name in ("Edit", "Navigation", "Search"):
                self.tab(c, "list")
                self.assertEqual(c["list"].currentItem().text(), name)
            self.tab(c, "Select all categories")
        self.keyboard_dialog(True, exercise)

    def test_focus_categories_reverse(self):
        """Backtab enters from below at the last row and leaves above the first.
        Re-entering forward must restart at the top.
        """
        self.multiple_categories()
        def exercise(dialog, c):
            c["Select all categories"].setFocus()
            for name in ("Search", "Navigation", "Edit"):
                self.tab(c, "list", reverse=True)
                self.assertEqual(c["list"].currentItem().text(), name)
            self.tab(c, "Choose app", reverse=True)
            self.tab(c, "list")
            self.assertEqual(c["list"].currentRow(), 0)
        self.keyboard_dialog(True, exercise)

    def test_focus_category_enter(self):
        """Return on the middle category must leave both neighbors checked and retain focus."""
        self.multiple_categories()
        def exercise(dialog, c):
            self.tab(c, "Random app", "Choose app", "list", "list")
            view = c["list"]
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
            self.assertIs(self.app.focusWidget(), view)
            self.assertEqual(view.currentRow(), 1)
            self.assertEqual([view.item(i).checkState() for i in range(view.count())],
                             [Qt.Checked, Qt.Unchecked, Qt.Checked])
        self.keyboard_dialog(True, exercise)

    def test_focus_single_category(self):
        """A lone row must never trap Tab or Shift+Tab inside the list."""
        def exercise(dialog, c):
            self.assertEqual(c["list"].count(), 1)
            self.tab(c, "Random app", "Choose app", "list", "Select all categories")
            self.tab(c, "list", "Choose app", reverse=True)
        self.keyboard_dialog(True, exercise)

    def test_focus_after_app_change(self):
        """Switch from a three-row application to Beta and verify its only row is reachable."""
        self.multiple_categories()
        def exercise(dialog, c):
            self.tab(c, "Random app", "Choose app")
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
            self.tab(c, "app")
            c["app"].setCurrentIndex(c["app"].findData("Alpha"))
            self.tab(c, "list", "list", "list")
            self.assertEqual(c["list"].currentRow(), 2)
            c["app"].setFocus()
            c["app"].setCurrentIndex(c["app"].findData("Beta"))
            self.tab(c, "list")
            self.assertEqual(c["list"].currentItem().text(), "Edit")
            self.tab(c, "Select all categories")
        self.keyboard_dialog(True, exercise)

    def test_empty_search_forward(self):
        """With no results or checked apps, Tab skips both the list and disabled Begin."""
        def exercise(dialog, c):
            c["Choose apps"].click()
            QTest.keyClicks(c["search"], "missing")
            self.assertFalse(c["Begin"].isEnabled())
            self.tab(c, "Cancel")
        self.keyboard_dialog(False, exercise)

    def test_empty_search_reverse(self):
        """Filtering out a checked app preserves Begin. Shift+Tab from it must go
        directly to search without visiting the hidden selection.
        """
        def exercise(dialog, c):
            c["Choose apps"].click()
            c["list"].item(0).setCheckState(Qt.Checked)
            QTest.keyClicks(c["search"], "missing")
            self.tab(c, "Begin")
            self.tab(c, "search", reverse=True)
            self.assertEqual(c["list"].item(0).checkState(), Qt.Checked)
        self.keyboard_dialog(False, exercise)

    def test_empty_search_cleared(self):
        """Restoring matches brings the list back into the same Tab position.
        Enter must operate on a visible result immediately after the search clears.
        """
        def exercise(dialog, c):
            c["Choose apps"].click()
            QTest.keyClicks(c["search"], "missing")
            c["search"].clear()
            self.tab(c, "list")
            QTest.keyClick(self.app.focusWidget(), Qt.Key_Return)
            self.assertEqual(c["list"].currentItem().text(), "Alpha")
            self.tab(c, "Begin")
        self.keyboard_dialog(False, exercise)

    def test_github_save_focus(self):
        """The blue Settings action needs a white outer edge. Moving focus to
        Cancel should restore the normal GitHub blue on that neutral button.
        """
        self.window.theme.apply("github")
        def inspect(dialog):
            dialog.show()
            dialog.activateWindow()
            self.app.processEvents()
            buttons = dialog.findChild(QDialogButtonBox)
            for action, expected in ((QDialogButtonBox.Save, "#ffffff"),
                                     (QDialogButtonBox.Cancel, "#58a6ff")):
                button = buttons.button(action)
                button.setFocus(Qt.TabFocusReason)
                image = button.grab().toImage()
                self.assertEqual(image.pixelColor(1, image.height() // 2).name(), expected)
            dialog.reject()
            return dialog.result()
        with patch.object(QDialog, "exec", inspect):
            self.window.practice_dialog()

    def test_github_selected_mode_focus(self):
        """A green checked mode is still a blue-focus control. Verify the fill
        stays green while the keyboard moves between selected and unselected modes.
        """
        self.window.theme.apply("github")
        def exercise(dialog, c):
            self.tab(c, "Choose apps")
            self.tab(c, "All apps", reverse=True)
            button = c["All apps"]
            self.assertTrue(button.isChecked())
            image = button.grab().toImage()
            self.assertEqual(image.pixelColor(1, image.height() // 2).name(), "#58a6ff")
            self.assertEqual(image.pixelColor(6, image.height() // 2).name(), "#238636")
        self.keyboard_dialog(False, exercise)

    def test_github_save_focus_after_switch(self):
        """Return to Save after each preview. The same button must lose its white
        focus border when switching from GitHub Dark to Light or Classic.
        """
        def inspect(dialog):
            dialog.show()
            dialog.activateWindow()
            self.app.processEvents()
            save = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Save)
            combo = dialog.findChild(QComboBox, "colorScheme")
            for name, expected in (("GitHub Dark", "#ffffff"), ("Light", "#000000"),
                                   ("Classic", "#000000")):
                combo.setFocus()
                combo.setCurrentText(name)
                self.app.processEvents()
                self.assertIs(dialog.focusWidget(), combo)
                for _ in range(2):
                    QTest.keyClick(dialog.focusWidget(), Qt.Key_Tab, Qt.ShiftModifier)
                self.assertIs(dialog.focusWidget(), save)
                image = save.grab().toImage()
                self.assertEqual(image.pixelColor(1, image.height() // 2).name(), expected)
            dialog.reject()
            return dialog.result()
        with patch.object(QDialog, "exec", inspect):
            self.window.practice_dialog()

    def test_focus_theme_borders(self):
        """Inspect rendered buttons, checkboxes, list rows and the Train picker.
        Blue Settings Save takes the preset's blue-button edge, including
        during hover. Other controls keep the normal dialog focus color.
        """
        def inspect(dialog):
            dialog.show()
            dialog.activateWindow()
            self.app.processEvents()
            if dialog.objectName() == "practiceDialog":
                next(b for b in dialog.findChildren(QPushButton) if b.text() == "Choose apps").click()
                dialog.findChild(QListWidget).item(0).setCheckState(Qt.Checked)
            if dialog.objectName() == "trainingDialog":
                next(b for b in dialog.findChildren(QPushButton) if b.text() == "Choose app").click()
                dialog.findChild(QCheckBox).setChecked(True)
            controls = (dialog.findChildren(QPushButton) + dialog.findChildren(QCheckBox)
                        + dialog.findChildren(QListWidget))
            if dialog.objectName() == "trainingDialog":
                controls.append(dialog.findChild(QComboBox))
            for control in controls:
                if not control.isVisible() or not control.isEnabled():
                    continue
                control.setFocus(Qt.TabFocusReason)
                self.app.processEvents()
                image = control.grab().toImage()
                border = expected
                if control.objectName() == "settingsSave":
                    border = "#ffffff" if scheme == "github" else "#000000"
                    hovered = self.button_image(control, hover=True, focus=True)
                    y = hovered.height() // 2
                    self.assertEqual(hovered.pixelColor(0, y).name(), border)
                    self.assertEqual(hovered.pixelColor(5, y).name(), "#12489f")
                edge = max(sum(image.pixelColor(x, y).name() == border
                               for y in range(image.height()))
                           for x in range(min(image.width(), int(10 * image.devicePixelRatio()))))
                self.assertGreaterEqual(edge, 10, repr(control))
            dialog.reject()
            return dialog.result()
        with patch.object(QDialog, "exec", inspect):
            for scheme, expected in (("light", "#000000"), ("classic", "#3fb950"),
                                     ("github", "#58a6ff")):
                with self.subTest(scheme=scheme):
                    self.window.theme.apply(scheme)
                    self.window.practice_dialog()
                    self.window.choose_training()
                    self.window.choose_practice_apps()

    def show_classic(self):
        self.window.theme.apply("classic")
        self.window.show()
        self.app.processEvents()
        return self.window

    def button_image(self, button, hover=False, focus=False, surface=None):
        """Render with an explicit hover state independent of the system pointer."""
        option = QStyleOptionButton()
        button.initStyleOption(option)
        if focus:
            option.state |= QStyle.State_HasFocus
        else:
            option.state &= ~QStyle.State_HasFocus
        if hover:
            option.state |= QStyle.State_MouseOver
        else:
            option.state &= ~QStyle.State_MouseOver
        image = QImage(button.size(), QImage.Format_ARGB32)
        image.fill(color(surface) if surface else Qt.transparent)
        with QPainter(image) as painter:
            button.style().drawControl(QStyle.CE_PushButton, option, painter, button)
        return image

    def button_fill(self, button, hover=False):
        image = self.button_image(button, hover)
        return image.pixelColor(5, image.height() // 2).name()

    def assert_outlined_button(self, button):
        image = self.button_image(button)
        y = image.height() // 2
        self.assertEqual(image.pixelColor(0, y), color("border"))
        self.assertEqual(image.pixelColor(1, y).alpha(), 0)
        self.assertEqual(button.palette().color(QPalette.ButtonText), color("text"))

    def assert_focus_edge(self, button, expected):
        button.setFocus(Qt.TabFocusReason)
        self.app.processEvents()
        self.assertTrue(button.hasFocus())
        image = button.grab().toImage()
        self.assertEqual(image.pixelColor(0, image.height() // 2).name(), expected, button.text())

    def test_classic_add_button(self):
        """The plus artwork is rendered separately from the label. Both must
        use the normal theme text color over the transparent surface."""
        button = self.show_classic().add_button
        self.assert_outlined_button(button)
        icon = button.icon().pixmap(28).toImage()
        center = icon.pixelColor(icon.width() // 2, icon.height() // 2)
        self.assertEqual(center.name(), color("text").name())
        self.assertGreater(center.alpha(), 200)

    def test_classic_passive_buttons(self):
        """Follow the action from the footer into the real picker. Begin
        must use the same thin outline while letting the dialog show through."""
        self.assert_outlined_button(self.show_classic().begin_button)

        def inspect(buttons, apps):
            self.assertTrue(buttons["Begin"].isEnabled())
            self.assert_outlined_button(buttons["Begin"])
            buttons["Cancel"].click()
        self.open_dialog(inspect)

    def test_classic_orange_focus(self):
        """Orange actions keep green focus. Switch the checked mode and
        verify that hovering darkens its fill without covering the focus edge."""
        w = self.show_classic()
        self.assertEqual(self.button_fill(w.train_button), "#ff9100")
        self.assert_focus_edge(w.train_button, "#3fb950")
        w.add_shortcut()
        self.app.processEvents()
        self.assert_focus_edge(w.save_button, "#3fb950")
        w.editor.reject()

        def inspect(buttons, apps):
            for name in ("All apps", "Choose apps"):
                buttons[name].click()
                self.assert_focus_edge(buttons[name], "#3fb950")
                image = self.button_image(buttons[name], hover=True, focus=True)
                y = image.height() // 2
                self.assertEqual(image.pixelColor(1, y).name(), "#3fb950")
                self.assertEqual(image.pixelColor(5, y), color("primary_hover"))
                self.assertLess(color("primary_hover").lightness(), color("primary").lightness())
            buttons["Cancel"].click()
        self.open_dialog(inspect)

    def test_classic_green_focus(self):
        """Outlined buttons, ordinary Cancel and an unselected mode keep green
        keyboard focus even when a different mode has an orange background."""
        w = self.show_classic()
        for button in (w.add_button, w.begin_button):
            self.assert_focus_edge(button, "#3fb950")

        def inspect(buttons, apps):
            buttons["All apps"].click()
            for name in ("Begin", "Cancel", "Choose apps"):
                self.assert_focus_edge(buttons[name], "#3fb950")
            buttons["Cancel"].click()
        self.open_dialog(inspect)

    def test_classic_hover_running(self):
        """Compare fills over the actual surface colors, including transparent
        actions. Hover must leave both the edge and its thickness unchanged."""
        w = self.show_classic()

        def check(button, surface):
            rest = self.button_image(button, surface=surface)
            hover = self.button_image(button, hover=True, surface=surface)
            y = rest.height() // 2
            self.assertEqual(hover.pixelColor(0, y), rest.pixelColor(0, y), button.text())
            self.assertEqual(hover.pixelColor(1, y), hover.pixelColor(5, y), button.text())
            self.assertLess(hover.pixelColor(5, y).lightness(),
                            rest.pixelColor(5, y).lightness(), button.text())

        def start(buttons, apps):
            check(buttons["Cancel"], "panel")
            check(buttons["Begin"], "panel")
            buttons["Begin"].click()
        self.open_dialog(start)
        self.assertEqual(w.begin_button.text(), "Stop passive")
        self.assert_outlined_button(w.begin_button)
        for button in (w.begin_button, w.add_button):
            check(button, "surface")
        self.assertEqual(self.button_fill(w.train_button, hover=True), color("primary_hover").name())

    def test_classic_switch(self):
        """Live previews must restore passive hover and cached artwork.
        Custom based on Classic still uses its own text color for the plus."""
        w = self.show_classic()
        for scheme in ("light", "github", "custom"):
            with self.subTest(scheme=scheme):
                w.theme.apply(scheme, {"base": "classic", "Text": "#abcdef"})
                self.app.processEvents()
                self.assertEqual(self.button_fill(w.begin_button), "#00863d")
                self.assertEqual(self.button_fill(w.begin_button, hover=True), "#006d35")
                icon = w.add_button.icon().pixmap(28).toImage()
                ink = w.add_button.palette().color(QPalette.ButtonText).name()
                self.assertNotEqual(ink, "#000000")
                self.assertEqual(icon.pixelColor(icon.width() // 2, icon.height() // 2).name(), ink)
                w.theme.apply("classic")
                self.assert_outlined_button(w.add_button)
                self.assert_outlined_button(w.begin_button)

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
