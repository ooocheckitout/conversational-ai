import os
from typing import Generator

import pytest
from dotenv import load_dotenv
from playwright.sync_api import Page, sync_playwright

from mvc.models.credentials import Credentials
from mvc.models.dialog import Dialog
from mvc.models.profile import Profile
from mvc.run_dir import RunDir
from mvc.scenarios import Scenarios

load_dotenv()


@pytest.fixture(scope="session")
def credentials() -> Credentials:
    return Credentials(
        email=os.environ["VC_EMAIL"],
        password=os.environ["VC_PASSWORD"],
        login_url=os.environ["VC_LOGIN_URL"],
    )


@pytest.fixture(scope="session")
def profile(credentials: Credentials, tmp_path_factory) -> Profile:
    print(f"Running login for {credentials.email}...")
    run_dir = RunDir()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context()
        pg = ctx.new_page()
        profile = Scenarios(run_dir).login(pg, credentials)
        browser.close()
    print(f"Login succeeded. Auth state saved for {profile.email}.")
    return profile


@pytest.fixture(scope="session")
def authed_page(profile: Profile) -> Generator[Page, None, None]:
    print(f"Loading saved session for {profile.email}.")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(storage_state=str(profile.state_path))
        pg = ctx.new_page()
        yield pg
        browser.close()


@pytest.fixture
def page() -> Generator[Page, None, None]:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context()
        pg = ctx.new_page()
        yield pg
        browser.close()


@pytest.fixture
def dialog(authed_page: Page, profile: Profile) -> Dialog:
    run_dir = RunDir()
    dialogs = Scenarios(run_dir).fetch_dialogs(
        authed_page, profile, os.environ["VC_MESSAGES_URL"]
    )
    assert len(dialogs) > 0, "No dialogs available to use as a fixture."
    return dialogs[0]
