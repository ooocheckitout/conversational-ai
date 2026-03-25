from dataclasses import dataclass
from pathlib import Path


@dataclass
class Profile:
    email: str
    state_path: Path
    profile_url: str
    user_id: str
