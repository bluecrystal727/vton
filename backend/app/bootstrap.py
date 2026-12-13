import os
from getpass import getpass

from sqlalchemy import inspect, select, text
from sqlalchemy.exc import DBAPIError

from .models import Account, Base, SessionLocal, engine
from .schemas import LoginInput
from .security import password_hash


def main():
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        if not any(column["name"] == "archived_at" for column in inspect(connection).get_columns("stores")):
            try:
                connection.execute(text("ALTER TABLE stores ADD COLUMN archived_at DATETIME NULL"))
            except DBAPIError:
                # Another process may have upgraded the database after the first inspection.
                if not any(column["name"] == "archived_at" for column in inspect(connection).get_columns("stores")):
                    raise
    email = os.getenv("BOOTSTRAP_ADMIN_EMAIL")
    if not email:
        return
    with SessionLocal.begin() as db:
        if db.scalar(select(Account.id).where(Account.role == "admin").limit(1)) is not None:
            return
        password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD") or getpass("Initial admin password: ")
        data = LoginInput(email=email, password=password)
        if len(data.password) < 12:
            raise SystemExit("Use an admin password with at least 12 characters.")
        db.add(Account(
            name=os.getenv("BOOTSTRAP_ADMIN_NAME", "Administrator"), email=data.email,
            role="admin", password_hash=password_hash(data.password),
        ))


if __name__ == "__main__":
    main()
