import os
from datetime import datetime, timedelta, timezone
from secrets import token_hex

import jwt
from fastapi import HTTPException
from passlib.context import CryptContext
from sqlalchemy import select

from .models import User

ALGORITHM = "HS256"
TOKEN_MINUTES = 60
KEY = os.getenv("SHOP_SECRET") or token_hex(32)
PASSWORDS = CryptContext(schemes=["bcrypt"])


def hash_password(password):
    return PASSWORDS.hash(password)


def login(db, username, password):
    user = db.scalar(select(User).where(User.username == username.strip().lower()))
    valid = False
    password = password.strip()
    if len(password.encode("utf-8")) <= 72 and "\x00" not in password:
        valid, _ = PASSWORDS.verify_and_update(password, user.password_hash if user else None)
    if not user or not valid:
        raise HTTPException(401, "Логин немесе құпиясөз дұрыс емес", headers={"WWW-Authenticate": "Bearer"})
    return user


def issue_token(user):
    return jwt.encode(
        {"sub": str(user.id), "exp": datetime.now(timezone.utc) + timedelta(minutes=TOKEN_MINUTES)},
        KEY,
        algorithm=ALGORITHM,
    )


def resolve_user(db, token):
    if token:
        try:
            claims = jwt.decode(token, KEY, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]})
            return db.get(User, int(claims["sub"]))
        except (jwt.InvalidTokenError, ValueError):
            pass
    return None
