from dataclasses import dataclass
from typing import Optional, List


@dataclass
class Survey:
    id: int
    title: str
    description: Optional[str]
    is_active: bool
    created_at: str
    question_count: int = 0
    completion_message: Optional[str] = None


@dataclass
class Question:
    id: int
    survey_id: int
    text: str
    type: str
    order_num: int
    options: Optional[List[str]]
