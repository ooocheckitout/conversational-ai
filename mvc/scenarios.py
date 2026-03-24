from pathlib import Path
import os

from playwright.sync_api import Page
from mvc.models.dialog import Dialog
from mvc.models.message import Message

AUTH_DIR = Path(".auth")
AUTH_DIR.mkdir(exist_ok=True) 

BASE_URL = os.environ.get("VC_BASE_URL", "https://example.com/login")
MESSAGES_URL = os.environ.get("VC_MESSAGES_URL", "https://example.com/messages")

def scenario_use_profile(page: Page, browser, email: str) -> None:    
    # We update the context storage state in the caller, but here we navigate and check.
    page.goto(BASE_URL)
    page.wait_for_load_state("networkidle")
    
    if page.url == BASE_URL:
        raise Exception("Saved session has expired or is invalid. Please log in.")

def scenario_login(page: Page, email: str, password: str) -> str:
    page.goto(BASE_URL)
    page.wait_for_load_state("networkidle")
    
    page.locator(
        "div.wg-slider-main-wrap div.wg-tabs-header "
        "div.wg-tabs-header-item:nth-child(2)"
    ).click()
    
    page.locator("div.wg-login-form-wrap input[type=email]").fill(email)
    page.locator("div.wg-login-form-wrap input[type=password]").fill(password)
    
    page.locator("div.wg-login-form-wrap button[type=button]").click()
    page.wait_for_load_state("networkidle")
    
    state_path = AUTH_DIR / f"{email}.json"
    page.context.storage_state(path=str(state_path))
    return str(state_path)

def scenario_fetch_dialogs(page: Page) -> list[Dialog]:
    page.goto(MESSAGES_URL)
    page.wait_for_load_state("networkidle")
    
    links = page.locator("#profile-all-messages a:has(div.message-container-link)")
    dialogs = []
    
    for i in range(links.count()):
        link = links.nth(i)
        href = link.get_attribute("href") or ""
        row = link.locator("div.message-container-link")
        
        sender = row.locator("div.name strong").inner_text().strip()
        subject = row.locator("div.subject").inner_text().replace("Subject:", "").strip()
        date = row.locator("div.date").inner_text().strip()
        
        new_el = row.locator("div.new")
        unread = new_el.count() > 0 and new_el.inner_html().strip() != ""
        
        dialogs.append(Dialog(
            url=href, sender=sender, subject=subject, date=date, unread=unread
        ))
        
    return dialogs

def scenario_fetch_messages(page: Page, url: str) -> list[Message]:
    page.goto(url)
    page.wait_for_load_state("networkidle")
    
    items = page.locator("div.message-container div.message-item")
    messages = []
    
    for i in range(items.count()):
        item = items.nth(i)
        who = item.locator("div.name strong")
        sender = who.inner_text().strip() if who.count() else ""
        
        body_el = item.locator("div.text")
        body = body_el.inner_text().strip() if body_el.count() else ""
        
        date_el = item.locator("div.date")
        date = date_el.inner_text().strip() if date_el.count() else ""
        
        messages.append(Message(sender=sender, body=body, date=date))
        
    return messages