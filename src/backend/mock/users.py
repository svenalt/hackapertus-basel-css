"""The mock users: login, name, address and deductible. Their logins are listed in README.md."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

PASSWORD = "password"  # the same for all; public, see NO_MOCK_DB in __init__.py


@dataclass(frozen=True)
class MockUser:
    insurance_number: str
    first_name: str
    last_name: str
    street: str
    town: str
    deductible: Decimal  # the deductible chosen, used for their statements of benefits
    language: str = "de"  # preferred language of the app and the answers

    @property
    def name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @property
    def email(self) -> str:
        return f"{self.first_name.lower()}@example.ch"


USERS = [
    MockUser("1111", "Sven", "Sven", "Rheinweg 14", "4058 Basel", Decimal(300)),
    MockUser("2222", "Joaquin", "Joaquin", "Lindenstrasse 7", "3012 Bern", Decimal(1500)),
    MockUser("3333", "Alba", "Alba", "Museggstrasse 22", "6004 Luzern", Decimal(500), "fr"),
    MockUser("4444", "Reto", "Reto", "Bahnhofstrasse 31", "8400 Winterthur", Decimal(2500)),
    MockUser("5555", "Daniele", "Daniele", "Rosenbergstrasse 9", "9000 St. Gallen", Decimal(1000), "it"),
]
