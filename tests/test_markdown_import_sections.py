"""Exercise the Markdown sections that supply rows to the import preview."""

import unittest

from clickless.markdown_import import read_rows, resolve_destination
from clickless.storage import Application


TABLE = """| shortcut | action | category |
| --- | --- | --- |
| Ctrl+C | Copy | Editing |"""


class MarkdownImportSectionTests(unittest.TestCase):
    def test_lowercase_headers_under_chatgpt(self):
        """The minimal H1 example supplies one complete row and names a new app."""
        rows = list(read_rows(f"# ChatGPT\n\n{TABLE}"))
        self.assertEqual(rows, [(5, "Ctrl+C", "Copy", "Editing", "ChatGPT")])
        self.assertEqual(resolve_destination(rows[0][4], []).name, "ChatGPT")

    def test_multiple_rows_keep_source_lines(self):
        """Preview line numbers count the heading and blank line, even with Windows newlines."""
        source = f"# Editor\n\n{TABLE}\n| Ctrl+V | Paste | Editing |"
        self.assertEqual(list(read_rows(source.replace("\n", "\r\n"))), [
            (5, "Ctrl+C", "Copy", "Editing", "Editor"),
            (6, "Ctrl+V", "Paste", "Editing", "Editor"),
        ])

    def test_prose_around_two_apps(self):
        """Prose touching the last row must not become a padded row or hide the next app."""
        source = f"Intro\n# First\n\n{TABLE}\nSome notes\n# Second\n\n{TABLE}\nEnd notes"
        rows = list(read_rows(source))
        self.assertEqual([resolve_destination(row[4], []).name for row in rows],
                         ["First", "Second"])

    def test_repeated_app_sections(self):
        """A second H1 for the same app contributes its own shortcuts in file order."""
        second = TABLE.replace("Ctrl+C | Copy", "Ctrl+X | Cut")
        rows = read_rows(f"# Editor\n\n{TABLE}\n\n# Editor\n\n{second}")
        self.assertEqual([(row[1], row[4]) for row in rows],
                         [("Ctrl+C", "Editor"), ("Ctrl+X", "Editor")])

    def test_existing_app_matches_case_insensitively(self):
        """A differently capitalized heading must reuse the existing catalog identity."""
        existing = Application("catalog-id", "ChatGPT")
        row, = read_rows(f"# chatgpt\n\n{TABLE}")
        self.assertIs(resolve_destination(row[4], [existing]), existing)

    def test_reordered_mixed_case_headers(self):
        """Map each value by column name so the preview still gets canonical field order."""
        source = "# Editor\n\nCategory | SHORTCUT | aCtion\n---|---|---\nEditing | Ctrl+C | Copy"
        self.assertEqual(list(read_rows(source)), [(5, "Ctrl+C", "Copy", "Editing", "Editor")])

    def test_deeper_headings_are_ignored(self):
        """The former H2 syntax and all deeper sections must produce no import candidates."""
        for level in range(2, 7):
            with self.subTest(level=level):
                self.assertEqual(list(read_rows(f"{'#' * level} Editor\n\n{TABLE}")), [])

    def test_unheaded_tables_are_skipped(self):
        """A bare table neither defaults to System Wide nor inherits a previous table's app."""
        source = f"{TABLE}\n\n# Editor\n\n{TABLE}\n\n{TABLE}"
        self.assertEqual(list(read_rows(source)), [(9, "Ctrl+C", "Copy", "Editing", "Editor")])

    def test_empty_heading_has_no_destination(self):
        """An H1 marker containing only whitespace cannot supply an application name."""
        self.assertEqual(list(read_rows(f"#   \n\n{TABLE}")), [])

    def test_missing_blank_line(self):
        """A table touching the heading is valid Markdown but lacks the import separator."""
        self.assertEqual(list(read_rows(f"# Editor\n{TABLE}")), [])

    def test_two_blank_lines(self):
        """An extra blank line breaks the association even if no other block intervenes."""
        self.assertEqual(list(read_rows(f"# Editor\n\n\n{TABLE}")), [])

    def test_nonblank_separator(self):
        """Check the actual separator because invisible comments can occupy one source line."""
        for separator in ("Notes", "<!-- comment -->", "---"):
            with self.subTest(separator=separator):
                self.assertEqual(list(read_rows(f"# Editor\n{separator}\n{TABLE}")), [])

    def test_invalid_column_names(self):
        """A missing, repeated, or misspelled header prevents the entire table from binding."""
        for names in ("shortcut|action", "shortcut|action|action", "shortcut|action|categories"):
            with self.subTest(names=names):
                width = len(names.split("|"))
                divider = "|".join(["---"] * width)
                data = "|".join(["Ctrl+C", "Copy", "Editing"][:width])
                self.assertEqual(list(read_rows(f"# Editor\n\n{names}\n{divider}\n{data}")), [])

    def test_extra_column(self):
        """Reject a fourth column even when all three required names are present."""
        source = "# Editor\n\nshortcut|action|category|notes\n---|---|---|---\nCtrl+C|Copy|Editing|Text"
        self.assertEqual(list(read_rows(source)), [])

    def test_recover_after_fenced_example_and_bad_section(self):
        """Code samples and malformed sections must not consume a later valid heading."""
        source = (f"~~~markdown\n# Example\n\n{TABLE}\n~~~\n\n"
                  f"# Invalid\n\n{TABLE.replace('action', 'notes')}\n\n"
                  f"# Real\n\n{TABLE}")
        self.assertEqual([row[1:] for row in read_rows(source)],
                         [("Ctrl+C", "Copy", "Editing", "Real")])
