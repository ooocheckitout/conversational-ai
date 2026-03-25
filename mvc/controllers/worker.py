import logging
import os
import queue
import threading
from PySide6.QtCore import Signal, QObject
from playwright.sync_api import sync_playwright

from mvc.scenarios import AUTH_DIR, Scenarios
from mvc.run_dir import RunDir
from mvc.models.credentials import Credentials
from mvc.models.profile import Profile

logger = logging.getLogger(__name__)


class PlaywrightWorker(QObject):
    """
    Background worker that executes all Playwright commands.
    Communicates strictly through Qt Signals to update the UI models.
    """

    logged_in = Signal(Profile)
    dialogs_ready = Signal(list)
    messages_ready = Signal(list)
    message_sent = Signal()
    error = Signal(str)

    def __init__(self, run_dir: RunDir):
        super().__init__()
        self._run_dir = run_dir
        self._login_url = os.environ.get("VC_LOGIN_URL", "https://example.com/login")
        self._messages_url = os.environ.get(
            "VC_MESSAGES_URL", "https://example.com/messages"
        )
        self._q: queue.Queue[tuple] = queue.Queue()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._current_profile: Profile | None = None
        self._thread.start()

    def submit(self, task: str, **kwargs):
        logger.debug(f"Task submitted: {task}")
        self._q.put((task, kwargs))

    def _loop(self):
        with sync_playwright() as pw:
            self._browser = pw.chromium.launch(headless=False)
            self._page = None
            self._scenarios = Scenarios(self._run_dir)

            while True:
                task, kw = self._q.get()
                try:
                    logger.info(f"Running task: {task}")
                    if task == "use_profile":
                        self._task_use_profile(**kw)
                    elif task == "login":
                        self._task_login(**kw)
                    elif task == "fetch_dialogs":
                        self._task_fetch_dialogs()
                    elif task == "fetch_messages":
                        self._task_fetch_messages(**kw)
                    elif task == "send_message":
                        self._task_send_message(**kw)
                    elif task == "quit":
                        self._task_quit()
                        return
                except Exception as exc:
                    logger.exception(f"Error while running task {task}: {exc}")
                    self.error.emit(str(exc))

    def _new_page(self, **context_kwargs):
        if self._page is not None:
            self._page.context.close()
        ctx = self._browser.new_context(
            viewport={"width": 1280, "height": 900}, **context_kwargs
        )
        self._page = ctx.new_page()

    def _task_use_profile(self, email: str):
        state_path = AUTH_DIR / f"{email}.json"
        self._new_page(storage_state=str(state_path) if state_path.exists() else None)
        self._page.goto(self._login_url)
        self._page.wait_for_load_state("networkidle")
        if self._page.url == self._login_url:
            raise Exception("Saved session has expired or is invalid. Please log in.")
        user_id = str(self._page.evaluate("() => GLOBAL_user_id"))
        self._current_profile = Profile(
            email=email,
            state_path=state_path,
            profile_url=self._page.url,
            user_id=user_id,
        )
        logger.info(f"Session restored for {email}. User ID: {user_id}.")
        self.logged_in.emit(self._current_profile)

    def _task_login(self, email: str, password: str):
        self._new_page()
        credentials = Credentials(
            email=email,
            password=password,
            login_url=self._login_url,
        )
        self._current_profile = self._scenarios.login(self._page, credentials)
        logger.info(f"Logged in as {email}.")
        self.logged_in.emit(self._current_profile)

    def _task_fetch_dialogs(self):
        dialogs = self._scenarios.fetch_dialogs(
            self._page, self._current_profile, self._messages_url
        )
        logger.info(f"Fetched {len(dialogs)} dialogs.")
        self.dialogs_ready.emit(dialogs)

    def _task_fetch_messages(self, dialog):
        messages = self._scenarios.fetch_messages(self._page, dialog)
        logger.info(
            f"Fetched {len(messages)} messages for dialog with {dialog.sender}."
        )
        self.messages_ready.emit(messages)

    def _task_send_message(self, dialog, text: str):
        self._scenarios.send_message(self._page, dialog, text)
        messages = self._scenarios.fetch_messages(self._page, dialog)
        logger.info(f"Refreshed {len(messages)} messages after sending.")
        self.messages_ready.emit(messages)
        self.message_sent.emit()

    def _task_quit(self):
        logger.info("Shutting down the browser.")
        self._browser.close()
