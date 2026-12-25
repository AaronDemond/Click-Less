"""The Add Shortcut application list opens under the field, not as a full-screen menu."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionComboBox

from clickless.storage import Application, Shortcut, Store
from clickless.ui import MainWindow
from clickless.widgets import PriorityPicker


class ApplicationPickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        store = Store(root / "shortcuts.sqlite3")
        apps = []
        for index in range(30):
            path = root / f"app{index}.exe"
            path.write_bytes(b"")
            apps.append(Application(f"app{index}", f"Application {index:02d}", str(path), str(path)))
        store.upsert_apps(apps)
        self.window = MainWindow(store, monitor=False, discover=False)
        self.window.show()
        self.app.processEvents()
        self.addCleanup(self.close_window)

    def close_window(self):
        combo = self.window.app_combo
        if combo.view().isVisible():
            combo.hidePopup()
        self.window.close()
        self.app.processEvents()

    def test_popup_opens_under_the_field_and_stays_short(self):
        """Thirty applications still open as a short list directly under the field."""
        QTest.mouseClick(self.window.add_button, Qt.LeftButton)
        combo = self.window.app_combo
        self.assertEqual(combo.maxVisibleItems(), 10)
        self.assertLessEqual(combo.iconSize().width(), 24)
        self.assertGreater(combo.count(), 20)
        option = QStyleOptionComboBox()
        option.initFrom(combo)
        self.assertEqual(combo.style().styleHint(QStyle.SH_ComboBox_Popup, option, combo), 0)
        combo.showPopup()
        self.app.processEvents()
        popup = combo.view().window()
        field_bottom = combo.mapToGlobal(QPoint(0, combo.height()))
        popup_top = popup.mapToGlobal(QPoint(0, 0))
        self.assertLess(abs(popup_top.y() - field_bottom.y()), 24)
        row = combo.view().sizeHintForRow(0)
        self.assertGreater(row, 0)
        self.assertLess(popup.height(), row * combo.maxVisibleItems() + 48)
        self.assertLess(popup.height(), combo.screen().availableGeometry().height() // 2)


class PriorityDropdownTests(unittest.TestCase):
    """The table priority list opens downward from its cell."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_priority_list_starts_at_the_cell_and_goes_down(self):
        """All ten priorities open under the cell instead of spreading above and below it."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        path = root / "editor.exe"
        path.write_bytes(b"")
        store = Store(root / "shortcuts.sqlite3")
        store.upsert_apps([Application("editor", "Editor", str(path), str(path))])
        store.save(Shortcut("save-doc", "editor", (17, 83), "Save document", priority=5))
        window = MainWindow(store, monitor=False, discover=False)
        window.resize(900, 700)
        window.show()
        self.app.processEvents()
        self.addCleanup(window.close)
        for index in range(window.app_list.count()):
            item = window.app_list.item(index)
            if item.data(Qt.UserRole) == "editor":
                window.choose_catalog_app(item)
                break
        window.sync_row_controls()
        self.app.processEvents()
        picker = window.table.itemWidget(window.rows["save-doc"], 5)
        self.assertIsInstance(picker, PriorityPicker)
        option = QStyleOptionComboBox()
        option.initFrom(picker)
        self.assertEqual(picker.style().styleHint(QStyle.SH_ComboBox_Popup, option, picker), 0)
        picker.showPopup()
        self.app.processEvents()
        self.addCleanup(picker.hidePopup)
        popup = picker.view().window()
        field_bottom = picker.mapToGlobal(QPoint(0, picker.height()))
        popup_top = popup.mapToGlobal(QPoint(0, 0))
        popup_bottom = popup.mapToGlobal(QPoint(0, popup.height()))
        self.assertLess(abs(popup_top.y() - field_bottom.y()), 24)
        self.assertGreater(popup_bottom.y(), field_bottom.y())
        self.assertGreaterEqual(popup_top.y(), picker.mapToGlobal(QPoint(0, 0)).y())
        view = picker.view()
        last = view.visualRect(view.model().index(picker.count() - 1, 0))
        self.assertTrue(last.isValid())
        self.assertGreaterEqual(view.viewport().height(), last.bottom() + 1)
        self.assertEqual(view.model().index(picker.count() - 1, 0).data(), "10")
        image = popup.grab().toImage()
        mid = image.width() // 2
        for y in (0, 1, image.height() - 2, image.height() - 1):
            self.assertNotEqual(image.pixelColor(mid, y).name(), "#000000")
