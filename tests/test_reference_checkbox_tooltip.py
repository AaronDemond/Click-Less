"""Check practice checkbox feedback using the catalog's real recycled editors."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItemModel
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QWidget

from clickless.storage import REFERENCE_PREFIX, Shortcut
from clickless.widgets import ShortcutDelegate


class ReferenceCheckboxTooltipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.table = QWidget()
        self.table.resize(100, 50)
        self.addCleanup(self.table.close)
        self.toggle = Mock()
        rows = [
            Shortcut("ref", "app", (REFERENCE_PREFIX, 65), "Example").classified(),
            Shortcut("normal", "app", (13,), "Enter", enabled=False),
        ]
        self.model = QStandardItemModel(2, 1)
        for i, row in enumerate(rows):
            self.model.setData(self.model.index(i, 0), row.id, Qt.UserRole)
        self.delegate = ShortcutDelegate(SimpleNamespace(
            table=self.table, shortcuts=rows, shortcut_index={"ref": 0, "normal": 1},
            toggle_enabled=self.toggle))
        self.table.show()
        self.bind(0)

    def bind(self, row):
        if hasattr(self, "editor"):
            self.delegate.destroyEditor(self.editor, self.index)
        self.index = self.model.index(row, 0)
        self.editor = self.delegate.createEditor(self.table, None, self.index)
        self.delegate.setEditorData(self.editor, self.index)
        self.editor.setGeometry(self.table.rect())
        self.editor.show()
        self.app.processEvents()
        self.check = self.editor.findChild(QCheckBox)

    def click(self):
        # Send through the window so Qt performs hit testing on the disabled child.
        point = self.check.mapTo(self.table, self.check.rect().center())
        QTest.mouseClick(self.table.windowHandle(), Qt.LeftButton, pos=point)

    def test_repeated_clicks_cannot_activate(self):
        """Showing feedback must never enable the control or send practice updates."""
        for _ in range(3):
            self.click()
            self.assertFalse(self.check.isEnabled())
            self.assertFalse(self.check.isChecked())
        self.toggle.assert_not_called()
