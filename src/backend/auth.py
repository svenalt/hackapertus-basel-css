"""Registration and login with insurance number and password.

Passwords are hashed with Argon2 (pwdlib); a login returns a JWT (PyJWT, HS256) that the
frontend sends as `Authorization: Bearer <token>`. JWT_SECRET signs the tokens: when it
is unset, a random one is made at startup and every login ends with a restart.
"""

from __future__ import annotations

import logging
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pwdlib import PasswordHash
from pydantic import BaseModel, Field
from sqlmodel import Session, or_, select

from db import SessionDep
from models import User
from schemas import Language

log = logging.getLogger(__name__)

ALGORITHM = "HS256"
password_hash = PasswordHash.recommended()
# Checked when the insurance number is unknown, so a login takes as long either way.
_DUMMY_HASH = password_hash.hash("not a password of anyone")
_generated_secret = secrets.token_hex(32)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

router = APIRouter(tags=["auth"])


_warned = False


def _secret() -> str:
    global _warned
    secret = os.environ.get("JWT_SECRET")
    if secret:
        return secret
    if not _warned:
        log.warning("JWT_SECRET is not set: using a random one, so logins end when the API restarts")
        _warned = True
    return _generated_secret


def _token_minutes() -> int:
    return int(os.environ.get("ACCESS_TOKEN_MINUTES", "480"))


def create_token(user_id: int) -> str:
    expires = datetime.now(UTC) + timedelta(minutes=_token_minutes())
    return jwt.encode({"sub": str(user_id), "exp": expires}, _secret(), algorithm=ALGORITHM)


def user_from_token(session: Session, token: str) -> User:
    """The user the token was issued to; 401 when it is invalid, expired or the user is gone."""
    try:
        user_id = int(jwt.decode(token, _secret(), algorithms=[ALGORITHM])["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError) as error:
        raise HTTPException(401, "invalid or expired token", headers={"WWW-Authenticate": "Bearer"}) from error
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(401, "invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    return user


def current_user(session: SessionDep, token: Annotated[str | None, Depends(oauth2_scheme)]) -> User:
    if not token:
        raise HTTPException(401, "not logged in", headers={"WWW-Authenticate": "Bearer"})
    return user_from_token(session, token)


CurrentUser = Annotated[User, Depends(current_user)]


class UserOut(BaseModel):
    id: int
    insurance_number: str
    first_name: str
    last_name: str
    email: str
    preferred_language: Language


EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class Registration(BaseModel):
    insurance_number: str = Field(min_length=3, max_length=30, pattern=r"^[0-9A-Za-z.\-]+$")
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=254, pattern=EMAIL_PATTERN)
    preferred_language: Language = "de"
    password: str = Field(min_length=8, max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


def _token_response(user: User) -> TokenResponse:
    return TokenResponse(access_token=create_token(user.id), user=UserOut.model_validate(user, from_attributes=True))


@router.post("/auth/register", response_model=TokenResponse, status_code=201)
def register(registration: Registration, session: SessionDep) -> TokenResponse:
    email = registration.email.strip().lower()
    taken = session.exec(
        select(User).where(or_(User.insurance_number == registration.insurance_number, User.email == email))
    ).first()
    if taken:
        raise HTTPException(409, "insurance number or email already registered")
    user = User(
        insurance_number=registration.insurance_number,
        first_name=registration.first_name.strip(),
        last_name=registration.last_name.strip(),
        email=email,
        preferred_language=registration.preferred_language,
        password_hash=password_hash.hash(registration.password),
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return _token_response(user)


@router.post("/auth/login", response_model=TokenResponse)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], session: SessionDep) -> TokenResponse:
    """OAuth2 password form: `username` is the insurance number."""
    user = session.exec(select(User).where(User.insurance_number == form.username.strip())).first()
    valid = password_hash.verify(form.password, user.password_hash if user else _DUMMY_HASH)
    if not (user and valid):
        raise HTTPException(401, "wrong insurance number or password", headers={"WWW-Authenticate": "Bearer"})
    return _token_response(user)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user, from_attributes=True)



class AccountChange(BaseModel):
    """What a user can change in the settings; a field left out stays as it is."""

    email: str | None = Field(None, max_length=254, pattern=EMAIL_PATTERN)
    preferred_language: Language | None = None


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


@router.patch("/me", response_model=UserOut)
def change_account(change: AccountChange, user: CurrentUser, session: SessionDep) -> UserOut:
    """Email and preferred language; 409 when the email belongs to another account."""
    if change.email is not None:
        email = change.email.strip().lower()
        taken = session.exec(select(User).where(User.email == email, User.id != user.id)).first()
        if taken:
            raise HTTPException(409, "email already registered")
        user.email = email
    if change.preferred_language is not None:
        user.preferred_language = change.preferred_language
    session.add(user)
    session.commit()
    session.refresh(user)
    return UserOut.model_validate(user, from_attributes=True)


@router.post("/me/password", status_code=204)
def change_password(change: PasswordChange, user: CurrentUser, session: SessionDep) -> None:
    """A new password, only with the current one; 403 when that is wrong. The login stays valid."""
    if not password_hash.verify(change.current_password, user.password_hash):
        raise HTTPException(403, "current password is wrong")
    user.password_hash = password_hash.hash(change.new_password)
    session.add(user)
    session.commit()
