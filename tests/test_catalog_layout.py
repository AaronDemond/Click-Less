"""Main catalog interactions using isolated data and no keyboard monitoring."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QCheckBox
from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtTest import QTest

from clickless.storage import Application, Shortcut, Store
from clickless.ui import MainWindow


class CatalogWindowCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        store = Store(Path(directory.name) / "state.sqlite3")
        store.upsert_apps([Application(name, name, f"C:/{name}.exe") for name in ("Alpha", "Beta")])
        store.save(Shortcut("new", "Alpha", (17, 78), "New", enabled=False, favorite=True))
        store.save(Shortcut("open", "Alpha", (17, 79), "Open", enabled=False))
        store.save(Shortcut("save", "Beta", (17, 83), "Save"))
        self.window = MainWindow(store, monitor=False, discover=False)
        self.addCleanup(self.window.close)
        self.window.show()
        self.window.app_list.setCurrentItem(self.window.app_list.findItems("Alpha", Qt.MatchExactly)[0])
        self.settle()

    def settle(self):
        # Let queued layout and editor mounting finish before inspecting visible rows.
        for _ in range(3):
            self.app.processEvents()


class CatalogLayoutTests(CatalogWindowCase):
    def test_switch_application(self):
        """Switching sidebar entries must replace the heading and mounted rows.
        The sidebar count describes the whole app, independent of checked state.
        """
        w = self.window
        w.app_list.setCurrentItem(w.app_list.findItems("Beta", Qt.MatchExactly)[0])
        self.settle()
        self.assertEqual(w.app_title.full_text, "Beta")
        self.assertEqual(w.app_list.currentItem().data(Qt.UserRole+1), 1)
        self.assertEqual(w.mounted, {"save"})

    def test_selected_tab(self):
        """A real row checkbox drives both the footer and the Selected filter.
        Leave a second row unchecked so an unfiltered result fails the test.
        """
        w = self.window
        w.table.itemWidget(w.rows["new"], 0).findChild(QCheckBox).click()
        self.assertEqual(w.selection_count.text(), "1 shortcut selected")
        w.tabs.button(1).click()
        self.settle()
        self.assertEqual(w.mounted, {"new"})

    def test_empty_sidebar_search(self):
        """An unmatched app query only hides navigation entries.
        Clearing it should reveal the same active application and catalog.
        """
        w = self.window
        w.app_search.setText("missing")
        self.settle()
        self.assertTrue(all(w.app_list.item(i).isHidden() for i in range(w.app_list.count())))
        w.app_search.clear()
        self.settle()
        self.assertEqual(w.active_app, "Alpha")
        self.assertEqual(w.mounted, {"new", "open"})

    def test_clear_is_local(self):
        """Clearing Alpha must leave Beta enabled in persistent storage.
        Read back the saved records to catch accidental cross-app bulk edits.
        """
        w = self.window
        w.table.header().check.click()
        self.assertEqual(w.selection_count.text(), "2 shortcuts selected")
        w.clear_button.click()
        self.assertEqual({s.id for s in w.store.shortcuts() if s.enabled}, {"save"})

    def test_last_favorite(self):
        """Unstarring the only favorite should immediately show the empty state.
        No stale interactive row should remain mounted over the message.
        """
        w = self.window
        w.tabs.button(2).click()
        self.settle()
        w.table.itemWidget(w.rows["new"], 6).findChild(QCheckBox).click()
        self.settle()
        self.assertTrue(w.empty.isVisible())
        self.assertFalse(w.mounted)

    def test_minimum_width(self):
        """At 480 by 400, both training buttons must fit and remain visible.
        Horizontal scrolling keeps the trailing actions reachable in a narrow table.
        """
        w = self.window
        w.resize(480, 400)
        self.settle()
        for widget in (w.train_button, w.begin_button, w.table):
            self.assertFalse(widget.visibleRegion().isEmpty())
            self.assertTrue(w.rect().contains(widget.mapTo(w, widget.rect().bottomRight())))
        self.assertGreater(w.table.horizontalScrollBar().maximum(), 0)


class SidebarInteractionTests(CatalogWindowCase):
    def sidebar_order(self):
        view = self.window.app_list
        return [view.item(i).data(Qt.UserRole) for i in range(view.count())]

    def point(self, name):
        view = self.window.app_list
        item, = view.findItems(name, Qt.MatchExactly)
        return view.visualItemRect(item).center()

    def start_drag(self):
        """Start on the inactive Beta row and cross the midpoint of Alpha."""
        viewport = self.window.app_list.viewport()
        target = self.point("Alpha") - QPoint(0, 8)
        QTest.mousePress(viewport, Qt.LeftButton, pos=self.point("Beta"))
        QTest.mouseMove(viewport, target)
        return viewport, target

    def test_header_dialogs(self):
        """The question mark and cog precede Add in that order.
        Click each button and inspect its real modal dialog before dismissing
        it, so a swapped connection or an unconnected icon cannot pass.
        """
        w = self.window
        titles = []

        def dismiss():
            dialog = self.app.activeModalWidget()
            if dialog:
                titles.append(dialog.windowTitle())
                dialog.reject()

        self.assertLess(w.help_button.x(), w.settings_button.x())
        self.assertLess(w.settings_button.x(), w.add_button.x())
        for button in (w.help_button, w.settings_button):
            QTimer.singleShot(0, dismiss)
            QTest.mouseClick(button, Qt.LeftButton)
            self.settle()
        self.assertEqual(titles, ["Click Less Help", "Settings"])

    def test_animated_reorder(self):
        """The lifted row must track the sidebar, with other rows moving
        toward the gap before release. Only dropping should persist the order,
        with both the grouped table and sidebar still showing the same order.
        """
        w = self.window
        expected = self.sidebar_order()
        expected[-2:] = ["Beta", "Alpha"]
        viewport, target = self.start_drag()
        self.assertIs(w._drag_overlay.parentWidget(), viewport)
        self.assertFalse(w._drag_overlay.ghost.isNull())
        self.assertEqual(w._drag_anim.duration(), 180)
        w._drag_anim.setCurrentTime(90)
        self.assertTrue(w._drag_overlay.ghost_rect.contains(target))
        start, end = w._drag_from["Alpha"], w._drag_to["Alpha"]
        self.assertLess(start, w._shown_drag_ys({"Alpha": start})["Alpha"])
        self.assertLess(w._shown_drag_ys({"Alpha": start})["Alpha"], end)
        self.assertEqual(w.store.app_order(), [])
        QTest.mouseRelease(viewport, Qt.LeftButton, pos=target)
        self.settle()
        self.assertEqual(self.sidebar_order(), expected)
        self.assertEqual(w.current_group_order(), expected)
        self.assertEqual(w.store.app_order(), expected)
        self.assertEqual(w.active_app, "Alpha")

    def test_small_move_selects_without_dragging(self):
        """Hand jitter below the system drag threshold is still a click.
        It should navigate to Beta without creating an overlay or saving an order.
        """
        w = self.window
        viewport = w.app_list.viewport()
        start = self.point("Beta")
        end = start + QPoint(1, 0)
        QTest.mousePress(viewport, Qt.LeftButton, pos=start)
        QTest.mouseMove(viewport, end)
        self.assertIsNone(w._drag_overlay)
        QTest.mouseRelease(viewport, Qt.LeftButton, pos=end)
        self.settle()
        self.assertEqual(w.active_app, "Beta")
        self.assertEqual(w.store.app_order(), [])

    def test_escape_during_drag(self):
        """Escape must take precedence over the main window shortcut.
        A subsequent mouse release must not resurrect a cancelled drop.
        """
        w = self.window
        original = self.sidebar_order()
        viewport, target = self.start_drag()
        self.assertIsNotNone(w._drag_overlay)
        QTest.keyClick(w.app_list, Qt.Key_Escape)
        QTest.mouseRelease(viewport, Qt.LeftButton, pos=target)
        self.settle()
        self.assertIsNone(w._drag_overlay)
        self.assertEqual(self.sidebar_order(), original)
        self.assertEqual(w.store.app_order(), [])
        self.assertEqual(w.active_app, "Alpha")

    def test_filtered_reorder(self):
        """Hide System Wide between two matching applications.
        Swapping the matches must leave the hidden entry in its original slot
        when the user clears the filter, including in the saved order.
        """
        w = self.window
        system = self.sidebar_order()[0]
        w.app_order = ["Alpha", system, "Beta"]
        w.refresh_table()
        w.app_search.setText("a")
        self.settle()
        self.assertTrue(w.app_list.item(1).isHidden())
        viewport, target = self.start_drag()
        QTest.mouseRelease(viewport, Qt.LeftButton, pos=target)
        self.settle()
        w.app_search.clear()
        self.settle()
        self.assertEqual(self.sidebar_order(), ["Beta", system, "Alpha"])
        self.assertEqual(w.store.app_order(), self.sidebar_order())
