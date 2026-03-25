import os

import pytest
from pytest_mock import MockerFixture
from playwright.sync_api import Page
from mvc.run_dir import RunDir
from mvc.scenarios import Scenarios
from mvc.models.dialog import Dialog
from mvc.models.profile import Profile


@pytest.fixture
def scenarios(mocker: MockerFixture) -> Scenarios:
    return Scenarios(mocker.MagicMock(spec=RunDir))


class TestScenarios:
    def test_scenario_login(self, profile: Profile):
        profile_url = os.environ["VC_PROFILE_URL"]
        assert profile.profile_url == profile_url, (
            f"Login failed — expected {profile_url} but got {profile.profile_url}."
        )
        print(f"Login succeeded. Profile URL: {profile.profile_url}.")
        print(f"Auth state saved for {profile.email}.")

    def test_scenario_fetch_dialogs(
        self, scenarios: Scenarios, authed_page: Page, profile: Profile
    ):
        print("Fetching dialogs...")
        dialogs = scenarios.fetch_dialogs(
            authed_page, profile, os.environ["VC_MESSAGES_URL"]
        )

        print(f"Found {len(dialogs)} dialog(s).")
        for d in dialogs:
            print(
                f"  {'unread — ' if d.unread else ''}From: {d.contact_name} — {d.subject} ({d.date})"
            )

        assert len(dialogs) > 0, (
            "No dialogs returned — the page structure may have changed."
        )

    def test_scenario_fetch_messages(
        self, scenarios: Scenarios, authed_page: Page, dialog: Dialog
    ):
        print(f"Fetching messages from dialog with {dialog.contact_name}...")
        messages = scenarios.fetch_messages(authed_page, dialog)

        print(f"Found {len(messages)} message(s).")
        for m in messages:
            print(f"  [{m.sender_id}] {m.sender} ({m.date}): {m.body[:80]}")

        assert len(messages) > 0, (
            "No messages returned — the page structure may have changed."
        )
