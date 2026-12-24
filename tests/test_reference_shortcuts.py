"""Reference classification through the editor, Markdown, SQLite and practice paths.

Use a fresh database and offscreen Qt widgets. Never start keyboard monitoring,
application discovery or a practice session on the developer's desktop.
"""
import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QCheckBox

from clickless.markdown_import import preview
from clickless.storage import Application, Shortcut, Store
from clickless.trainer import Foreground, Trainer
from clickless.ui import MainWindow
from clickless.windows import key_labels


class ReferenceShortcuts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "shortcuts.sqlite3"
        self.store = Store(self.path)
        self.store.upsert_apps([Application("vim", "Vim", "vim.exe"),
                                Application("other", "Other", "other.exe")])
        self.window = None
        self.addCleanup(self.close_store)

    def close_store(self):
        if self.window:
            self.window.close()  # MainWindow owns and closes its store.
            self.window = None
            self.app.processEvents()
        else:
            self.store.close()

    def reopen(self):
        self.close_store()
        self.store = Store(self.path)

    def show_window(self):
        self.window = MainWindow(self.store, monitor=False, discover=False)
        self.window.show()
        self.app.processEvents()
        return self.window

    def vim_rows(self):
        return [s for s in self.store.shortcuts(include_references=True) if s.app_id == "vim"]

    def reference_editor(self):
        window = self.show_window()
        window.add_shortcut()
        window.app_combo.setCurrentIndex(window.app_combo.findData("vim"))
        window.category.setCurrentText("Navigation")
        window.shortcut_mode.setCurrentText("Reference")
        window.action.setText("Look up command")
        return window

    def test_explicit_reference_controls(self):
        """Reference accepts text without offering recording or a practice override.

        Changing application refreshes categories and must leave the field blank.
        """
        window = self.reference_editor()
        window.sequence_input.setText("Ctrl + click")
        self.assertFalse(window.sequence_input.isHidden())
        self.assertTrue(window.capture.isHidden())
        self.assertTrue(window.sequence_override.isHidden())
        for app in ("vim", "other"):
            window.app_combo.setCurrentIndex(window.app_combo.findData(app))
            self.assertFalse(window.category.isEnabled())
            self.assertFalse(window.add_category_button.isEnabled())
            self.assertEqual(window.category.currentText(), "")
            self.assertEqual(window.category.lineEdit().placeholderText(), "Disabled")

    def test_explicit_reference_roundtrip(self):
        """Save literal punctuation, Unicode and surrounding spaces without parsing.

        The database owns the category even though the editor displays no value.
        """
        window = self.reference_editor()
        text = "  Ctrl + {文字} → click  "
        window.sequence_input.setText(text)
        window.save()
        self.reopen()
        saved, = self.vim_rows()
        self.assertEqual(saved.category, "Reference")
        self.assertEqual(key_labels(saved.display_keys), [text])
        window = self.show_window()
        window.open_editor(saved.id)
        self.assertEqual(window.shortcut_mode.currentText(), "Reference")
        self.assertEqual(window.sequence_input.text(), text)
        self.assertEqual(window.category.currentText(), "")
        self.assertEqual(window.editor_keys(), saved.keys)

    def test_explicit_reference_practice(self):
        """A single letter would normally qualify for automatic practice.

        Check both the Train list and automatic selection after saving it explicitly.
        """
        window = self.reference_editor()
        window.sequence_input.setText("x")
        window.save()
        saved, = self.vim_rows()
        self.assertTrue(saved.reference_only)
        self.assertFalse(saved.enabled)
        self.assertEqual(window.training_candidates("vim"), [])
        self.assertFalse(Trainer.practice_candidate(replace(saved, enabled=True)))

    def test_explicit_reference_usage(self):
        """A real typed shortcut and a reference can share the same text.

        Feed the configured observer a matching event and verify only the real
        shortcut receives a use, leaving the reference's daily history at zero.
        """
        self.store.save(Shortcut("real", "vim", (-1, ord("x")), "Delete", "Edit"))
        window = self.reference_editor()
        window.sequence_input.setText("x")
        window.save()
        matches = window.observer.usage.match((88,), Foreground("vim.exe", os.getpid()+1), lambda: "x")
        self.assertEqual(matches, {"real"})
        for sid in matches:
            window.record_usage(sid)
        reference, = [s for s in self.vim_rows() if s.reference_only]
        self.assertEqual(reference.uses, 0)
        self.assertFalse(any(count for _, count in self.store.usage_history(reference.id)))

    def test_explicit_reference_switch_back(self):
        """Leaving Reference restores the user's unsaved category.

        Both category controls and the key recorder must be available again.
        """
        window = self.reference_editor()
        window.sequence_input.setText("Some notes")
        window.shortcut_mode.setCurrentText("Key combination")
        self.assertEqual(window.category.currentText(), "Navigation")
        self.assertTrue(window.category.isEnabled())
        self.assertTrue(window.add_category_button.isEnabled())
        self.assertFalse(window.capture.isHidden())
        self.assertTrue(window.sequence_input.isHidden())

    def test_explicit_reference_empty(self):
        """Reject missing text even with a valid action and application.

        Leave the editor open for correction without storing a marker by itself.
        """
        window = self.reference_editor()
        for text in ("", "   "):
            window.sequence_input.setText(text)
            window.save()
            self.assertFalse(window.editor.isHidden())
            self.assertIn("reference", window.error.text().lower())
            self.assertEqual(self.vim_rows(), [])

    def test_vim_expression_is_one_keycap(self):
        """A normal Vim import should preview as Reference and stay visible.

        Inspect the actual table widget's labels to catch a regression where
        the text looks correct in storage but is drawn as seven separate keys.
        """
        row = next(preview([(1, "f{char}", "Jump to next occurrence", "Navigation")], "vim", [], []))
        self.assertEqual(row.category, "Reference")
        self.store.import_shortcuts([row.shortcut], "vim.md")
        window = self.show_window()
        window.toggle_group("vim")
        self.app.processEvents()
        item = window.rows[row.shortcut.id]
        self.assertEqual(item.text(3), "Reference")
        self.assertEqual(key_labels(window.table.itemWidget(item, 1).keys), ["f{char}"])
        self.assertTrue(window.table.itemWidget(item, 7).isEnabled())
        self.assertTrue(window.table.itemWidget(item, 8).isEnabled())

    def test_finder_matches_expression_category_and_action_in_scope(self):
        """Identical expressions in two apps must respect Finder's active app.

        Both action and literal searches should find the intact expression,
        and searching the category should also include unsupported imports.
        """
        for app in ("vim", "other"):
            rows = preview([(1, "f{char}", "Jump in " + app, "Navigation"),
                            (2, "Ctrl+Unknown", "Special command", "Other")], app, [], [])
            self.store.import_shortcuts([row.shortcut for row in rows], "commands.md")
        window = self.show_window()
        window.toggle_finder(Foreground("vim.exe", 12345), None)
        finder = window.finder
        for query in ("jump in vim", "f{char}", "REFERENCE"):
            finder.search.setText(query)
            self.app.processEvents()
            self.assertEqual(len(finder.matches), 2 if query == "REFERENCE" else 1)
            item = finder.matches[0]
            self.assertEqual(item.text(0), "Jump in vim · Reference")
            self.assertEqual(item.text(1), "f{char}")
            self.assertTrue(item.data(1, Qt.UserRole))
        window.table_search.setText("f{char}")
        window.filter_table()
        expression, unsupported = self.vim_rows()
        self.assertFalse(window.rows[expression.id].isHidden())
        self.assertTrue(window.rows[unsupported.id].isHidden())

    def test_existing_sequences_and_improper_imports_migrate_once(self):
        """Simulate a pre-upgrade database, bypassing the new save defaults.

        Opening twice must keep identities, descriptions, statistics and undo
        membership intact, without making duplicate copies of either format.
        """
        with self.store.db as db:
            db.execute("ALTER TABLE shortcuts DROP COLUMN sequence_override")
            batch = db.execute("INSERT INTO imports(app_id,filename,new_categories) VALUES('vim','vim.md','[]')").lastrowid
            for sid, marker, text, category in (("one", -1, "t{char}", "Navigation"),
                                                ("two", -3, "Ctrl+?", "Improper format")):
                db.execute("""INSERT INTO shortcuts(id,app_id,keys,action,category,muted,enabled,uses,priority,favorite)
                              VALUES(?, 'vim', ?, ?, ?, ?, ?, 9, 8, 1)""",
                           (sid, json.dumps([marker, *map(ord, text)]), "Action " + sid,
                            category, marker == -3, marker == -1))
                db.execute("INSERT INTO imported_rows VALUES(?,?)", (sid, batch))
        for _ in range(2):
            self.reopen()
            rows = self.vim_rows()
            self.assertEqual([s.id for s in rows], ["one", "two"])
            self.assertEqual(self.store.imported_ids(batch), {"one", "two"})
            self.assertEqual([key_labels(s.display_keys) for s in rows], [["t{char}"], ["Ctrl+?"]])
            for s in rows:
                self.assertEqual((s.category, s.action, s.uses, s.priority, s.favorite),
                                 ("Reference", "Action " + s.id, 9, 8, True))
                self.assertTrue(s.reference_only)
                self.assertFalse(s.enabled)
        self.assertEqual(self.store.undo_import(batch), 2)

    def test_three_characters_remain_practice_keys(self):
        """Exactly three typed characters remain case-sensitive and testable.

        The internal sequence marker must never count towards the threshold.
        Backspacing across the boundary must unlock the editor category again.
        """
        window = self.show_window()
        window.add_shortcut()
        window.app_combo.setCurrentIndex(window.app_combo.findData("vim"))
        window.shortcut_mode.setCurrentIndex(1)
        window.category.setCurrentText("Navigation")
        window.sequence_input.setText("gUwa")
        window.sequence_input.setText("gUw")
        self.assertTrue(window.sequence_override.isHidden())
        self.assertEqual(window.category.currentText(), "Navigation")
        window.action.setText("Uppercase word")
        window.save()
        saved, = self.vim_rows()
        self.assertEqual(key_labels(saved.display_keys), ["g", "U", "w"])
        self.assertEqual(window.training_candidates("vim"), [saved])

    def test_four_characters_default_to_reference_with_persistent_override(self):
        """Four literal characters default to Reference even without braces.

        A user can opt into practice, restart, disable and re-enable practice,
        and remove the override again without creating an additional row.
        """
        window = self.show_window()
        window.add_shortcut()
        window.app_combo.setCurrentIndex(window.app_combo.findData("vim"))
        window.shortcut_mode.setCurrentIndex(1)
        window.sequence_input.setText("abcd")
        self.assertFalse(window.sequence_override.isHidden())
        self.assertFalse(window.sequence_override.isChecked())
        self.assertEqual(window.category.currentText(), "Reference")
        self.assertFalse(window.category.isEnabled())
        window.action.setText("Literal command")
        window.save()
        saved, = self.vim_rows()
        self.assertEqual(key_labels(saved.display_keys), ["abcd"])
        window.open_editor(saved.id)
        window.sequence_override.click()
        self.assertTrue(window.category.isEnabled())
        window.category.setCurrentText("Commands")
        window.save()
        self.assertEqual([s.id for s in window.training_candidates("vim")], [saved.id])
        window.update_enabled({saved.id}, False)
        self.reopen()
        restored, = self.vim_rows()
        self.assertFalse(restored.enabled)
        self.assertEqual(restored.category, "Commands")
        self.assertEqual(key_labels(restored.display_keys), list("abcd"))
        window = self.show_window()
        window.update_enabled({saved.id}, True)
        self.assertEqual(len(window.training_candidates("vim")), 1)
        window.open_editor(saved.id)
        self.assertTrue(window.sequence_override.isChecked())
        window.sequence_override.click()
        window.save()
        reverted, = self.vim_rows()
        self.assertTrue(reverted.reference_only)
        self.assertFalse(reverted.enabled)

    def test_named_keys_do_not_count_as_sequences(self):
        """Long names and aliases resolve to a single physical key first.

        Their printed length should never prevent practice or change category.
        """
        for name, vk in (("Enter", 13), ("Backspace", 8), ("Escape", 27)):
            with self.subTest(name=name):
                row = next(preview([(1, name, "Use " + name, "Edit")], "vim", [], []))
                self.assertEqual(row.shortcut.keys, (vk,))
                self.assertEqual(row.category, "Edit")
                self.assertTrue(Trainer.practice_candidate(row.shortcut))

    def test_four_key_chord_is_still_a_combination(self):
        """A chord can exceed the threshold in key count and printed length.

        It must retain each separate modifier and the original training category.
        """
        row = next(preview([(1, "Ctrl+Shift+Alt+S", "Save all", "File")], "vim", [], []))
        self.store.import_shortcuts([row.shortcut], "file.md")
        self.reopen()
        saved, = self.vim_rows()
        # The renderer uses its normal Ctrl / Alt / Shift ordering for chords.
        self.assertEqual(key_labels(saved.display_keys), ["Ctrl", "Alt", "Shift", "S"])
        self.assertEqual(saved.category, "File")
        self.assertTrue(Trainer.practice_candidate(saved))

    def test_bulk_enable_and_stale_flags_cannot_start_practice(self):
        """Mixed selections may enable ordinary rows but must skip references.

        Exercise manual and automatic selection with deliberately stale enabled
        and favorite flags so protection does not rely on disabled widgets.
        """
        self.store.save_many([Shortcut("ref", "vim", (-1, *map(ord, "r{char}")), "Replace", favorite=True),
                              Shortcut("normal", "vim", (13,), "Enter", enabled=False)])
        window = self.show_window()
        window.toggle_group("vim")
        self.app.processEvents()
        item = window.rows["ref"]
        for column in (0, 5, 6):
            self.assertFalse(window.table.itemWidget(item, column).isEnabled())
        window.update_enabled({"ref", "normal"}, True)
        self.store.set_enabled({"ref"}, True)
        self.assertFalse(window.table.itemWidget(item, 0).findChild(QCheckBox).isChecked())
        reference, normal = self.vim_rows()
        self.assertFalse(reference.enabled)
        self.assertTrue(normal.enabled)
        stale = replace(reference, enabled=True, muted=False)
        window.shortcuts[window.shortcut_index["ref"]] = stale
        self.assertEqual(window.training_candidates("vim"), [normal])
        self.assertEqual(window.training_candidates("vim", favorites_only=True), [])
        window.observer.configure([stale], window.apps)
        self.assertFalse(window.observer.targets)
        trainer = Trainer(clock=lambda: 100, own_pid=99)
        foreground = Foreground("vim.exe", 12345)
        trainer.settings["chance"] = 1
        trainer.last_app = (foreground.executable, foreground.pid)
        trainer.stable_since = trainer.next_check = 0
        self.assertIsNone(trainer.tick(foreground, [stale], window.apps))
        trainer.next_check = 0
        self.assertEqual(trainer.tick(foreground, [normal], window.apps).shortcut, normal)
