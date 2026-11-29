"""Creates one demo user per role. Run: python -m app.seed

The password comes from DEMO_PASSWORD. Without it the local default is used, which is fine on
your own machine and not on a server.
"""

import asyncio
import os

from sqlalchemy import select

from app.db import Session, create_tables
from app.models import User
from app.security import hash_password

DEMO = [
    ("admin@clinic.test", "admin"),
    ("doctor@clinic.test", "clinician"),
    ("desk@clinic.test", "front_desk"),
    ("interface@clinic.test", "interface"),
]
LOCAL_PASSWORD = "demo-password-1"


async def main() -> None:
    password = os.environ.get("DEMO_PASSWORD") or LOCAL_PASSWORD
    await create_tables()
    async with Session() as session:
        for email, role in DEMO:
            if await session.scalar(select(User).where(User.email == email)) is None:
                session.add(User(email=email, password_hash=hash_password(password), role=role))
        await session.commit()
    shown = "the password you set in DEMO_PASSWORD" if os.environ.get("DEMO_PASSWORD") else password
    print(f"Demo users ready ({shown}): " + ", ".join(e for e, _ in DEMO))


if __name__ == "__main__":
    asyncio.run(main())
