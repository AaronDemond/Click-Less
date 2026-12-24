"""Application selection for a single Markdown backup."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QHeaderView, QLabel, QLineEdit,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)


class BackupDialog(QDialog):
    def __init__(self, parent, apps, counts, *, restoring=False):
        super().__init__(parent)
        self.setWindowTitle("Import backup" if restoring else "Export backup")
        self.resize(520, 500)
        layout = QVBoxLayout(self)
        heading = QLabel("Choose applications to restore" if restoring else "Choose applications to back up")
        heading.setObjectName("heading")
        layout.addWidget(heading)
        note = QLabel(
            "Restore shortcuts to their original applications. Existing keys and actions will be skipped."
            if restoring else
            "Save all shortcuts for the selected apps in one Markdown file. Includes reference entries, usage counts and application paths."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        search = QLineEdit()
        search.setPlaceholderText("Search applications…")
        search.setClearButtonEnabled(True)
        layout.addWidget(search)
        self.all_apps = QCheckBox("All applications")
        layout.addWidget(self.all_apps)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName("Applications to restore" if restoring else "Applications to back up")
        self.tree.setRootIsDecorated(False)
        self.tree.setHeaderLabels(["Application", "Shortcuts"])
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        layout.addWidget(self.tree, 1)
        self.items = {}
        self.counts = counts
        for app in apps:
            if counts.get(app.id):
                item = QTreeWidgetItem(self.tree, [app.name, f"{counts[app.id]:,}"])
                item.setSizeHint(0, QSize(1, 36))
                item.setToolTip(0, app.executable or app.name)
                item.setTextAlignment(1, Qt.AlignCenter)
                item.setCheckState(0, Qt.Checked)
                self.items[app.id] = item
        self.summary = QLabel()
        layout.addWidget(self.summary)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.confirm = buttons.addButton("Import" if restoring else "Export…", QDialogButtonBox.AcceptRole)
        self.confirm.setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        search.textChanged.connect(self.filter_apps)
        self.tree.itemChanged.connect(self.update_summary)
        self.all_apps.clicked.connect(self.select_all)
        self.update_summary()

    def filter_apps(self, text):
        for item in self.items.values():
            item.setHidden(text.casefold() not in item.text(0).casefold())

    def selected_ids(self):
        return [key for key, item in self.items.items() if item.checkState(0) == Qt.Checked]

    def select_all(self, checked):
        self.tree.blockSignals(True)
        for item in self.items.values():
            item.setCheckState(0, Qt.Checked if checked else Qt.Unchecked)
        self.tree.blockSignals(False)
        self.update_summary()

    def update_summary(self):
        selected = self.selected_ids()
        self.all_apps.setChecked(bool(selected) and len(selected) == len(self.items))
        total = sum(self.counts[key] for key in selected)
        self.summary.setText(f"Applications selected: {len(selected)} of {len(self.items)}   ·   Shortcuts: {total:,}")
        self.confirm.setEnabled(bool(selected))
