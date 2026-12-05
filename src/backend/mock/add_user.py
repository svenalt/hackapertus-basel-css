"""Adds one user to the database by hand (DATABASE_URL, default storage/css.db).

Run from src/backend:
    uv run python -m mock.add_user
    uv run python -m mock.add_user --insurance-number 100.000.002 --password anderes-passwort --first-name Max

An existing user with the same insurance number or email is left as it is.
"""

from __future__ import annotations

import argparse

from dotenv import load_dotenv
from sqlmodel import Session, or_, select

load_dotenv()

import db  # noqa: E402
from auth import password_hash  # noqa: E402
from models import User  # noqa: E402

DEMO = {
    "insurance_number": "100.000.001",
    "password": "demo-passwort",
    "first_name": "Anna",
    "last_name": "Demo",
    "email": "anna.demo@example.ch",
    "language": "de",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for field, value in DEMO.items():
        parser.add_argument(f"--{field.replace('_', '-')}", default=value, help=f"default: {value}")
    args = parser.parse_args()

    with Session(db.engine()) as session:
        existing = session.exec(
            select(User).where(or_(User.insurance_number == args.insurance_number, User.email == args.email.lower()))
        ).first()
        if existing:
            print(f"User {existing.insurance_number} ({existing.email}) already exists, left as it is.")
            return
        session.add(
            User(
                insurance_number=args.insurance_number,
                first_name=args.first_name,
                last_name=args.last_name,
                email=args.email.lower(),
                preferred_language=args.language,
                password_hash=password_hash.hash(args.password),
            )
        )
        session.commit()
    print(f"Created user {args.insurance_number} with password {args.password!r} in {db.engine().url}.")


if __name__ == "__main__":
    main()
