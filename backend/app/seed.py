"""Creates one demo user per role. Run: python -m app.seed"""

import asyncio

from sqlalchemy import select

from app.db import Session, create_tables
from app.models import User
from app.security import hash_password

DEMO = [
    ("admin@clinic.test", "admin"),
    ("doctor@clinic.test", "clinician"),
    ("desk@clinic.test", "front_desk"),
]
PASSWORD = "demo-password-1"


async def main() -> None:
    await create_tables()
    async with Session() as session:
        for email, role in DEMO:
            if await session.scalar(select(User).where(User.email == email)) is None:
                session.add(User(email=email, password_hash=hash_password(PASSWORD), role=role))
        await session.commit()
    print(f"Demo users ready, password {PASSWORD}: " + ", ".join(e for e, _ in DEMO))


if __name__ == "__main__":
    asyncio.run(main())
