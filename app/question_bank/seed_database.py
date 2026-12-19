from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert

from app.db.database import SessionLocal
from app.db.models.question import QuestionBankItem

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SEED_PATH = PROJECT_ROOT / "app" / "question_bank" / "questions.seed.json"


def seed_question_bank() -> int:
    payload = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    questions = payload["questions"] if isinstance(payload, dict) else payload
    inserted = 0

    with SessionLocal() as session:
        with session.begin():
            for question in questions:
                legacy_type = question.get("type")
                question_type = question.get("question_type")
                problem_type = question.get("problem_type")

                if question_type is None:
                    question_type = "coding" if legacy_type in {"coding", "dsa"} else legacy_type
                if problem_type is None and legacy_type == "dsa":
                    problem_type = "dsa"

                values = {
                    "question_id": question["question_id"],
                    "version": int(question.get("version", 1)),
                    "status": question.get("status", "draft"),
                    "question_type": question_type or "coding",
                    "problem_type": problem_type,
                    "difficulty": question.get("difficulty", "medium"),
                    "title": question.get("title", question["question_id"]),
                    "topics": question.get("topics", []),
                    "duration_minutes": int(question.get("duration_minutes", 30)),
                    "payload": question,
                }
                statement = (
                    insert(QuestionBankItem)
                    .values(**values)
                    .on_conflict_do_nothing(
                        index_elements=["question_id", "version"]
                    )
                )
                result = session.execute(statement)
                inserted += result.rowcount or 0

    return inserted


if __name__ == "__main__":
    count = seed_question_bank()
    print(f"Question bank seed complete. Inserted {count} new question versions.")
