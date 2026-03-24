from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, 
    QPushButton, QVBoxLayout, QWidget
)

class LoginView(QWidget):
    login_requested = Signal(str, str) # email, password
    profile_selected = Signal(str)     # email

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # Profiles List
        layout.addWidget(QLabel("Saved Profiles"))
        self.profile_list = QListWidget()
        self.profile_list.itemClicked.connect(self._on_profile_clicked)
        layout.addWidget(self.profile_list)

        # Login Form
        layout.addWidget(QLabel("Log in (New Profile)"))
        form = QFormLayout()
        self.email_input = QLineEdit()
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Email:", self.email_input)
        form.addRow("Password:", self.password_input)
        layout.addLayout(form)

        self.login_btn = QPushButton("Log in")
        self.login_btn.clicked.connect(self._on_login_clicked)
        layout.addWidget(self.login_btn)

        self.status_label = QLabel()
        layout.addWidget(self.status_label)
        layout.addStretch()

    def set_profiles(self, profiles: list[str]):
        self.profile_list.clear()
        for email in profiles:
            self.profile_list.addItem(email)

    def set_status(self, text: str):
        self.status_label.setText(text)

    def set_controls_enabled(self, enabled: bool):
        self.profile_list.setEnabled(enabled)
        self.login_btn.setEnabled(enabled)
        self.email_input.setEnabled(enabled)
        self.password_input.setEnabled(enabled)

    def _on_profile_clicked(self, item: QListWidgetItem):
        email = item.text()
        self.set_status(f"Checking saved session for {email}...")
        self.set_controls_enabled(False)
        self.profile_selected.emit(email)

    def _on_login_clicked(self):
        email = self.email_input.text().strip()
        password = self.password_input.text().strip()
        if not email or not password:
            self.set_status("Please enter email and password.")
            return
        self.set_status("Logging in...")
        self.set_controls_enabled(False)
        self.login_requested.emit(email, password)