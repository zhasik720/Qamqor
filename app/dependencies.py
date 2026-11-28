from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .database import session_for
from .security import resolve_user


def get_db(request: Request):
    yield from session_for(request)


DB = Annotated[Session, Depends(get_db)]
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/token")


def api_user(db: DB, token: Annotated[str, Depends(oauth2)]):
    user = resolve_user(db, token)
    if not user:
        raise HTTPException(401, "Токен жарамсыз немесе мерзімі өткен", headers={"WWW-Authenticate": "Bearer"})
    return user


def require_admin(user):
    if user.role != "admin":
        raise HTTPException(403, "Бұл әрекетке әкімші рөлі қажет")
    return user


def api_admin(user: Annotated[object, Depends(api_user)]):
    return require_admin(user)
