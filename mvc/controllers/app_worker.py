import logging
import os
import queue
import threading
from pathlib import Path
from typing import Any

from langchain.chat_models import init_chat_model
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import HumanMessage, AIMessage, trim_messages
from langchain_core.outputs import LLMResult
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from PySide6.QtCore import Signal, QObject
from playwright.sync_api import sync_playwright

from mvc.scenarios import AUTH_DIR, Scenarios
from mvc.run_dir import RunDir
from mvc.models.credentials import Credentials
from mvc.models.message import Message
from mvc.models.profile import Profile

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT_PATH = Path("prompts/system.md")
_MAX_HISTORY_MESSAGES = 20


class _LoggingCallbackHandler(BaseCallbackHandler):
    """Routes every LangChain lifecycle event to the module logger."""

    def on_llm_start(self, serialized: dict, prompts: list[str], **kwargs: Any) -> None:
        model = serialized.get("name") or serialized.get("id", ["unknown"])[-1]
        logger.info(
            f"Language model started. Model: {model}. Sending {len(prompts)} prompt(s)."
        )

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        total_tokens = getattr(response, "llm_output", {}) or {}
        usage = (
            total_tokens.get("token_usage") or total_tokens.get("usage_metadata")
        ) or {}
        if usage:
            logger.info(
                f"Language model finished. "
                f"Input tokens: {usage.get('input_tokens') or usage.get('prompt_tokens', '?')}, "
                f"output tokens: {usage.get('output_tokens') or usage.get('completion_tokens', '?')}."
            )
        else:
            logger.info("Language model finished.")

    def on_llm_error(self, error: BaseException, **kwargs: Any) -> None:
        logger.error(f"Language model raised an error: {error}")

    def on_chain_start(self, serialized: dict, inputs: dict, **kwargs: Any) -> None:
        chain = serialized.get("name") or serialized.get("id", ["unknown"])[-1]
        logger.debug(f"Chain started: {chain}.")

    def on_chain_end(self, outputs: dict, **kwargs: Any) -> None:
        logger.debug("Chain finished.")

    def on_chain_error(self, error: BaseException, **kwargs: Any) -> None:
        logger.error(f"Chain raised an error: {error}")

    def on_retry(self, retry_state: Any, **kwargs: Any) -> None:
        logger.warning(
            f"Model call failed, retrying with fallback. Reason: {retry_state}"
        )


class AppWorker(QObject):
    """
    Single background worker that owns both browser automation (Playwright)
    and AI inference (LangChain). All tasks run sequentially in one thread,
    which is safe because both the browser page and the chain are thread-private.
    """

    logged_in = Signal(Profile)
    dialogs_ready = Signal(list)
    messages_ready = Signal(object, list)
    agent_cycle_done = Signal(int)
    suggestion_ready = Signal(str)
    error = Signal(str)

    def __init__(self, run_dir: RunDir) -> None:
        super().__init__()
        self._run_dir = run_dir
        self._login_url = os.environ.get("VC_LOGIN_URL", "https://example.com/login")
        self._messages_url = os.environ.get(
            "VC_MESSAGES_URL", "https://example.com/messages"
        )
        self._q: queue.Queue[tuple] = queue.Queue()
        self._chain = self._build_chain()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._current_profile: Profile | None = None
        self._thread.start()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def submit(self, task: str, **kwargs) -> None:
        logger.debug(f"Task submitted: {task}")
        self._q.put((task, kwargs))

    # ------------------------------------------------------------------
    # Worker loop
    # ------------------------------------------------------------------

    def _loop(self) -> None:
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
                    elif task == "agent_cycle":
                        self._task_agent_cycle()
                    elif task == "quit":
                        self._task_quit()
                        return
                except Exception as exc:
                    logger.exception(f"Error while running task {task}: {exc}")
                    self.error.emit(str(exc))

    # ------------------------------------------------------------------
    # Session tasks
    # ------------------------------------------------------------------

    def _new_page(self, **context_kwargs) -> None:
        if self._page is not None:
            self._page.context.close()
        ctx = self._browser.new_context(
            viewport={"width": 1280, "height": 900}, **context_kwargs
        )
        self._page = ctx.new_page()

    def _task_use_profile(self, email: str) -> None:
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

    def _task_login(self, email: str, password: str) -> None:
        self._new_page()
        credentials = Credentials(
            email=email,
            password=password,
            login_url=self._login_url,
        )
        self._current_profile = self._scenarios.login(self._page, credentials)
        logger.info(f"Logged in as {email}.")
        self.logged_in.emit(self._current_profile)

    def _task_quit(self) -> None:
        logger.info("Shutting down the browser.")
        self._browser.close()

    # ------------------------------------------------------------------
    # Conversation tasks
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # AI tasks
    # ------------------------------------------------------------------

    def _task_agent_cycle(self) -> None:
        dialogs = self._scenarios.fetch_dialogs(
            self._page, self._current_profile, self._messages_url
        )
        logger.info(f"Agent cycle started. Checking {len(dialogs)} dialog(s).")
        self.dialogs_ready.emit(dialogs)
        replied = 0
        for dialog in dialogs:
            messages = self._scenarios.fetch_messages(self._page, dialog)
            self.messages_ready.emit(dialog, messages)
            if not messages:
                logger.info(
                    f"No messages in dialog with {dialog.contact_name}, skipping."
                )
                continue
            if messages[-1].sender_id == self._current_profile.user_id:
                logger.info(
                    f"Last message in dialog with {dialog.contact_name} is mine, skipping."
                )
                continue
            reply = self._generate_reply(messages, self._current_profile.user_id)
            self._scenarios.send_message(self._page, dialog, reply)
            messages = self._scenarios.fetch_messages(self._page, dialog)
            self.messages_ready.emit(dialog, messages)
            replied += 1
        logger.info(f"Agent cycle complete. Replied to {replied} dialog(s).")
        self._page.goto(self._messages_url)
        self.agent_cycle_done.emit(replied)

    # ------------------------------------------------------------------
    # Shared AI helper
    # ------------------------------------------------------------------

    def _generate_reply(self, messages: list[Message], my_user_id: str) -> str:
        history = self._build_history(messages, my_user_id)
        logger.info(f"Generating reply from {len(history)} history messages.")
        reply = self._chain.invoke({"history": history})
        logger.info("Reply ready.")
        return reply.strip()

    # ------------------------------------------------------------------
    # Chain construction
    # ------------------------------------------------------------------

    def _build_chain(self):
        system_prompt = _SYSTEM_PROMPT_PATH.read_text(encoding="utf-8").strip()
        logger.info(f"System prompt loaded from {_SYSTEM_PROMPT_PATH}.")

        primary = init_chat_model(
            "google_genai:gemini-2.0-flash-preview-image-generation",
            callbacks=[_LoggingCallbackHandler()],
        )
        fallback = init_chat_model(
            "google_genai:gemini-2.5-flash",
            callbacks=[_LoggingCallbackHandler()],
        )
        llm = primary.with_fallbacks([fallback])

        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", system_prompt),
                MessagesPlaceholder("history"),
                (
                    "human",
                    "Based on the conversation above, suggest my next reply. Reply with only the message text.",
                ),
            ]
        )

        return prompt | llm | StrOutputParser()

    @staticmethod
    def _build_history(messages: list[Message], my_user_id: str) -> list:
        raw = []
        for m in messages:
            if m.sender_id == my_user_id:
                raw.append(AIMessage(content=m.body or ""))
            else:
                raw.append(HumanMessage(content=m.body or ""))

        return trim_messages(
            raw,
            max_tokens=_MAX_HISTORY_MESSAGES,
            token_counter=len,
            strategy="last",
            start_on="human",
            allow_partial=False,
        )
