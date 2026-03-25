import pytest
from PySide6.QtCore import Qt

from mvc.views.login_view import LoginView


@pytest.fixture
def view(qtbot):
    widget = LoginView()
    qtbot.addWidget(widget)
    return widget


class TestLoginViewProfiles:
    def test_set_profiles_populates_list(self, view):
        view.set_profiles(["alice@example.com", "bob@example.com"])
        assert view.profile_list.count() == 2
        assert view.profile_list.item(0).text() == "alice@example.com"
        assert view.profile_list.item(1).text() == "bob@example.com"

    def test_set_profiles_clears_existing_entries(self, view):
        view.set_profiles(["old@example.com"])
        view.set_profiles(["new@example.com"])
        assert view.profile_list.count() == 1
        assert view.profile_list.item(0).text() == "new@example.com"

    def test_set_profiles_empty_list_clears_list(self, view):
        view.set_profiles(["alice@example.com"])
        view.set_profiles([])
        assert view.profile_list.count() == 0


class TestLoginViewStatus:
    def test_set_status_updates_label(self, view):
        view.set_status("Something went wrong.")
        assert view.status_label.text() == "Something went wrong."


class TestLoginViewControls:
    def test_set_controls_enabled_false_disables_all(self, view):
        view.set_controls_enabled(False)
        assert not view.profile_list.isEnabled()
        assert not view.login_btn.isEnabled()
        assert not view.email_input.isEnabled()
        assert not view.password_input.isEnabled()

    def test_set_controls_enabled_true_enables_all(self, view):
        view.set_controls_enabled(False)
        view.set_controls_enabled(True)
        assert view.profile_list.isEnabled()
        assert view.login_btn.isEnabled()
        assert view.email_input.isEnabled()
        assert view.password_input.isEnabled()


class TestLoginViewLoginButton:
    def test_login_with_empty_fields_shows_status(self, qtbot, view):
        with qtbot.assertNotEmitted(view.login_requested):
            qtbot.mouseClick(view.login_btn, Qt.MouseButton.LeftButton)
        assert view.status_label.text() == "Please enter email and password."

    def test_login_with_empty_password_shows_status(self, qtbot, view):
        view.email_input.setText("user@example.com")
        with qtbot.assertNotEmitted(view.login_requested):
            qtbot.mouseClick(view.login_btn, Qt.MouseButton.LeftButton)
        assert view.status_label.text() == "Please enter email and password."

    def test_login_with_empty_email_shows_status(self, qtbot, view):
        view.password_input.setText("secret")
        with qtbot.assertNotEmitted(view.login_requested):
            qtbot.mouseClick(view.login_btn, Qt.MouseButton.LeftButton)
        assert view.status_label.text() == "Please enter email and password."

    def test_login_emits_signal_with_credentials(self, qtbot, view):
        view.email_input.setText("user@example.com")
        view.password_input.setText("secret")
        with qtbot.waitSignal(view.login_requested) as blocker:
            qtbot.mouseClick(view.login_btn, Qt.MouseButton.LeftButton)
        assert blocker.args == ["user@example.com", "secret"]

    def test_login_trims_whitespace_from_inputs(self, qtbot, view):
        view.email_input.setText("  user@example.com  ")
        view.password_input.setText("  secret  ")
        with qtbot.waitSignal(view.login_requested) as blocker:
            qtbot.mouseClick(view.login_btn, Qt.MouseButton.LeftButton)
        assert blocker.args == ["user@example.com", "secret"]

    def test_login_disables_controls(self, qtbot, view):
        view.email_input.setText("user@example.com")
        view.password_input.setText("secret")
        qtbot.mouseClick(view.login_btn, Qt.MouseButton.LeftButton)
        assert not view.login_btn.isEnabled()
        assert not view.email_input.isEnabled()
        assert not view.password_input.isEnabled()

    def test_login_sets_status_to_logging_in(self, qtbot, view):
        view.email_input.setText("user@example.com")
        view.password_input.setText("secret")
        qtbot.mouseClick(view.login_btn, Qt.MouseButton.LeftButton)
        assert view.status_label.text() == "Logging in..."


class TestLoginViewProfileClick:
    def test_profile_click_emits_signal(self, qtbot, view):
        view.set_profiles(["alice@example.com"])
        with qtbot.waitSignal(view.profile_selected) as blocker:
            qtbot.mouseClick(
                view.profile_list.viewport(),
                Qt.MouseButton.LeftButton,
                pos=view.profile_list.visualItemRect(
                    view.profile_list.item(0)
                ).center(),
            )
        assert blocker.args == ["alice@example.com"]

    def test_profile_click_disables_controls(self, qtbot, view):
        view.set_profiles(["alice@example.com"])
        qtbot.mouseClick(
            view.profile_list.viewport(),
            Qt.MouseButton.LeftButton,
            pos=view.profile_list.visualItemRect(view.profile_list.item(0)).center(),
        )
        assert not view.profile_list.isEnabled()
        assert not view.login_btn.isEnabled()

    def test_profile_click_sets_status(self, qtbot, view):
        view.set_profiles(["alice@example.com"])
        qtbot.mouseClick(
            view.profile_list.viewport(),
            Qt.MouseButton.LeftButton,
            pos=view.profile_list.visualItemRect(view.profile_list.item(0)).center(),
        )
        assert (
            view.status_label.text()
            == "Checking saved session for alice@example.com..."
        )
