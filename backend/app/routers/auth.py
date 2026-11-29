from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import audit
from app.db import SessionDep
from app.deps import CurrentUser, require
from app.models import User
from app.schemas import Login, Token, UserIn, UserOut
from app.security import check_password, hash_password, make_token

router = APIRouter(tags=["auth"])

# Checked when the email is unknown, so a wrong email and a wrong password take equally long.
_DUMMY_HASH = hash_password("not-a-real-password")


@router.post("/auth/login")
async def login(body: Login, session: SessionDep, request: Request) -> Token:
    user = await session.scalar(select(User).where(User.email == body.email.lower()))
    ok = check_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not ok:
        await audit.record(session, request, None, "login", "session", outcome="denied")
        raise HTTPException(401, "Wrong email or password")
    await audit.record(session, request, user, "login", "session")
    return Token(access_token=make_token(user.id, user.role), role=user.role)


@router.get("/users/me")
async def me(user: CurrentUser) -> UserOut:
    return UserOut(id=user.id, email=user.email, role=user.role)


@router.post("/users", status_code=201)
async def create_user(
    body: UserIn,
    session: SessionDep,
    request: Request,
    admin: User = Depends(require("admin")),  # noqa: B008
) -> UserOut:
    user = User(
        email=body.email.lower(), password_hash=hash_password(body.password), role=body.role
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as e:
        await session.rollback()
        raise HTTPException(409, "That email is already registered") from e
    await audit.record(session, request, admin, "create", "user", str(user.id))
    return UserOut(id=user.id, email=user.email, role=body.role)
