import logging
import re
from pathlib import Path

from playwright.sync_api import Page
from mvc.models.credentials import Credentials
from mvc.models.dialog import Dialog
from mvc.models.message import Message
from mvc.models.profile import Profile
from mvc.run_dir import RunDir

logger = logging.getLogger(__name__)

AUTH_DIR = Path(".auth")
AUTH_DIR.mkdir(exist_ok=True)


class Scenarios:
    def __init__(self, run_dir: RunDir):
        self._run_dir = run_dir

    def login(self, page: Page, credentials: Credentials) -> Profile:
        logger.info(f"Logging in as {credentials.email}.")
        page.goto(credentials.login_url)
        page.wait_for_load_state("networkidle")

        page.locator(
            "div.wg-slider-main-wrap div.wg-tabs-header "
            "div.wg-tabs-header-item:nth-child(2)"
        ).click()

        page.locator("div.wg-login-form-wrap input[type=email]").fill(credentials.email)
        page.locator("div.wg-login-form-wrap input[type=password]").fill(
            credentials.password
        )

        with page.expect_navigation():
            page.locator("div.wg-login-form-wrap button[type=button]").click()

        state_path = AUTH_DIR / f"{credentials.email}.json"
        page.context.storage_state(path=str(state_path))
        self._run_dir.save_html(page.content(), "login.html")
        user_id = str(page.evaluate("() => GLOBAL_user_id"))
        logger.info(
            f"Login successful. Session saved to {state_path}. User ID: {user_id}."
        )
        return Profile(
            email=credentials.email,
            state_path=state_path,
            profile_url=page.url,
            user_id=user_id,
        )

    def fetch_dialogs(
        self, page: Page, profile: Profile, messages_url: str
    ) -> list[Dialog]:
        logger.info("Fetching dialogs page.")
        page.goto(messages_url)
        page.wait_for_load_state("networkidle")
        self._run_dir.save_html(page.content(), "dialogs.html")

        links = page.locator("#profile-all-messages a:has(div.message-container-link)")
        dialogs = []

        for i in range(links.count()):
            link = links.nth(i)
            href = link.get_attribute("href") or ""
            row = link.locator("div.message-container-link")

            contact_name = row.locator("div.name strong").inner_text().strip()
            id_text = row.locator("div.name em").inner_text().strip()
            contact_id = id_text.removeprefix("ID: ").strip()

            subject = (
                row.locator("div.subject").inner_text().replace("Subject:", "").strip()
            )
            date = row.locator("div.date").inner_text().strip()

            new_el = row.locator("div.new")
            unread = new_el.count() > 0 and new_el.inner_html().strip() != ""

            dialogs.append(
                Dialog(
                    url=href,
                    contact_name=contact_name,
                    contact_id=contact_id,
                    subject=subject,
                    date=date,
                    unread=unread,
                )
            )

        return dialogs

    def fetch_messages(self, page: Page, dialog: Dialog) -> list[Message]:
        logger.info(f"Fetching messages for dialog with {dialog.contact_name}.")
        page.goto(dialog.url)
        page.wait_for_load_state("networkidle")
        safe_sender = re.sub(r"[^\w\-]", "_", dialog.contact_name)
        self._run_dir.save_html(page.content(), f"messages_{safe_sender}.html")

        items = page.locator("div.profile-dialog-messages div.item")
        messages = []

        for i in range(items.count()):
            item = items.nth(i)
            who = item.locator("div.text a.name")
            sender = who.inner_text().strip() if who.count() else ""

            body_el = item.locator("div.message-text")
            body = body_el.inner_text().strip() if body_el.count() else ""

            date_el = item.locator("div.date")
            date = date_el.inner_text().strip() if date_el.count() else ""

            sender_id = item.get_attribute("data-user-id") or ""

            messages.append(
                Message(sender=sender, body=body, date=date, sender_id=sender_id)
            )

        logger.info(
            f"Fetched {len(messages)} messages for dialog with {dialog.contact_name}."
        )
        return messages

    def send_message(self, page: Page, dialog: Dialog, text: str) -> None:
        logger.info(f"Sending message to {dialog.contact_name}.")
        page.goto(dialog.url)
        page.wait_for_load_state("networkidle")
        page.locator("#profile-dialog-messages-textarea").fill(text)
        page.locator("#profile-dialog-messages-form > button").click()
        page.wait_for_load_state("networkidle")
        logger.info(f"Message sent to {dialog.contact_name}.")
