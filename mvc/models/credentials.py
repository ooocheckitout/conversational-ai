from dataclasses import dataclass


@dataclass
class Credentials:
    email: str
    password: str
    login_url: str
