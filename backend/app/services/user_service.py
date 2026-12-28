from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_password
from app.models.user import User
from app.schemas.auth import RegisterRequest


class EmailAlreadyRegistered(Exception):
    pass


class InvalidCredentials(Exception):
    pass


async def register_user(db: AsyncSession, payload: RegisterRequest) -> User:
    """
    Create a new user record.

    Raises EmailAlreadyRegistered if the email is taken.
    """
    existing = await db.execute(
        select(User).where(User.email == payload.email, User.deleted == False)
    )
    if existing.scalar_one_or_none() is not None:
        raise EmailAlreadyRegistered(payload.email)

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User:
    """
    Verify credentials and return the User.

    Raises InvalidCredentials on any mismatch.
    """
    result = await db.execute(
        select(User).where(User.email == email, User.deleted == False)
    )
    user = result.scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise InvalidCredentials()
    return user
