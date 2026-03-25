import logging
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
from PySide6.QtCore import QObject, Signal

from mvc.models.message import Message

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


class AiWorker(QObject):
    """
    Background worker that runs LangChain inference in a dedicated daemon thread.
    Communicates results back to the Qt main thread exclusively via signals.
    """

    suggestion_ready = Signal(str)
    error = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._q: queue.Queue[tuple] = queue.Queue()
        self._chain = self._build_chain()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def submit(self, task: str, **kwargs) -> None:
        logger.debug(f"AI task submitted: {task}")
        self._q.put((task, kwargs))

    # ------------------------------------------------------------------
    # Chain construction (called once at startup)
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

    # ------------------------------------------------------------------
    # Worker loop
    # ------------------------------------------------------------------

    def _loop(self) -> None:
        while True:
            task, kw = self._q.get()
            try:
                logger.info(f"Running AI task: {task}")
                if task == "suggest":
                    self._task_suggest(**kw)
                elif task == "quit":
                    return
            except Exception as exc:
                logger.exception(f"Error while running AI task {task}: {exc}")
                self.error.emit(str(exc))

    # ------------------------------------------------------------------
    # Tasks
    # ------------------------------------------------------------------

    def _task_suggest(self, messages: list[Message], my_user_id: str) -> None:
        history = self._build_history(messages, my_user_id)
        logger.info(
            f"Generating reply suggestion from {len(history)} history messages."
        )
        suggestion = self._chain.invoke({"history": history})
        logger.info("Reply suggestion ready.")
        self.suggestion_ready.emit(suggestion.strip())

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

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
            token_counter=len,  # count by message count, not tokens
            strategy="last",
            start_on="human",
            allow_partial=False,
        )
