import os
import logging
from PySide6.QtCore import Qt, QObject, Signal
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QMainWindow,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from mvc.scenarios import AUTH_DIR
from mvc.run_dir import RunDir
from mvc.models.dialog import Dialog
from mvc.models.message import Message
from mvc.models.profile import Profile
from mvc.views.login_view import LoginView
from mvc.views.conversation_view import ConversationView
from mvc.controllers.worker import PlaywrightWorker
from mvc.controllers.ai_worker import AiWorker

logger = logging.getLogger(__name__)


class _QtLogHandler(logging.Handler, QObject):
    """Thread-safe logging handler that forwards log records to the Qt main thread via a signal."""

    log_emitted = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        logging.Handler.__init__(self)
        QObject.__init__(self, parent)

    def emit(self, record: logging.LogRecord) -> None:
        self.log_emitted.emit(self.format(record))


class MainController(QMainWindow):
    """
    Main Controller that orchestrates the pure Views and the Playwright Worker Model.
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Conversational AI (MVC)")
        self.setWindowFlags(
            self.windowFlags() & ~Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(800, 600)

        # Allow easily closing the window with the Escape key
        shortcut = QShortcut(QKeySequence("Esc"), self)
        shortcut.activated.connect(self.close)

        # Stacked Widget to hold our views
        self.stack = QStackedWidget()

        # Log panel — always visible at the bottom regardless of the active view
        self._log_panel = QTextEdit()
        self._log_panel.setReadOnly(True)
        self._log_panel.setFixedHeight(130)
        self._log_panel.setFont(QFont("Consolas", 8))
        self._log_panel.setPlaceholderText("Application logs will appear here.")

        # Root layout: views on top, log panel pinned to the bottom
        root_widget = QWidget()
        root_layout = QVBoxLayout(root_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self.stack, stretch=1)
        root_layout.addWidget(self._log_panel, stretch=0)
        self.setCentralWidget(root_widget)

        # Install a Qt-aware log handler so log records reach the panel from any thread
        self._log_handler = _QtLogHandler(parent=self)
        self._log_handler.setFormatter(
            logging.Formatter(
                "%(asctime)s [%(levelname)s] %(name)s — %(message)s", datefmt="%H:%M:%S"
            )
        )
        self._log_handler.log_emitted.connect(self._append_log)
        logging.getLogger().addHandler(self._log_handler)

        # Create the run directory now so its log messages are captured by the panel
        run_dir = RunDir()

        # Initialize Views
        self.login_view = LoginView()
        self.conversation_view = ConversationView()

        self.stack.addWidget(self.login_view)  # Index 0
        self.stack.addWidget(self.conversation_view)  # Index 1

        # Wire Up View Signals
        self.login_view.profile_selected.connect(self.handle_profile_selected)
        self.login_view.login_requested.connect(self.handle_login_requested)

        self.conversation_view.dialog_selected.connect(self.handle_dialog_selected)
        self.conversation_view.back_requested.connect(
            lambda: self.stack.setCurrentIndex(0)
        )
        self.conversation_view.refresh_requested.connect(self.handle_refresh_dialogs)
        self.conversation_view.message_submitted.connect(self.handle_message_submitted)
        self.conversation_view.suggest_requested.connect(self.handle_suggest_requested)

        # Initialize the state models and background worker
        self.worker = PlaywrightWorker(run_dir=run_dir)
        self.worker.logged_in.connect(self.on_logged_in)
        self.worker.dialogs_ready.connect(self.on_dialogs_ready)
        self.worker.messages_ready.connect(self.on_messages_ready)
        self.worker.message_sent.connect(self.on_message_sent)
        self.worker.error.connect(self.on_error)

        # AI worker — runs independently of Playwright
        self.ai_worker = AiWorker(parent=self)
        self.ai_worker.suggestion_ready.connect(self.on_suggestion_ready)
        self.ai_worker.error.connect(self.on_error)

        self.current_dialog = None
        self._current_messages: list[Message] = []
        self._current_profile: Profile | None = None

        # Load initial data
        self.load_profiles()

    def load_profiles(self):
        profiles = []
        if AUTH_DIR.exists():
            for state_file in AUTH_DIR.glob("*.json"):
                profiles.append(state_file.stem)
        self.login_view.set_profiles(profiles)

        # Populate environment variables if they exist
        self.login_view.email_input.setText(os.environ.get("VC_EMAIL", ""))
        self.login_view.password_input.setText(os.environ.get("VC_PASSWORD", ""))

    # --- View -> Controller Actions ---

    def handle_profile_selected(self, email: str):
        self.worker.submit("use_profile", email=email)

    def handle_login_requested(self, email: str, password: str):
        self.worker.submit("login", email=email, password=password)

    def handle_refresh_dialogs(self):
        self.conversation_view.set_controls_enabled(False)
        self.worker.submit("fetch_dialogs")

    def handle_dialog_selected(self, dialog: Dialog):
        self.current_dialog = dialog
        self.worker.submit("fetch_messages", dialog=dialog)

    def handle_message_submitted(self, text: str):
        self.worker.submit("send_message", dialog=self.current_dialog, text=text)

    def handle_suggest_requested(self):
        assert self._current_profile is not None, "Suggest requested before login completed."
        self.ai_worker.submit(
            "suggest",
            messages=self._current_messages,
            my_user_id=self._current_profile.user_id,
        )

    # --- Worker -> View Updates ---

    def on_logged_in(self, profile: Profile):
        self._current_profile = profile
        self.login_view.set_status("Fetching dialogs...")
        self.worker.submit("fetch_dialogs")

    def on_dialogs_ready(self, dialogs: list[Dialog]):
        self.login_view.set_status("")
        self.login_view.set_controls_enabled(True)
        self.conversation_view.set_dialogs(dialogs)
        self.show_conversation_view()

    def on_messages_ready(self, messages: list[Message]):
        self._current_messages = messages
        self.conversation_view.set_messages(self.current_dialog, messages)
        self.conversation_view.set_controls_enabled(True)

    def on_message_sent(self):
        logger.info("Message sent successfully.")

    def on_suggestion_ready(self, text: str):
        self.conversation_view.set_compose_text(text)

    def on_error(self, msg: str):
        self.login_view.set_status(msg)
        self.login_view.set_controls_enabled(True)
        self.conversation_view.set_loading(False)
        self.conversation_view.set_controls_enabled(True)

    def show_conversation_view(self):
        self.stack.setCurrentIndex(1)
        self.conversation_view.set_controls_enabled(True)

    def _append_log(self, message: str) -> None:
        self._log_panel.append(message)
        # Keep the panel scrolled to the latest entry
        scrollbar = self._log_panel.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def closeEvent(self, event):
        logging.getLogger().removeHandler(self._log_handler)
        self.worker.submit("quit")
        super().closeEvent(event)
