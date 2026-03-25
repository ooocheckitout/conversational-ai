import sys

from PySide6.QtWidgets import QApplication

from mvc.controllers.main_controller import MainController
from mvc.run_dir import RunDir


if __name__ == "__main__":
    run_dir = RunDir()
    app = QApplication(sys.argv)
    window = MainController(run_dir=run_dir)
    window.show()
    sys.exit(app.exec())
