import sqlite3
import json
from typing import Optional, List, Dict, Any
from models import Survey, Question


class Database:
    def __init__(self, db_path: str = "surveys.db"):
        self.db_path = db_path
        self.init_db()

    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def init_db(self):
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS admins (
                    user_id INTEGER PRIMARY KEY
                );
                CREATE TABLE IF NOT EXISTS surveys (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT,
                    completion_message TEXT DEFAULT 'Спасибо! Ваши ответы сохранены.',
                    is_active INTEGER DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    survey_id INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    type TEXT NOT NULL CHECK(type IN ('text', 'choice', 'multiple')),
                    order_num INTEGER NOT NULL,
                    options TEXT,
                    FOREIGN KEY (survey_id) REFERENCES surveys(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS responses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    survey_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    completed_at TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS answers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    response_id INTEGER NOT NULL,
                    question_id INTEGER NOT NULL,
                    value TEXT NOT NULL,
                    FOREIGN KEY (response_id) REFERENCES responses(id) ON DELETE CASCADE,
                    FOREIGN KEY (question_id) REFERENCES questions(id) ON DELETE CASCADE
                );
            """)
            try:
                conn.execute("ALTER TABLE surveys ADD COLUMN completion_message TEXT DEFAULT 'Спасибо! Ваши ответы сохранены.'")
            except sqlite3.OperationalError:
                pass

    def is_admin(self, user_id: int) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM admins WHERE user_id = ?", (user_id,)
            ).fetchone()
            return row is not None

    def add_admin(self, user_id: int):
        with self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (user_id,))

    def get_admins(self) -> List[int]:
        with self._connect() as conn:
            rows = conn.execute("SELECT user_id FROM admins").fetchall()
            return [row["user_id"] for row in rows]

    def create_survey(self, title: str, description: str = "",
                      completion_message: str = "Спасибо! Ваши ответы сохранены.") -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO surveys (title, description, completion_message) VALUES (?, ?, ?)",
                (title, description, completion_message),
            )
            return cur.lastrowid

    def get_surveys(self, active_only: bool = False) -> List[Survey]:
        with self._connect() as conn:
            query = """
                SELECT s.*,
                       (SELECT COUNT(*) FROM questions q WHERE q.survey_id = s.id) as question_count
                FROM surveys s
            """
            params = []
            if active_only:
                query += " WHERE s.is_active = 1"
            query += " ORDER BY s.created_at DESC"
            rows = conn.execute(query, params).fetchall()
            return [
                    Survey(
                        id=row["id"],
                        title=row["title"],
                        description=row["description"],
                        is_active=bool(row["is_active"]),
                        created_at=row["created_at"],
                        question_count=row["question_count"],
                        completion_message=row["completion_message"],
                    )
                    for row in rows
                ]

    def get_survey(self, survey_id: int) -> Optional[Survey]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT s.*,
                       (SELECT COUNT(*) FROM questions q WHERE q.survey_id = s.id) as question_count
                FROM surveys s WHERE s.id = ?
                """,
                (survey_id,),
            ).fetchone()
            if row:
                return Survey(
                    id=row["id"],
                    title=row["title"],
                    description=row["description"],
                    is_active=bool(row["is_active"]),
                    created_at=row["created_at"],
                    question_count=row["question_count"],
                    completion_message=row["completion_message"],
                )
            return None

    def add_question(
        self,
        survey_id: int,
        text: str,
        qtype: str,
        options: Optional[List[str]] = None,
        order_num: Optional[int] = None,
    ):
        with self._connect() as conn:
            if order_num is None:
                row = conn.execute(
                    "SELECT COALESCE(MAX(order_num), 0) + 1 as next FROM questions WHERE survey_id = ?",
                    (survey_id,),
                ).fetchone()
                order_num = row["next"]
            conn.execute(
                "INSERT INTO questions (survey_id, text, type, order_num, options) VALUES (?, ?, ?, ?, ?)",
                (survey_id, text, qtype, order_num, json.dumps(options) if options else None),
            )

    def get_questions(self, survey_id: int) -> List[Question]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM questions WHERE survey_id = ? ORDER BY order_num",
                (survey_id,),
            ).fetchall()
            return [
                Question(
                    id=row["id"],
                    survey_id=row["survey_id"],
                    text=row["text"],
                    type=row["type"],
                    order_num=row["order_num"],
                    options=json.loads(row["options"]) if row["options"] else None,
                )
                for row in rows
            ]

    def deactivate_survey(self, survey_id: int):
        with self._connect() as conn:
            conn.execute("UPDATE surveys SET is_active = 0 WHERE id = ?", (survey_id,))

    def activate_survey(self, survey_id: int):
        with self._connect() as conn:
            conn.execute("UPDATE surveys SET is_active = 1 WHERE id = ?", (survey_id,))

    def toggle_survey(self, survey_id: int) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT is_active FROM surveys WHERE id = ?", (survey_id,)).fetchone()
            if row:
                new = 0 if row["is_active"] else 1
                conn.execute("UPDATE surveys SET is_active = ? WHERE id = ?", (new, survey_id))
                return bool(new)
            return False

    def update_survey(self, survey_id: int, title: str, description: str, completion_message: str):
        with self._connect() as conn:
            conn.execute(
                "UPDATE surveys SET title = ?, description = ?, completion_message = ? WHERE id = ?",
                (title, description, completion_message, survey_id),
            )

    def delete_question(self, question_id: int):
        with self._connect() as conn:
            conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))

    def remove_admin(self, user_id: int):
        with self._connect() as conn:
            conn.execute("DELETE FROM admins WHERE user_id = ?", (user_id,))

    def get_active_surveys(self) -> List[Survey]:
        return self.get_surveys(active_only=True)

    def create_response(self, survey_id: int, user_id: int) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO responses (survey_id, user_id) VALUES (?, ?)",
                (survey_id, user_id),
            )
            return cur.lastrowid

    def save_answer(self, response_id: int, question_id: int, value: str):
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO answers (response_id, question_id, value) VALUES (?, ?, ?)",
                (response_id, question_id, value),
            )

    def complete_response(self, response_id: int):
        with self._connect() as conn:
            conn.execute(
                "UPDATE responses SET completed_at = CURRENT_TIMESTAMP WHERE id = ?",
                (response_id,),
            )

    def get_results(self, survey_id: int) -> Dict[str, Any]:
        with self._connect() as conn:
            survey = self.get_survey(survey_id)
            questions = self.get_questions(survey_id)
            total = conn.execute(
                "SELECT COUNT(*) FROM responses WHERE survey_id = ? AND completed_at IS NOT NULL",
                (survey_id,),
            ).fetchone()[0]

            answers = {}
            for q in questions:
                rows = conn.execute(
                    """
                    SELECT a.value FROM answers a
                    JOIN responses r ON a.response_id = r.id
                    WHERE a.question_id = ? AND r.completed_at IS NOT NULL
                    """,
                    (q.id,),
                ).fetchall()
                answers[q.id] = [row["value"] for row in rows]

            return {
                "survey": survey,
                "questions": questions,
                "total_responses": total,
                "answers": answers,
            }

    def get_individual_results(self, survey_id: int) -> List[Dict]:
        with self._connect() as conn:
            responses = conn.execute(
                """
                SELECT id, user_id, started_at, completed_at
                FROM responses
                WHERE survey_id = ? AND completed_at IS NOT NULL
                ORDER BY completed_at DESC
                """,
                (survey_id,),
            ).fetchall()

            result = []
            for r in responses:
                ans_rows = conn.execute(
                    """
                    SELECT a.question_id, a.value, q.text, q.type
                    FROM answers a
                    JOIN questions q ON a.question_id = q.id
                    WHERE a.response_id = ?
                    ORDER BY q.order_num
                    """,
                    (r["id"],),
                ).fetchall()
                result.append({
                    "user_id": r["user_id"],
                    "completed_at": r["completed_at"],
                    "answers": [
                        {"question": a["text"], "value": a["value"], "type": a["type"]}
                        for a in ans_rows
                    ],
                })
            return result
