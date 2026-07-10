from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class CBTState:
    stage: str = ""
    situation: str = ""
    automatic_thought: str = ""
    emotion: str = ""
    behavior: str = ""
    selected_skill: str = ""
    homework: str = ""
    risk_level: str = "low"

    def to_dict(self) -> dict:
        return asdict(self)
