"""Main catalog interactions using isolated data and no keyboard monitoring."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox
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


class CatalogDensityTests(CatalogWindowCase):
    def test_full_rows(self):
        """Count complete rows at the reference window's client size.
        Check actual editor bounds so shrinking just the row hint cannot pass.
        """
        w = self.window
        for i in range(20):
            w.store.save(Shortcut(f"item{i}", "Alpha", (17, 16, 65+i), f"Command {i}"))
        w.reload()
        w.resize(1574, 857)
        self.settle()
        table = w.table
        visible = [row for row in w.rows.values() if table.visualItemRect(row).isValid()
                   and table.viewport().rect().contains(table.visualItemRect(row))]
        self.assertGreaterEqual(len(visible), 15)
        for row in visible:
            for col in (0, 1, 5, 6, 7, 8, 9):
                cell = table.visualRect(table.indexFromItem(row, col))
                self.assertTrue(cell.contains(table.itemWidget(row, col).geometry()))

    def test_navigation_density(self):
        """Keep space for applications and shortcut data on a desktop.
        Measure rendered controls after layout, including the footer margins.
        """
        w = self.window
        w.resize(1574, 857)
        self.settle()
        self.assertLessEqual(w.app_list.sizeHintForRow(0), 38)
        self.assertLessEqual(w.sidebar.width(), 270)
        self.assertLessEqual(w.table_search.height(), 34)
        self.assertLessEqual(w.table.header().height(), 38)
        self.assertLessEqual(w.table.mapTo(w, QPoint()).y(), 110)
        self.assertLessEqual(w.footer.parentWidget().height(), 54)

    def test_small_window_controls(self):
        """At minimum size the footer stacks and the sidebar narrows.
        Both training actions and app navigation must retain usable space.
        """
        w = self.window
        w.resize(480, 400)
        self.settle()
        self.assertEqual((w.width(), w.height()), (480, 400))
        for control in (w.app_search, w.app_list, w.train_button, w.begin_button):
            self.assertFalse(control.visibleRegion().isEmpty())
            self.assertTrue(w.rect().contains(control.mapTo(w, control.rect().bottomRight())))
        self.assertFalse(w.train_button.geometry().intersects(w.begin_button.geometry()))

    def test_long_names(self):
        """Long labels should elide without displacing adjacent controls.
        Full names remain available through the title and action tooltips.
        """
        w = self.window
        name = "Long application name " * 12
        action = ("Unusually descriptive action " * 12).strip()
        w.apps["Alpha"] = Application("Alpha", name, "C:/Alpha.exe")
        w.store.save(Shortcut("long", "Alpha", (17, 76), action))
        w.reload()
        w.resize(960, 620)
        self.settle()
        self.assertNotEqual(w.app_title.text(), name)
        self.assertEqual(w.app_title.toolTip(), name)
        row = w.rows["long"]
        self.assertIn(action, row.toolTip(2))
        self.assertLess(w.table.columnWidth(2), w.table.fontMetrics().horizontalAdvance(action))
        self.assertFalse(w.table.horizontalScrollBar().isVisible())

    def test_chord_clearance(self):
        """Render a four-key chord in a real row and check both edges.
        The keycap borders should leave clear pixels above and below.
        """
        w = self.window
        w.store.save(Shortcut("chord", "Alpha", (17, 16, 18, 75), "Chord"))
        w.reload()
        self.settle()
        row = w.rows["chord"]
        caps = w.table.itemWidget(row, 1)
        self.assertEqual(len(caps.keys), 4)
        self.assertLessEqual(caps.height(), w.table.visualItemRect(row).height())
        image = caps.grab().toImage()
        for y in (0, image.height()-1):
            self.assertTrue(all(image.pixel(x, y) == image.pixel(0, y) for x in range(image.width())))
        self.assertGreater(len({image.pixel(x, image.height()//2) for x in range(image.width())}), 2)

    def test_settings_field(self):
        """Open Settings to exercise the shared stylesheet outside the catalog.
        The scheme selector must have room for its text and dropdown arrow.
        """
        dimensions = []

        def inspect_settings():
            dialog = self.app.activeModalWidget()
            try:
                field = dialog.findChild(QComboBox, "colorScheme")
                metrics = field.fontMetrics()
                dimensions.extend([field.font().pixelSize(), field.height()-metrics.height(),
                                   field.width()-metrics.horizontalAdvance(field.currentText())])
            finally:
                dialog.reject()

        QTimer.singleShot(0, inspect_settings)
        self.window.practice_dialog()
        size, vertical, horizontal = dimensions
        self.assertIn(size, (13, 14))
        self.assertGreaterEqual(vertical, 4)
        self.assertGreaterEqual(horizontal, 30)


class LargeModeTests(CatalogWindowCase):
    def settings(self, edit, save=True):
        """Exercise the real modal dialog and propagate callback failures to unittest."""
        errors = []

        def interact():
            dialog = self.app.activeModalWidget()
            try:
                edit(dialog.findChild(QCheckBox, "largeMode"), dialog)
            except Exception as error:
                errors.append(error)
            finally:
                dialog.accept() if save and not errors else dialog.reject()

        QTimer.singleShot(0, interact)
        self.window.practice_dialog()
        self.settle()
        if errors:
            raise errors[0]

    def test_existing_profile_defaults_compact(self):
        """An existing catalog without size metadata should keep the compact layout.
        Opening and cancelling Settings must not opt the user into Large mode.
        """
        self.settings(lambda box, _: self.assertFalse(box.isChecked()), save=False)
        self.assertEqual(self.window.table.font().pixelSize(), 14)
        self.assertEqual(self.window.table.visualItemRect(self.window.rows["new"]).height(), 36)
        self.assertFalse(self.window.store.get_large_mode())

    def test_large_preview(self):
        """Check the previous desktop dimensions while Settings is still open.
        Include painted list items, the table, and the separate shortcut editor.
        """
        w = self.window
        w.resize(1574, 857)
        self.settle()

        def preview(box, dialog):
            box.click()
            self.settle()
            self.assertEqual(w.table.font().pixelSize(), 18)
            self.assertEqual(w.app_title.font().pixelSize(), 40)
            self.assertEqual(w.sidebar.width(), 335)
            self.assertEqual(w.app_list.sizeHintForRow(0), 50)
            self.assertEqual(w.table.visualItemRect(w.rows["new"]).height(), 54)
            self.assertEqual(w.table.itemWidget(w.rows["new"], 7).iconSize().width(), 27)
            self.assertEqual(w.save_button.height(), 51)
            self.assertFalse(w.store.get_large_mode())

        self.settings(preview)

    def test_saved_mode_survives_restart(self):
        """Reopen the on-disk profile through another store connection.
        The startup path must apply Large mode before the first rows appear.
        """
        self.settings(lambda box, _: box.click())
        path = self.window.store.db.execute("PRAGMA database_list").fetchone()[2]
        self.window.close()
        reopened = MainWindow(Store(Path(path)), monitor=False, discover=False)
        self.addCleanup(reopened.close)
        reopened.show()
        self.settle()
        self.assertEqual(reopened.table.header().height(), 54)
        self.assertEqual(reopened.table.font().pixelSize(), 18)

    def test_cancel_restores_saved_large_mode(self):
        """Cancel a compact preview starting from a saved Large preference.
        Check the live window as well as the preference read by the next launch.
        """
        # Narrow windows intentionally cap the heading at 21 px in both modes.
        self.window.resize(1574, 857)
        self.settle()
        self.settings(lambda box, _: box.click())
        self.settings(lambda box, _: box.click(), save=False)
        self.assertTrue(self.window.store.get_large_mode())
        self.assertEqual(self.window.table.header().height(), 54)
        self.assertEqual(self.window.app_title.font().pixelSize(), 40)

    def test_return_to_compact(self):
        """Editors reused after toggling twice must fit the smaller rows again.
        Check keycaps, favorite and action buttons on the originally visible app.
        """
        w = self.window
        self.settings(lambda box, _: box.click())
        self.settings(lambda box, _: box.click())
        self.assertFalse(w.store.get_large_mode())
        self.assertEqual(w.active_app, "Alpha")
        row = w.rows["new"]
        self.assertEqual(w.table.visualItemRect(row).height(), 36)
        self.assertEqual(w.table.itemWidget(row, 1).minimumHeight(), 30)
        self.assertEqual(w.table.itemWidget(row, 6).findChild(QCheckBox).height(), 30)
        self.assertEqual(w.table.itemWidget(row, 7).iconSize().width(), 20)

    def test_color_and_practice_independence(self):
        """Preview a different palette after enlarging the interface.
        Saving both choices should leave automatic practice configuration intact.
        """
        w = self.window
        before = w.store.get_settings().copy()
        original = w.theme.scheme

        def change_both(box, dialog):
            box.click()
            scheme = dialog.findChild(QComboBox, "colorScheme")
            scheme.setCurrentIndex((scheme.currentIndex()+1) % scheme.count())

        self.settings(change_both)
        self.assertNotEqual(w.theme.scheme, original)
        self.assertEqual(w.table.font().pixelSize(), 18)
        self.assertEqual(w.store.get_settings(), before)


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
