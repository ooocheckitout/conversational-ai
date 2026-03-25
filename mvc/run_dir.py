import logging
import sys
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

_OUTPUTS_DIR = Path("outputs")


class RunDir:
    def __init__(self):
        self._path = _OUTPUTS_DIR / datetime.now().strftime("%Y%m%d_%H%M%S")
        self._path.mkdir(parents=True, exist_ok=True)
        self._setup_logging()
        logger.info(f"Run directory created at {self._path}.")

    def _setup_logging(self) -> None:
        log_file = self._path / "app.log"
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        console_handler = logging.StreamHandler(sys.stdout)

        root = logging.getLogger()
        root.setLevel(logging.DEBUG)
        root.addHandler(file_handler)
        root.addHandler(console_handler)

        logging.getLogger("playwright").setLevel(logging.WARNING)
        logger.info(f"Logging to {log_file}.")

    @property
    def path(self) -> Path:
        return self._path

    def save_html(self, content: str, filename: str) -> None:
        path = self._path / filename
        path.write_text(content, encoding="utf-8")
        logger.info(f"Saved page HTML to {path}.")
