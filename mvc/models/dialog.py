from dataclasses import dataclass

@dataclass
class Dialog:
    url: str
    contact_name: str
    contact_id: str
    subject: str
    date: str
    unread: bool
