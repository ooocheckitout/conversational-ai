from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget
from mvc.models.dialog import Dialog

class DialogsView(QWidget):
    dialog_selected = Signal(object) # Emit the selected Dialog object
    back_requested = Signal()
    refresh_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dialogs: list[Dialog] = []
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Dialogs"))
        self.dialog_list = QListWidget()
        self.dialog_list.itemDoubleClicked.connect(self._on_dialog_opened)
        layout.addWidget(self.dialog_list)

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh_requested.emit)
        layout.addWidget(self.refresh_btn)

        self.back_btn = QPushButton("Back to Login")
        self.back_btn.clicked.connect(self.back_requested.emit)
        layout.addWidget(self.back_btn)

    def set_dialogs(self, dialogs: list[Dialog]):
        self._dialogs = dialogs
        self.dialog_list.clear()
        for d in dialogs:
            prefix = "● " if d.unread else ""
            text = f"{prefix}{d.sender}  —  {d.date}\n{d.subject}"
            self.dialog_list.addItem(text)
    
    def set_controls_enabled(self, enabled: bool):
        self.dialog_list.setEnabled(enabled)
        self.refresh_btn.setEnabled(enabled)
        self.back_btn.setEnabled(enabled)

    def _on_dialog_opened(self, item: QListWidgetItem):
        row = self.dialog_list.row(item)
        if 0 <= row < len(self._dialogs):
            self.set_controls_enabled(False)
            self.dialog_selected.emit(self._dialogs[row])