"""Демо-данные для mock-режима."""

from app.core.security import hash_password
from app.models import Apartment, Role, User
from app.repositories.users import UserRepository
from app.workers.scheduler import sync_suppliers

DEMO_USERS = [
    ("admin@example.com", "Админ", "admin12345", Role.admin),
    ("user@example.com", "Гость", "user12345", Role.user),
]


async def seed(container) -> None:
    async with container.db.session() as session:
        users = UserRepository(session)
        if await users.by_email(DEMO_USERS[0][0]):
            created = False
        else:
            created = True
            for email, name, password, role in DEMO_USERS:
                users.add(
                    User(
                        email=email,
                        full_name=name,
                        password_hash=hash_password(password),
                        role=role,
                    )
                )
            for i, city in enumerate(["Алматы", "Алматы", "Астана"], start=1):
                session.add(
                    Apartment(
                        title=f"Уютная квартира №{i}",
                        city=city,
                        address=f"пр. Абая, {i * 10}",
                        rooms=i,
                        max_guests=i + 1,
                        price_per_night=12_000 + i * 4_000,
                    )
                )
            await session.commit()
    if created:
        await sync_suppliers(container)
