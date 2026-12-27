"""Choose which bundled starter shortcut packs to import."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QLabel, QScrollArea, QVBoxLayout, QWidget,
)


class StarterImportDialog(QDialog):
    def __init__(self, parent, choices):
        super().__init__(parent)
        self.setObjectName("starterImportDialog")
        self.setWindowTitle("Import popular Windows application shortcuts")
        self.resize(460, 520)
        self.choices = list(choices)
        layout = QVBoxLayout(self)
        heading = QLabel("Choose applications")
        heading.setObjectName("heading")
        layout.addWidget(heading)
        note = QLabel("Select the applications whose shortcuts you want to import.")
        note.setWordWrap(True)
        layout.addWidget(note)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(4, 4, 4, 4)
        self.boxes = []
        for choice in self.choices:
            box = QCheckBox(choice["label"])
            box.setChecked(False)
            box.setAccessibleName(choice["label"])
            box.toggled.connect(self.update_confirm)
            panel_layout.addWidget(box)
            self.boxes.append(box)
        panel_layout.addStretch()
        scroll.setWidget(panel)
        layout.addWidget(scroll, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.confirm = buttons.addButton("Next", QDialogButtonBox.AcceptRole)
        self.confirm.setObjectName("primary")
        self.confirm.setEnabled(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_choices(self):
        return [choice for choice, box in zip(self.choices, self.boxes) if box.isChecked()]

    def update_confirm(self):
        self.confirm.setEnabled(bool(self.selected_choices()))
