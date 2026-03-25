from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt

from mvc.models.dialog import Dialog
from mvc.models.message import Message


class ConversationView(QWidget):
    dialog_selected = Signal(object)  # Dialog
    back_requested = Signal()
    refresh_requested = Signal()
    message_submitted = Signal(str)  # message text
    suggest_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._dialogs: list[Dialog] = []
        self._build_ui()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_toolbar())
        root.addWidget(self._build_splitter(), stretch=1)

    def _build_toolbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("toolbar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(6, 4, 6, 4)

        self.back_btn = QPushButton("← Back to Login")
        self.back_btn.clicked.connect(self.back_requested.emit)
        layout.addWidget(self.back_btn)

        layout.addStretch()

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.clicked.connect(self.refresh_requested.emit)
        layout.addWidget(self.refresh_btn)

        return bar

    def _build_splitter(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        splitter.addWidget(self._build_dialogs_panel())
        splitter.addWidget(self._build_messages_panel())

        # Dialogs column takes 35 %, messages column takes 65 %
        splitter.setSizes([140, 260])

        return splitter

    def _build_dialogs_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        layout.addWidget(QLabel("Dialogs"))

        self.dialog_list = QListWidget()
        self.dialog_list.itemClicked.connect(self._on_dialog_clicked)
        layout.addWidget(self.dialog_list, stretch=1)

        return panel

    def _build_messages_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        self.messages_header = QLabel("Select a dialog to view messages.")
        layout.addWidget(self.messages_header)

        # Scrollable area that holds the message cards
        self._scroll_area = QScrollArea()
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        self._messages_container = QWidget()
        self._messages_layout = QVBoxLayout(self._messages_container)
        self._messages_layout.setContentsMargins(0, 0, 0, 0)
        self._messages_layout.setSpacing(6)
        self._messages_layout.addStretch()

        self._scroll_area.setWidget(self._messages_container)
        layout.addWidget(self._scroll_area, stretch=1)

        layout.addWidget(self._build_compose_bar())

        return panel

    def _build_compose_bar(self) -> QWidget:
        bar = QWidget()
        row = QHBoxLayout(bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)

        self.compose_input = QTextEdit()
        self.compose_input.setObjectName("profile-dialog-messages-textarea")
        self.compose_input.setFixedHeight(60)
        self.compose_input.setPlaceholderText("Write a message…")
        self.compose_input.setEnabled(False)
        row.addWidget(self.compose_input, stretch=1)

        self.suggest_btn = QPushButton("Suggest ✦")
        self.suggest_btn.setObjectName("profile-dialog-messages-suggest")
        self.suggest_btn.setFixedHeight(60)
        self.suggest_btn.setEnabled(False)
        self.suggest_btn.clicked.connect(self._on_suggest_clicked)

        row.addWidget(self.suggest_btn)

        self.send_btn = QPushButton("Send")
        self.send_btn.setObjectName("profile-dialog-messages-send")
        self.send_btn.setFixedHeight(60)
        self.send_btn.setEnabled(False)
        self.send_btn.clicked.connect(self._on_send_clicked)
        row.addWidget(self.send_btn)

        return bar

    # ------------------------------------------------------------------
    # Public setters (called by the controller)
    # ------------------------------------------------------------------

    def set_dialogs(self, dialogs: list[Dialog]) -> None:
        self._dialogs = dialogs
        self.dialog_list.clear()
        for d in dialogs:
            prefix = "● " if d.unread else "  "
            self.dialog_list.addItem(f"{prefix}{d.sender}\n{d.subject}  —  {d.date}")

    def set_messages(self, dialog: Dialog, messages: list[Message]) -> None:
        self.messages_header.setText(f"Messages — {dialog.sender}")
        self._clear_messages()
        for m in messages:
            self._messages_layout.insertWidget(
                self._messages_layout.count() - 1,  # insert before the trailing stretch
                self._build_message_card(m),
            )
        # Scroll to top after loading
        self._scroll_area.verticalScrollBar().setValue(0)
        self.compose_input.setEnabled(True)
        self.send_btn.setEnabled(True)
        self.suggest_btn.setEnabled(True)

    def set_controls_enabled(self, enabled: bool) -> None:
        self.dialog_list.setEnabled(enabled)
        self.refresh_btn.setEnabled(enabled)
        self.back_btn.setEnabled(enabled)
        self.suggest_btn.setEnabled(
            enabled if self.compose_input.isEnabled() else False
        )

    def set_compose_text(self, text: str) -> None:
        self.compose_input.setPlainText(text)
        self.suggest_btn.setEnabled(True)

    def set_loading(self, loading: bool) -> None:
        """Show a temporary placeholder while messages are being fetched."""
        if loading:
            self._clear_messages()
            placeholder = QLabel("Loading messages…")
            placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._messages_layout.insertWidget(0, placeholder)
        else:
            self._clear_messages()

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _clear_messages(self) -> None:
        while self._messages_layout.count() > 1:  # keep the trailing stretch
            item = self._messages_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _build_message_card(self, message: Message) -> QWidget:
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(2)

        header_parts = [message.sender]
        if message.date:
            header_parts.append(message.date)
        header = QLabel("  —  ".join(header_parts))
        header.setStyleSheet("font-weight: bold;")
        layout.addWidget(header)

        if message.body:
            body = QLabel(message.body)
            body.setWordWrap(True)
            body.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            layout.addWidget(body)

        return card

    def _on_dialog_clicked(self, item: QListWidgetItem) -> None:
        row = self.dialog_list.row(item)
        if 0 <= row < len(self._dialogs):
            self.set_loading(True)
            self.set_controls_enabled(False)
            self.dialog_selected.emit(self._dialogs[row])

    def _on_send_clicked(self) -> None:
        text = self.compose_input.toPlainText().strip()
        if not text:
            return
        self.compose_input.clear()
        self.set_controls_enabled(False)
        self.message_submitted.emit(text)

    def _on_suggest_clicked(self) -> None:
        self.suggest_btn.setEnabled(False)
        self.suggest_requested.emit()
