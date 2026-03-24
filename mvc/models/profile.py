from dataclasses import dataclass
from typing import Optional

@dataclass
class Profile:
    email: str
    password: Optional[str] = None
    has_saved_session: bool = False
