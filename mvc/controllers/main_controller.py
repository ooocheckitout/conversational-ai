import os
import logging
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QMainWindow, QStackedWidget

from mvc.scenarios import AUTH_DIR
from mvc.run_dir import RunDir
from mvc.models.dialog import Dialog
from mvc.models.message import Message
from mvc.views.login_view import LoginView
from mvc.views.dialogs_view import DialogsView
from mvc.views.messages_view import MessagesView
from mvc.controllers.worker import PlaywrightWorker

logger = logging.getLogger(__name__)


class MainController(QMainWindow):
    """
    Main Controller that orchestrates the pure Views and the Playwright Worker Model.
    """

    def __init__(self, run_dir: RunDir):
        super().__init__()
        self.setWindowTitle("Conversational AI (MVC)")
        self.setWindowFlags(
            self.windowFlags() & ~Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(400, 600)

        # Allow easily closing the window with the Escape key
        shortcut = QShortcut(QKeySequence("Esc"), self)
        shortcut.activated.connect(self.close)

        # Stacked Widget to hold our views
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        # Initialize Views
        self.login_view = LoginView()
        self.dialogs_view = DialogsView()
        self.messages_view = MessagesView()

        self.stack.addWidget(self.login_view)  # Index 0
        self.stack.addWidget(self.dialogs_view)  # Index 1
        self.stack.addWidget(self.messages_view)  # Index 2

        # Wire Up View Signals
        self.login_view.profile_selected.connect(self.handle_profile_selected)
        self.login_view.login_requested.connect(self.handle_login_requested)

        self.dialogs_view.dialog_selected.connect(self.handle_dialog_selected)
        self.dialogs_view.back_requested.connect(lambda: self.stack.setCurrentIndex(0))
        self.dialogs_view.refresh_requested.connect(self.handle_refresh_dialogs)

        self.messages_view.back_requested.connect(lambda: self.show_dialogs_view())

        # Initialize the state models and background worker
        self.worker = PlaywrightWorker(run_dir=run_dir)
        self.worker.logged_in.connect(self.on_logged_in)
        self.worker.dialogs_ready.connect(self.on_dialogs_ready)
        self.worker.messages_ready.connect(self.on_messages_ready)
        self.worker.error.connect(self.on_error)

        self.current_dialog = None

        # Auto-refresh dialogs every minute
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(60_000)
        self._refresh_timer.timeout.connect(self.handle_refresh_dialogs)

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
        self.dialogs_view.set_controls_enabled(False)
        self.worker.submit("fetch_dialogs")

    def handle_dialog_selected(self, dialog: Dialog):
        self.current_dialog = dialog
        self.worker.submit("fetch_messages", dialog=dialog)

    # --- Worker -> View Updates ---

    def on_logged_in(self):
        self.login_view.set_status("Fetching dialogs...")
        self.worker.submit("fetch_dialogs")

    def on_dialogs_ready(self, dialogs: list[Dialog]):
        self.login_view.set_status("")
        self.login_view.set_controls_enabled(True)
        self.dialogs_view.set_dialogs(dialogs)
        self.show_dialogs_view()
        if not self._refresh_timer.isActive():
            self._refresh_timer.start()
            logger.info("Dialog auto-refresh timer started.")

    def on_messages_ready(self, messages: list[Message]):
        self.dialogs_view.set_controls_enabled(True)
        self.messages_view.set_messages(self.current_dialog, messages)
        self.stack.setCurrentIndex(2)

    def on_error(self, msg: str):
        self.login_view.set_status(msg)
        self.login_view.set_controls_enabled(True)
        self.dialogs_view.set_controls_enabled(True)

    def show_dialogs_view(self):
        self.stack.setCurrentIndex(1)
        self.dialogs_view.set_controls_enabled(True)

    def closeEvent(self, event):
        self._refresh_timer.stop()
        self.worker.submit("quit")
        super().closeEvent(event)
