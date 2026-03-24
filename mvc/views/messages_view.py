from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget
from mvc.models.dialog import Dialog
from mvc.models.message import Message

class MessagesView(QWidget):
    back_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        self.header_label = QLabel("Messages")
        layout.addWidget(self.header_label)
        
        self.message_list = QListWidget()
        layout.addWidget(self.message_list)

        self.back_btn = QPushButton("Back to Dialogs")
        self.back_btn.clicked.connect(self.back_requested.emit)
        layout.addWidget(self.back_btn)

    def set_messages(self, dialog: Dialog, messages: list[Message]):
        self.header_label.setText(f"Messages — {dialog.sender}")
        self.message_list.clear()
        for m in messages:
            header = m.sender
            if m.date:
                header += f"  —  {m.date}"
            self.message_list.addItem(header)
            if m.body:
                self.message_list.addItem(f"  {m.body}")