from dataclasses import dataclass


@dataclass
class Message:
    sender: str
    body: str
    date: str
    sender_id: str
