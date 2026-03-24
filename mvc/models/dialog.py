from dataclasses import dataclass

@dataclass
class Dialog:
    url: str
    sender: str
    subject: str
    date: str
    unread: bool
