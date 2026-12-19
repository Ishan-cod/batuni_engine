from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.dialects.postgresql import insert

from app.db.models.user import User


class UserRepository:
    def __init__(self, session_factory):
        self._session_factory = session_factory

    def get_or_create_google_user(self, claims: dict[str, Any]) -> User:
        """Upsert by Google's stable `sub`, never by email."""
        google_sub = claims.get("sub")
        email = claims.get("email")
        if not google_sub or not email:
            raise ValueError("Google account is missing required identity claims")

        now = datetime.now(timezone.utc)
        values = {
            "google_sub": str(google_sub),
            "email": str(email).lower(),
            "name": claims.get("name"),
            "picture": claims.get("picture"),
            "last_login_at": now,
            "updated_at": now,
        }

        statement = (
            insert(User)
            .values(**values)
            .on_conflict_do_update(
                index_elements=[User.google_sub],
                set_={
                    "email": values["email"],
                    "name": values["name"],
                    "picture": values["picture"],
                    "last_login_at": now,
                    "updated_at": now,
                },
            )
            .returning(User)
        )

        with self._session_factory() as session:
            with session.begin():
                user = session.execute(statement).scalar_one()
                session.expunge(user)
                return user
