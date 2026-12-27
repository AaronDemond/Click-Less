"""Choose whether to clear Times Used for every shortcut or selected applications."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QHeaderView, QLabel,
    QLineEdit, QRadioButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)


class UsageResetDialog(QDialog):
    def __init__(self, parent, apps, counts, uses):
        super().__init__(parent)
        self.setWindowTitle("Clear Times Used")
        self.resize(520, 520)
        layout = QVBoxLayout(self)
        heading = QLabel("Clear Times Used")
        heading.setObjectName("heading")
        layout.addWidget(heading)
        note = QLabel(
            "Catalog Times Used counts go to 0. Daily graph history stays, and a reset marker is added for each shortcut that had a count."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.scope = QButtonGroup(self)
        self.all_shortcuts = QRadioButton("All shortcuts")
        self.choose_apps = QRadioButton("Choose applications")
        self.all_shortcuts.setChecked(True)
        self.scope.addButton(self.all_shortcuts)
        self.scope.addButton(self.choose_apps)
        layout.addWidget(self.all_shortcuts)
        layout.addWidget(self.choose_apps)
        search = QLineEdit()
        search.setPlaceholderText("Search applications…")
        search.setClearButtonEnabled(True)
        layout.addWidget(search)
        self.all_apps = QCheckBox("All applications")
        layout.addWidget(self.all_apps)
        self.tree = QTreeWidget()
        self.tree.setAccessibleName("Applications to clear")
        self.tree.setRootIsDecorated(False)
        self.tree.setHeaderLabels(["Application", "Shortcuts", "Times Used"])
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        layout.addWidget(self.tree, 1)
        self.items = {}
        self.counts = counts
        self.uses = uses
        for app in apps:
            if counts.get(app.id):
                item = QTreeWidgetItem(
                    self.tree,
                    [app.name, f"{counts[app.id]:,}", f"{uses.get(app.id, 0):,}"],
                )
                item.setSizeHint(0, QSize(1, 36))
                item.setToolTip(0, app.executable or app.name)
                item.setTextAlignment(1, Qt.AlignCenter)
                item.setTextAlignment(2, Qt.AlignCenter)
                item.setCheckState(0, Qt.Checked)
                self.items[app.id] = item
        self.summary = QLabel()
        layout.addWidget(self.summary)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.confirm = buttons.addButton("Clear…", QDialogButtonBox.AcceptRole)
        self.confirm.setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        search.textChanged.connect(self.filter_apps)
        self.tree.itemChanged.connect(self.update_summary)
        self.all_apps.clicked.connect(self.select_all)
        self.all_shortcuts.toggled.connect(self.update_scope)
        self.choose_apps.toggled.connect(self.update_scope)
        self.update_scope()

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

    def update_scope(self):
        choosing = self.choose_apps.isChecked()
        self.all_apps.setEnabled(choosing)
        self.tree.setEnabled(choosing)
        self.update_summary()

    def update_summary(self):
        if self.all_shortcuts.isChecked():
            total = sum(self.counts.values())
            used = sum(self.uses.values())
            self.summary.setText(f"All shortcuts   ·   Shortcuts: {total:,}   ·   Times Used: {used:,}")
            self.confirm.setEnabled(True)
            return
        selected = self.selected_ids()
        self.all_apps.setChecked(bool(selected) and len(selected) == len(self.items))
        total = sum(self.counts[key] for key in selected)
        used = sum(self.uses.get(key, 0) for key in selected)
        self.summary.setText(
            f"Applications selected: {len(selected)} of {len(self.items)}   ·   Shortcuts: {total:,}   ·   Times Used: {used:,}"
        )
        self.confirm.setEnabled(bool(selected))
