import queue
import threading
from PySide6.QtCore import Signal, QObject
from playwright.sync_api import sync_playwright

from mvc.scenarios import BASE_URL, AUTH_DIR
from mvc.scenarios import (
    scenario_use_profile,
    scenario_login,
    scenario_fetch_dialogs,
    scenario_fetch_messages,
)

class PlaywrightWorker(QObject):
    """
    Background worker that executes all Playwright commands.
    Communicates strictly through Qt Signals to update the UI models.
    """
    logged_in = Signal()
    dialogs_ready = Signal(list)
    messages_ready = Signal(list)
    error = Signal(str)

    def __init__(self):
        super().__init__()
        self._q: queue.Queue[tuple] = queue.Queue()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def submit(self, task: str, **kwargs):
        self._q.put((task, kwargs))

    def _loop(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=False)
            page = None

            while True:
                task, kw = self._q.get()
                try:
                    if task == "use_profile":
                        email = kw["email"]
                        state_path = AUTH_DIR / f"{email}.json"
                        
                        if page is not None:
                            page.context.close()
                        
                        ctx = browser.new_context(
                            viewport={"width": 1280, "height": 900},
                            storage_state=str(state_path) if state_path.exists() else None,
                        )
                        page = ctx.new_page()
                        scenario_use_profile(page, browser, email)
                        self.logged_in.emit()

                    elif task == "login":
                        if page is not None:
                            page.context.close()
                        
                        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
                        page = ctx.new_page()
                        
                        scenario_login(page, kw["email"], kw["password"])
                        self.logged_in.emit()

                    elif task == "fetch_dialogs":
                        dialogs = scenario_fetch_dialogs(page)
                        self.dialogs_ready.emit(dialogs)

                    elif task == "fetch_messages":
                        messages = scenario_fetch_messages(page, kw["url"])
                        self.messages_ready.emit(messages)

                    elif task == "quit":
                        if browser:
                            browser.close()
                        return

                except Exception as exc:
                    self.error.emit(str(exc))