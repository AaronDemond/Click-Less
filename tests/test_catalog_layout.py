"""Main catalog interactions using isolated data and no keyboard monitoring."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QWidget
from PySide6.QtGui import QFontDatabase, QImage, QRegion
from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtTest import QTest

from clickless.storage import Application, REFERENCE_PREFIX, SYSTEM, Shortcut, Store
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


class SelectAllTests(CatalogWindowCase):
    """Exercise the footer through the same controls that change practice selection."""

    def add_beta(self):
        w = self.window
        item, = w.app_list.findItems("Beta", Qt.MatchExactly)
        w.choose_catalog_app(item, toggle=True)
        self.settle()

    def test_single_app(self):
        """Check both Alpha rows for training and persist the change.

        Beta starts enabled, so it must not inflate the count shown for Alpha.
        Compare the live training pool and the saved records independently.
        """
        w = self.window
        w.select_all_button.click()
        self.assertEqual(w.selection_count.text(), "2 shortcuts selected")
        self.assertEqual({s.id for s in w.training_candidates("Alpha")}, {"new", "open"})
        self.assertEqual({s.id for s in w.store.shortcuts() if s.enabled and s.app_id == "Alpha"},
                         {"new", "open"})

    def test_selected_applications_only(self):
        """Start with unchecked rows in three apps and select only two apps.

        Reading the saved IDs catches both updating just the first section and
        accidentally enabling the unselected System Wide shortcut.
        """
        w = self.window
        w.store.save(Shortcut("other", SYSTEM, (17, 75), "Other", enabled=False))
        w.store.set_enabled(["save"], False)
        w.reload()
        self.add_beta()
        w.select_all_button.click()
        self.assertEqual({s.id for s in w.store.shortcuts() if s.enabled}, {"new", "open", "save"})
        self.assertEqual(w.selection_count.text(), "3 shortcuts selected")

    def test_hidden_rows(self):
        """Hide shortcuts independently using Favorites, search and a folded app.

        Keep one matching favorite visible to distinguish enabling the whole
        selection from enabling only the rows shown on screen.
        """
        w = self.window
        w.store.save(Shortcut("print", "Alpha", (17, 80), "Print", enabled=False, favorite=True))
        w.reload()
        self.add_beta()
        w.clear_button.click()
        w.sections["Beta"].disclosure.click()
        w.tabs.button(2).click()
        w.table_search.setText("new")
        w.filter_table()
        self.assertEqual({sid for sid, row in w.rows.items() if not row.isHidden()}, {"new"})
        w.select_all_button.click()
        self.assertEqual(w.checked_ids, {"new", "open", "print", "save"})
        self.assertIn("Beta", w.folded_apps)
        self.assertEqual(w.table_search.text(), "new")

    def test_grouped_practice_rules(self):
        """Include closed groups without making reference or muted rows trainable.

        The footer mirrors manual checks. A muted row can be checked while its
        mute flag still keeps it out of training, and references stay unchecked.
        """
        w = self.window
        builtins = {s.id for s in w.shortcuts if s.app_id == SYSTEM}
        w.store.save(Shortcut("ref", "Alpha", (REFERENCE_PREFIX, 65), "Reference"))
        w.store.save(Shortcut("quiet", "Beta", (17, 77), "Quiet", muted=True, enabled=False))
        w.reload()
        w.show_all_apps()
        w.clear_button.click()
        self.assertFalse(w.table_groups["Beta"][0].isExpanded())
        w.select_all_button.click()
        saved = {s.id: s for s in w.store.shortcuts(include_references=True)}
        self.assertFalse(saved["ref"].enabled)
        self.assertTrue(saved["quiet"].muted)
        self.assertTrue(saved["quiet"].enabled)
        self.assertEqual({s.id for s in w.training_candidates(SYSTEM)}, builtins | {"new", "open", "save"})
        self.assertFalse(w.select_all_button.isEnabled())

    def test_footer_layout_and_availability(self):
        """Keep the two links adjacent when training controls move to a second row.

        Exercise both font sizes at narrow and wide widths. Clearing the last
        selection must make the same Select all control usable again.
        """
        w = self.window
        for large in (False, True):
            w.preview_density(large, {})
            for width in (480, 1120 if large else 920, 1400):
                with self.subTest(large=large, width=width):
                    w.resize(width, 700)
                    self.settle()
                    clear, select = w.clear_button, w.select_all_button
                    self.assertEqual(select.text(), "Select all")
                    self.assertTrue(select.isVisible())
                    self.assertEqual(clear.y(), select.y())
                    self.assertLess(clear.geometry().right(), select.x())
                    self.assertTrue(w.bulk_bar.rect().contains(select.geometry()))
                    for link in (clear, select):
                        self.assertFalse(link.visibleRegion().isEmpty())
                        # Qt's fontless offscreen backend measures each glyph as a square.
                        # Check text fit where the app's actual font is available.
                        if "Segoe UI" in QFontDatabase.families():
                            self.assertGreaterEqual(link.width(), link.sizeHint().width())
                    self.assertTrue(select.isEnabled())
                    select.click()
                    self.assertFalse(select.isEnabled())
                    clear.click()
                    self.assertTrue(select.isEnabled())


class ClassicIconHoverTests(CatalogWindowCase):
    """Render the real editors, including custom painting and Qt stylesheet borders."""

    def setUp(self):
        super().setUp()
        w = self.window
        w.theme.apply("classic")
        w.activateWindow()
        self.settle()
        row = w.rows["open"]
        self.actions = [w.table.itemWidget(row, column) for column in (9, 7, 8)]
        self.priority = w.table.itemWidget(row, 5)
        self.star = w.table.itemWidget(row, 6).findChild(QCheckBox)
        self.icons = [*self.actions, self.priority, self.star, w.settings_button]

    def render(self, widget):
        # Exclude the parent row so the normal row hover tint cannot hide a box.
        image = QImage(widget.size(), QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        widget.render(image, QPoint(), QRegion(), QWidget.DrawChildren)
        return image

    def hover(self, widget):
        QTest.mouseMove(widget, widget.rect().center())
        self.settle()
        self.assertTrue(widget.underMouse(), widget.accessibleName())
        return self.render(widget)

    def green_columns(self, image):
        # A four-pixel band also catches Priority's inset frame. Allow antialiasing
        # on the artwork, but require complete transparency outside it.
        columns = set()
        for x in range(image.width()):
            for y in range(image.height()):
                pixel = image.pixelColor(x, y)
                if min(x, y, image.width()-1-x, image.height()-1-y) < 4:
                    self.assertEqual(pixel.alpha(), 0, (x, y, pixel.name()))
                if pixel.alpha() > 80 and pixel.green() > pixel.red() + 60:
                    columns.add(x)
        self.assertTrue(columns, "Missing green artwork")
        return columns

    def test_action_artwork(self):
        """Each row action must tint the actual graph, pencil or trash artwork
        without filling the hit area or tracing its edges."""
        for action in self.actions:
            with self.subTest(action=action.accessibleName()):
                self.green_columns(self.hover(action))

    def test_priority_pair(self):
        """Look for green strokes on both sides of the gap between the number
        and chevron, with no green frame connecting them."""
        columns = sorted(self.green_columns(self.hover(self.priority)))
        self.assertGreater(max(b - a for a, b in zip(columns, columns[1:])), 3)

    def test_window_activation(self):
        """A separate top-level window takes focus. Compare every hovered pixel
        with the same icon under the pointer after reactivating the catalog."""
        other = QWidget()
        self.addCleanup(other.close)
        other.resize(20, 20)
        other.move(0, 0)
        other.show()
        for icon in self.icons:
            with self.subTest(icon=icon.accessibleName()):
                other.activateWindow()
                self.settle()
                inactive = self.hover(icon)
                self.assertFalse(self.window.isActiveWindow())
                self.window.activateWindow()
                icon.setFocus()
                self.settle()
                self.assertTrue(self.window.isActiveWindow())
                self.assertTrue(icon.hasFocus())
                self.assertEqual(inactive, self.hover(icon))

    def test_focused_hover(self):
        """Force simultaneous focus and hover, including on the separately
        painted favorite star and Settings gear. Neither may draw a rectangle."""
        for icon in self.icons:
            with self.subTest(icon=icon.accessibleName()):
                icon.setFocus()
                image = self.hover(icon)
                self.assertTrue(icon.hasFocus())
                self.green_columns(image)

    def test_leave_and_regular_button(self):
        """Focus alone must not re-tint the pencil after pointer exit. A labeled
        button still darkens on hover and keeps its green keyboard outline."""
        pencil = self.actions[1]
        button = self.window.add_button
        self.hover(pencil)
        rest = button.grab().toImage()
        self.hover(button)
        self.assertFalse(pencil.underMouse())
        pencil.setFocus()
        self.settle()
        self.assertTrue(pencil.hasFocus())
        focused = self.render(pencil)
        button.setFocus()
        self.settle()
        self.assertEqual(focused, self.render(pencil))
        hovered = button.grab().toImage()
        y = hovered.height() // 2
        self.assertEqual(hovered.pixelColor(0, y).name(), "#3fb950")
        self.assertLess(hovered.pixelColor(5, y).lightness(), rest.pixelColor(5, y).lightness())


class CatalogHeaderTests(CatalogWindowCase):
    def bounds(self, control):
        """Compare all header and table edges in window coordinates."""
        return control.rect().translated(control.mapTo(self.window, QPoint()))

    def test_tab_underline(self):
        """The divider starts at All shortcuts and ends at Favorites. Switching
        the active tab must never extend it across the space under search.
        """
        w = self.window
        w.resize(1574, 857)
        for button in w.tabs.buttons():
            button.click()
            self.settle()
            line = self.bounds(w.filter_line)
            self.assertEqual(line.left(), self.bounds(w.tabs.button(0)).left())
            self.assertEqual(line.right(), self.bounds(w.tabs.button(2)).right())
            self.assertEqual(line.top(), self.bounds(button).bottom() + 1)
            self.assertLess(line.right(), self.bounds(w.table_search).left())

    def test_search_alignment(self):
        """Search shares the tab centerline and ends at the table frame even
        as scrolling switches between a populated table and no matches.
        """
        w = self.window
        w.resize(1574, 857)
        for query in ("", "no matching shortcut"):
            QTest.keyClicks(w.table_search, query)
            self.settle()
            search = self.bounds(w.table_search)
            self.assertEqual(search.right(), self.bounds(w.table).right())
            self.assertLessEqual(abs(search.center().y() - self.bounds(w.tabs.button(0)).center().y()), 1)

    def test_narrow_search_above_tabs(self):
        """After shrinking from desktop width, search spans the table above
        all three tabs. The underline remains directly below the selectors.
        """
        w = self.window
        for large in (False, True):
            with self.subTest(large=large):
                w.resize(1574, 857)
                w.preview_density(large, {})
                self.settle()
                w.resize(480, 600)
                self.settle()
                search = self.bounds(w.table_search)
                table = self.bounds(w.table)
                self.assertEqual((search.left(), search.right()), (table.left(), table.right()))
                for button in w.tabs.buttons():
                    tab = self.bounds(button)
                    self.assertLess(search.bottom(), tab.top())
                    self.assertEqual(tab.bottom() + 1, self.bounds(w.filter_line).top())
                    self.assertLess(tab.bottom(), table.top())

    def test_large_search_pill(self):
        """The large field grows with its curved ends. Its outermost pixels
        meet the border at mid-height and stay clear in all four corners.
        """
        w = self.window
        w.resize(1574, 857)
        self.settle()
        height = w.table_search.height()
        w.preview_density(True, {})
        self.settle()
        search = self.bounds(w.table_search)
        self.assertGreater(search.height(), height)
        self.assertEqual(search.right(), self.bounds(w.table).right())
        self.assertLessEqual(abs(search.center().y() - self.bounds(w.tabs.button(0)).center().y()), 1)
        image = w.table_search.grab().toImage()
        for x in (0, image.width() - 1):
            edge = image.pixelColor(x, image.height() // 2)
            for y in (0, image.height() - 1):
                self.assertNotEqual(image.pixelColor(x, y), edge)

    def test_folded_tab_underline(self):
        """The main underline belongs to its tabs. Collapsing a single app
        hides both, and expanding it restores the same bounded divider.
        """
        w = self.window
        original = self.bounds(w.filter_line)
        w.disclosure.click()
        self.settle()
        self.assertFalse(w.filter_line.isVisible())
        w.disclosure.click()
        self.settle()
        self.assertTrue(w.filter_line.isVisible())
        self.assertEqual(self.bounds(w.filter_line), original)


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
    def test_row_checkbox_without_header_checkbox(self):
        """Keep the practice column usable below its blank heading.

        Clicking New should leave its neighbor unchecked and preserve the
        checked Beta shortcut in storage.
        """
        w = self.window
        self.assertFalse(w.table.header().findChildren(QCheckBox))
        self.assertEqual(w.table.headerItem().text(0), "")
        check = w.table.itemWidget(w.rows["new"], 0).findChild(QCheckBox)
        self.assertTrue(check.isVisible())
        check.click()
        self.assertEqual(w.checked_ids, {"new"})
        self.assertEqual({s.id for s in w.store.shortcuts() if s.enabled}, {"new", "save"})

    def test_blank_grouped_header(self):
        """Click the former checkbox location while only Alpha is expanded.

        A checked row in collapsed Beta and unchecked rows in Alpha make
        both unintended bulk operations observable in storage.
        """
        w = self.window
        w.show_all_apps()
        w.toggle_group("Alpha")
        self.settle()
        self.assertTrue(w.table_groups["Alpha"][0].isExpanded())
        self.assertFalse(w.table_groups["Beta"][0].isExpanded())
        header = w.table.header()
        self.assertFalse(header.findChildren(QCheckBox))
        point = QPoint(header.sectionViewportPosition(0) + header.sectionSize(0)//2, header.height()//2)
        QTest.mouseClick(header.viewport(), Qt.LeftButton, Qt.NoModifier, point)
        self.settle()
        self.assertEqual(w.checked_ids, {"save"})
        self.assertEqual({s.id for s in w.store.shortcuts() if s.enabled}, {"save"})
        self.assertTrue(w.table_groups["Alpha"][0].isExpanded())
        self.assertFalse(w.table_groups["Beta"][0].isExpanded())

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
        """Select and clear Alpha from the footer while Beta remains enabled.
        Read back the saved records to catch accidental cross-app bulk edits.
        """
        w = self.window
        w.select_all_button.click()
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


class StackedCatalogTests(CatalogWindowCase):
    def setUp(self):
        super().setUp()
        self.window.resize(1200, 760)
        self.settle()

    def point(self, name):
        view = self.window.app_list
        item, = view.findItems(name, Qt.MatchExactly)
        return view.visualItemRect(item).center()

    def click_app(self, name, modifier=Qt.ControlModifier):
        QTest.mouseClick(self.window.app_list.viewport(), Qt.LeftButton, modifier, self.point(name))
        self.settle()

    def test_app_hover_cursor(self):
        """Moving across sidebar entries should leave the normal arrow in place.
        Hover alone must neither start a drag nor change the selected application.
        """
        w = self.window
        viewport = w.app_list.viewport()
        for name in ("Alpha", "Beta"):
            QTest.mouseMove(viewport, self.point(name))
            self.settle()
            self.assertEqual(viewport.cursor().shape(), Qt.ArrowCursor)
        self.assertEqual(w.selected_apps, ["Alpha"])

    def test_fold_lower_table(self):
        """Collapse only Beta and leave its title row available for reopening.
        Alpha's shortcuts should still have their interactive editors mounted.
        """
        w = self.window
        self.click_app("Beta")
        beta = w.sections["Beta"]
        height = w.table.height()
        QTest.mouseClick(beta.disclosure, Qt.LeftButton)
        self.settle()
        self.assertTrue(beta.picture.isVisible())
        self.assertTrue(beta.disclosure.isVisible())
        self.assertEqual(beta.disclosure.themed_icon.name, "right")
        self.assertFalse(beta.tabs.button(0).isVisible())
        self.assertFalse(beta.header.isVisible())
        self.assertLess(w.table.height(), height)
        self.assertEqual(w.mounted, {"new", "open"})

    def test_reopen_preserves_app_tab(self):
        """Folding a Selected table must not disable any practice shortcuts.
        The same tab and checked row should return when the table is reopened.
        """
        w = self.window
        self.click_app("Beta")
        beta = w.sections["Beta"]
        beta.tabs.button(1).click()
        beta.disclosure.click()
        self.settle()
        self.assertIn("save", w.checked_ids)
        beta.disclosure.click()
        self.settle()
        self.assertEqual(beta.tabs.checkedId(), 1)
        self.assertEqual(beta.disclosure.themed_icon.name, "down")
        self.assertTrue(beta.header.isVisible())
        self.assertTrue(w.table.itemWidget(w.rows["save"], 0).findChild(QCheckBox).isChecked())

    def test_fold_first_search(self):
        """Search belongs to the stack even though it shares the top tab row.
        A query should still filter Beta without reopening the first table.
        """
        w = self.window
        self.click_app("Beta")
        w.disclosure.click()
        self.settle()
        self.assertTrue(w.table_search.isVisible())
        self.assertFalse(w.tabs.button(0).isVisible())
        QTest.keyClicks(w.table_search, "new")
        self.settle()
        self.assertTrue(w.sections["Beta"].empty.isVisible())
        self.assertFalse(w.mounted)
        w.table_search.selectAll()
        QTest.keyClicks(w.table_search, "save")
        self.settle()
        self.assertEqual(w.mounted, {"save"})
        self.assertTrue(w.table_groups["Alpha"][0].isHidden())

    def test_fold_all_both_sizes(self):
        """Keep both disclosure controls reachable with every table folded.
        Changing density rebuilds group headers and must preserve the folded state.
        """
        w = self.window
        self.click_app("Beta")
        w.disclosure.click()
        w.sections["Beta"].disclosure.click()
        self.settle()
        for large in (False, True):
            w.preview_density(large, None)
            self.settle()
            self.assertFalse(w.mounted)
            for button in (w.disclosure, w.sections["Beta"].disclosure):
                self.assertFalse(button.visibleRegion().isEmpty())
                self.assertIn("Expand", button.accessibleName())
        w.sections["Beta"].disclosure.click()
        self.settle()
        self.assertEqual(w.mounted, {"save"})

    def test_fold_single_app(self):
        """A lone folded app needs no frame, filters or empty-results message.
        Restore the original rows and height when the title control is used again.
        """
        w = self.window
        height = w.table.height()
        w.disclosure.click()
        self.settle()
        self.assertTrue(w.app_title.isVisible())
        self.assertFalse(w.table.isVisible())
        self.assertFalse(w.table_search.isVisible())
        self.assertFalse(w.empty.isVisible())
        w.disclosure.click()
        self.settle()
        self.assertTrue(w.table.isVisible())
        self.assertTrue(w.table_search.isVisible())
        self.assertEqual(w.table.height(), height)
        self.assertEqual(w.mounted, {"new", "open"})

    def test_shift_down(self):
        """The two endpoints and every app between them should be highlighted.
        Check the rendered group order as well as the sidebar selection.
        """
        w = self.window
        self.click_app("System Wide", Qt.NoModifier)
        self.click_app("Beta", Qt.ShiftModifier)
        self.assertEqual(w.selected_apps, ["system", "Alpha", "Beta"])
        self.assertEqual(len(w.app_list.selectedItems()), 3)
        self.assertEqual(w.current_group_order(), w.selected_apps)

    def test_shift_up(self):
        """An upward range keeps the starting app first in the stack.
        Sorting the selection by sidebar index would incorrectly reverse it.
        """
        w = self.window
        self.click_app("Beta", Qt.NoModifier)
        self.click_app("System Wide", Qt.ShiftModifier)
        self.assertEqual(w.current_group_order(), ["Beta", "Alpha", "system"])
        self.assertEqual(w.app_title.full_text, "Beta")

    def test_shift_adjust_range(self):
        """Shift-click changes the far endpoint without moving the anchor.
        Shrinking to one app should also bring the ordinary table header back.
        """
        w = self.window
        self.click_app("System Wide", Qt.NoModifier)
        self.click_app("Beta", Qt.ShiftModifier)
        self.click_app("Alpha", Qt.ShiftModifier)
        self.assertEqual(w.selected_apps, ["system", "Alpha"])
        self.click_app("Beta", Qt.ShiftModifier)
        self.assertEqual(w.selected_apps, ["system", "Alpha", "Beta"])
        self.click_app("System Wide", Qt.ShiftModifier)
        self.assertEqual(w.selected_apps, ["system"])
        self.assertFalse(w.table.isHeaderHidden())
        self.assertTrue(w.table.mask().isEmpty())

    def test_shift_filtered(self):
        """Searching for 'e' hides Alpha between System Wide and Beta.
        Clearing the filter should reveal Alpha without adding it to the stack.
        """
        w = self.window
        w.app_search.setText("e")
        self.settle()
        self.click_app("System Wide", Qt.NoModifier)
        self.click_app("Beta", Qt.ShiftModifier)
        w.app_search.clear()
        self.settle()
        self.assertEqual(w.selected_apps, ["system", "Beta"])
        self.assertTrue(w.rows["new"].isHidden())
        self.assertEqual(len(w.app_list.selectedItems()), 2)

    def test_ctrl_shift_add_range(self):
        """Keep an earlier selection outside the new range, without duplicates.
        The Ctrl-click on Alpha sets the starting point for the added range.
        """
        w = self.window
        self.click_app("System Wide", Qt.NoModifier)
        self.click_app("Alpha")
        self.click_app("Beta", Qt.ControlModifier | Qt.ShiftModifier)
        self.assertEqual(w.selected_apps, ["system", "Alpha", "Beta"])
        self.assertEqual(len(w.sections), 3)

    def test_scrolled_section_borders(self):
        """Scroll until the final table is visible and inspect both frame edges.
        Only the title and tabs should interrupt the frame in either density.
        """
        w = self.window
        w.resize(1000, 500)
        self.click_app("System Wide", Qt.NoModifier)
        self.click_app("Beta", Qt.ShiftModifier)
        for large in (False, True):
            w.preview_density(large, None)
            self.settle()
            w.table.scrollToBottom()
            self.settle()
            self.assertGreater(w.table.verticalScrollBar().value(), 0)
            section = w.sections["Beta"]
            self.assertGreaterEqual(section.picture.y(), 32 if large else 24)
            title_y = section.picture.mapTo(w.table, section.picture.rect().center()).y()
            header_y = section.header.mapTo(w.table, section.header.rect().center()).y()
            for x in (0, w.table.width()-1):
                self.assertFalse(w.table.mask().contains(QPoint(x, title_y)))
                self.assertTrue(w.table.mask().contains(QPoint(x, header_y)))

    def test_click_order(self):
        """Choose Beta first to distinguish click order from alphabetical order.
        Check both the painted sidebar selection and actual row positions.
        """
        w = self.window
        self.click_app("Beta", Qt.NoModifier)
        self.click_app("Alpha")
        self.assertEqual({i.text() for i in w.app_list.selectedItems()}, {"Alpha", "Beta"})
        self.assertEqual(w.app_title.full_text, "Beta")
        self.assertLess(w.table.visualItemRect(w.rows["save"]).bottom(),
                        w.table.visualItemRect(w.rows["new"]).top())
        self.assertTrue(w.sections["Alpha"].header.isVisible())
        self.assertEqual(w.store.app_order(), [])

    def test_shared_search(self):
        """Use the same action word in both selected apps and an unselected app.
        Only selected shortcuts should enter ranking and appear in the results.
        """
        w = self.window
        w.store.save(Shortcut("extra", "Beta", (17, 78), "New tab"))
        w.store.save(Shortcut("outside", "system", (17, 16, 78), "New task"))
        w.reload()
        self.click_app("Beta")
        self.assertEqual(w.table_search.placeholderText(), "Search")
        QTest.keyClicks(w.table_search, "new")
        self.settle()
        self.assertNotIn("outside", w.search_ids)
        self.assertEqual(w.mounted, {"new", "extra"})

    def test_remove_and_plain_click(self):
        """Removing the first app promotes the next one to the top.
        A plain click on an already highlighted app must also exit stacking.
        """
        w = self.window
        self.click_app("Beta", Qt.MetaModifier)
        self.assertEqual(len(w.sections), 2)
        self.click_app("Alpha")
        self.assertEqual(w.mounted, {"save"})
        self.click_app("Alpha")
        self.click_app("Alpha", Qt.NoModifier)
        self.assertFalse(w.sections)
        self.assertFalse(w.table.isHeaderHidden())
        self.assertEqual(w.mounted, {"new", "open"})
        self.assertEqual([i.text() for i in w.app_list.selectedItems()], ["Alpha"])

    def test_keep_last_app(self):
        """A toggle on the only selected entry must keep a navigable catalog.
        The sidebar and title must agree with the still-mounted shortcuts.
        """
        w = self.window
        self.click_app("Alpha")
        self.assertEqual([i.text() for i in w.app_list.selectedItems()], ["Alpha"])
        self.assertEqual(w.app_title.full_text, "Alpha")
        self.assertEqual(w.mounted, {"new", "open"})

    def test_local_filters_and_controls(self):
        """Both stacked headers omit the checkbox, while row controls stay local.
        Alpha's Favorites filter and disabled shortcuts must survive those edits.
        """
        w = self.window
        self.click_app("Beta")
        w.tabs.button(2).click()
        beta = w.sections["Beta"]
        beta.tabs.button(1).click()
        self.settle()
        self.assertEqual(w.mounted, {"new", "save"})
        for section in w.sections.values():
            self.assertFalse(section.header.findChildren(QCheckBox))
        w.table.itemWidget(w.rows["save"], 0).findChild(QCheckBox).click()
        self.settle()
        self.assertTrue(beta.empty.isVisible())
        self.assertEqual(w.mounted, {"new"})
        beta.tabs.button(0).click()
        self.settle()
        w.table.itemWidget(w.rows["save"], 6).findChild(QCheckBox).click()
        beta.tabs.button(2).click()
        self.settle()
        self.assertEqual(w.mounted, {"new", "save"})
        self.assertFalse(w.checked_ids)
        self.assertTrue(next(s for s in w.store.shortcuts() if s.id == "save").favorite)

    def test_clear_no_results(self):
        """Both empty tables must keep their headings and local filter state.
        Clearing the shared query should bring back only rows allowed by each tab.
        """
        w = self.window
        self.click_app("Beta")
        w.tabs.button(2).click()
        QTest.keyClicks(w.table_search, "zzzzzzzzzz")
        self.settle()
        self.assertFalse(w.mounted)
        self.assertTrue(all(section.empty.isVisible() for section in w.sections.values()))
        w.table_search.selectAll()
        QTest.keyClick(w.table_search, Qt.Key_Backspace)
        self.settle()
        self.assertEqual(w.mounted, {"new", "save"})
        self.assertTrue(all(section.empty.isHidden() for section in w.sections.values()))

    def test_drag_preserves_stack(self):
        """Drag the second selected app above the first in the sidebar.
        The persisted order includes unselected apps and cannot reorder the stack.
        """
        w = self.window
        self.click_app("Beta")
        view = w.app_list.viewport()
        target = self.point("Alpha") - QPoint(0, 8)
        QTest.mousePress(view, Qt.LeftButton, pos=self.point("Beta"))
        QTest.mouseMove(view, target)
        QTest.mouseRelease(view, Qt.LeftButton, pos=target)
        self.settle()
        self.assertEqual(w.store.app_order(), ["system", "Beta", "Alpha"])
        self.assertEqual(w.selected_apps, ["Alpha", "Beta"])
        self.assertEqual(len(w.app_list.selectedItems()), 2)
        self.assertLess(w.table.visualItemRect(w.rows["new"]).top(),
                        w.table.visualItemRect(w.rows["save"]).top())

    def test_scroll_both_sizes(self):
        """A long first table should push Beta below the initial viewport.
        Scroll to the end in each mode and interact with a freshly mounted row.
        """
        w = self.window
        for i in range(20):
            w.store.save(Shortcut(f"cmd{i}", "Alpha", (17, 16, 65+i), f"Command {i}"))
        w.reload()
        self.click_app("Beta")
        for large in (False, True):
            w.preview_density(large, None)
            w.table.scrollToTop()
            self.settle()
            self.assertNotIn("save", w.mounted)
            w.table.scrollToBottom()
            self.settle()
            self.assertIn("save", w.mounted)
            self.assertTrue(w.table.viewport().rect().contains(w.table.visualItemRect(w.rows["save"])))
            check = w.table.itemWidget(w.rows["save"], 0).findChild(QCheckBox)
            before = check.isChecked()
            check.click()
            self.settle()
            self.assertNotEqual("save" in w.checked_ids, before)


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
