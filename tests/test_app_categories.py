"""Per-application categories come from that application's shortcuts.

These checks use a disposable Store and, where the editor is involved, an
offscreen MainWindow. They do not start keyboard monitoring, application
discovery, or a practice session.
"""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from clickless.storage import (
    REFERENCE_CATEGORY, REFERENCE_PREFIX, Application, Shortcut, Store,
)
from clickless.ui import MainWindow


FIREFOX = Application("firefox", "Firefox", r"C:\Firefox\firefox.exe")
OUTLOOK = Application("outlook", "Outlook", r"C:\Outlook\outlook.exe")
BROWSER = Application("browser", "Browser", r"C:\Browser\browser.exe")


class AppCategoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)

    def test_first_shortcut_limits_categories_to_that_shortcut(self):
        """Standard behavior: one new shortcut supplies the only category.

        Firefox has an application record and no shortcuts, so nothing is
        selectable. Saving a single practice shortcut categorized as Window
        Management makes that the only category offered for Firefox. Shared
        names that this shortcut does not use, such as Edit, Commands, View,
        File, Navigation, and General, are not added.
        """
        self.store.upsert_apps([FIREFOX])
        self.assertEqual(self.store.categories(FIREFOX.id), [])
        self.store.save(Shortcut(
            "focus", FIREFOX.id, (17, 76), "Focus address bar", "Window Management"))
        self.assertEqual(self.store.categories(FIREFOX.id), ["Window Management"])

    def test_first_import_batch_adds_only_categories_from_accepted_shortcuts(self):
        """Standard behavior: the first imported batch adds only its categories.

        Browser has no shortcuts yet. One import contains a Navigation shortcut,
        a Tabs shortcut, and a third row that repeats the Navigation action.
        That third row is skipped, so its category, Skipped, is not created.
        After the batch, the only selectable categories are Navigation and Tabs,
        in case-insensitive name order. No shared default list is inserted.
        """
        self.store.upsert_apps([BROWSER])
        self.assertEqual(self.store.categories(BROWSER.id), [])
        batch = [
            Shortcut("nav", BROWSER.id, (17, 76), "Focus address bar", "Navigation"),
            Shortcut("tabs", BROWSER.id, (17, 84), "New tab", "Tabs"),
            Shortcut("skip", BROWSER.id, (17, 87), "Focus address bar", "Skipped"),
        ]
        imported = self.store.import_shortcuts(batch, "browser.md")
        self.assertEqual(self.store.imported_ids(imported), {"nav", "tabs"})
        self.assertEqual(self.store.categories(BROWSER.id), ["Navigation", "Tabs"])
        self.assertNotIn("Skipped", self.store.categories(BROWSER.id))

    def test_new_application_has_no_categories_and_reference_is_not_offered(self):
        """Edge case: no practice shortcuts means no selectable categories.

        Firefox starts with an empty category list. A reference-only shortcut is
        then saved with a practice-looking category name. Classification stores
        the reserved Reference category on the shortcut row and in the category
        table, but that name is not offered for a practice shortcut. Firefox
        still has no selectable category.
        """
        self.store.upsert_apps([FIREFOX])
        self.assertEqual(self.store.categories(FIREFOX.id), [])
        self.store.save(Shortcut(
            "find", FIREFOX.id, (REFERENCE_PREFIX, *map(ord, "f{char}")),
            "Find character", "Navigation"))
        stored = [row[0] for row in self.store.db.execute(
            "SELECT name FROM categories WHERE app_id=?", (FIREFOX.id,))]
        saved, = [s for s in self.store.shortcuts(include_references=True)
                  if s.app_id == FIREFOX.id]
        self.assertEqual(saved.category, REFERENCE_CATEGORY)
        self.assertEqual(stored, [REFERENCE_CATEGORY])
        self.assertEqual(self.store.categories(FIREFOX.id), [])
        self.assertNotIn(REFERENCE_CATEGORY, self.store.categories(FIREFOX.id))


class AppCategoryEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "shortcuts.sqlite3")
        self.store.upsert_apps([FIREFOX, OUTLOOK])
        self.window = None
        self.addCleanup(self.close_window)

    def close_window(self):
        if self.window:
            self.window.close()
            self.window = None
            self.app.processEvents()
        else:
            self.store.close()

    def show_window(self):
        self.window = MainWindow(self.store, monitor=False, discover=False)
        self.window.show()
        self.app.processEvents()
        return self.window

    def category_items(self):
        combo = self.window.category
        return [combo.itemText(i) for i in range(combo.count())]

    def select_app(self, app_id):
        combo = self.window.app_combo
        combo.setCurrentIndex(combo.findData(app_id))
        self.app.processEvents()

    def test_editor_lists_only_the_selected_applications_categories(self):
        """Edge case: a category created for one application stays there.

        Firefox has one shortcut in Window Management. Outlook has one shortcut
        in Mail. Opening Add Shortcut and choosing Firefox lists only Window
        Management. Choosing Outlook lists only Mail. Returning to Firefox does
        not keep Mail in the list or in the category field.
        """
        self.store.save(Shortcut(
            "focus", FIREFOX.id, (17, 76), "Focus address bar", "Window Management"))
        self.store.save(Shortcut(
            "mail", OUTLOOK.id, (17, 78), "New mail", "Mail"))
        window = self.show_window()
        window.add_shortcut()
        self.select_app(FIREFOX.id)
        self.assertEqual(self.category_items(), ["Window Management"])
        self.select_app(OUTLOOK.id)
        self.assertEqual(self.category_items(), ["Mail"])
        self.assertNotIn("Window Management", self.category_items())
        self.select_app(FIREFOX.id)
        self.assertEqual(self.category_items(), ["Window Management"])
        self.assertNotEqual(window.category.currentText(), "Mail")

    def test_blank_category_does_not_invent_general(self):
        """Edge case: a blank category is rejected and General is not created.

        Firefox already has one shortcut in Window Management, so that is its
        only category. Outlook already has one shortcut in Mail. Add Shortcut
        is opened on Firefox with a new key combination and a new action, then
        the category text is deleted. Save stays in the editor and asks for a
        category. Firefox still has only the original shortcut and only Window
        Management. General is not created. Outlook's shortcut and Mail
        category are unchanged.
        """
        self.store.save(Shortcut(
            "focus", FIREFOX.id, (17, 75), "Focus address bar", "Window Management"))
        self.store.save(Shortcut(
            "mail", OUTLOOK.id, (17, 78), "New mail", "Mail"))
        outlook_before = [s for s in self.store.shortcuts() if s.app_id == OUTLOOK.id]
        window = self.show_window()
        window.add_shortcut()
        self.select_app(FIREFOX.id)
        window.capture.set_keys((17, 76))
        window.action.setText("Focus location")
        window.category.setEditText("")
        self.assertEqual(window.category.currentText(), "")
        window.save()
        self.assertEqual(window.error.text(),
                         "Choose or enter a category for this application.")
        self.assertTrue(window.editor.isVisible())
        firefox = [s for s in self.store.shortcuts() if s.app_id == FIREFOX.id]
        self.assertEqual([s.id for s in firefox], ["focus"])
        self.assertEqual(self.store.categories(FIREFOX.id), ["Window Management"])
        self.assertNotIn("General", self.store.categories(FIREFOX.id))
        self.assertEqual(
            [s for s in self.store.shortcuts() if s.app_id == OUTLOOK.id], outlook_before)
        self.assertEqual(self.store.categories(OUTLOOK.id), ["Mail"])
