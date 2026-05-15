from datetime import date, datetime, timedelta
import time as _time
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User
from ..auth import hash_password, verify_password, create_access_token, decode_token

router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str = Field(min_length=4, max_length=100)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


def _get_user_from_token(request: Request, db: Session) -> User | None:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    payload = decode_token(auth[7:])
    if payload is None:
        return None
    try:
        return db.query(User).filter(User.id == int(payload["sub"])).first()
    except (ValueError, KeyError):
        return None


def _check_expired(user: User) -> bool:
    if user.expire_date and user.expire_date < date.today():
        return True
    return False


MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username).first()

    if user:
        if user.login_locked_until and user.login_locked_until > datetime.utcnow():
            remaining = int((user.login_locked_until - datetime.utcnow()).total_seconds() // 60) + 1
            raise HTTPException(status_code=429, detail=f"账号已锁定，请 {remaining} 分钟后重试")

    if not user or not verify_password(body.password, user.password_hash):
        if user:
            user.failed_login_count += 1
            if user.failed_login_count >= MAX_LOGIN_ATTEMPTS:
                user.login_locked_until = datetime.utcnow() + timedelta(minutes=LOCKOUT_MINUTES)
            db.commit()
        _time.sleep(1)
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    if _check_expired(user):
        raise HTTPException(status_code=403, detail="账号已到期，请联系管理员")

    # 登录成功，重置计数
    user.failed_login_count = 0
    user.login_locked_until = None
    db.commit()

    token = create_access_token(user.id, user.username)
    return TokenResponse(access_token=token, username=user.username)


@router.post("/change-password")
def change_password(body: ChangePasswordRequest, request: Request, db: Session = Depends(get_db)):
    user = _get_user_from_token(request, db)
    if user is None:
        raise HTTPException(status_code=401, detail="未登录")

    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="原密码错误")

    user.password_hash = hash_password(body.new_password)
    db.commit()
    return {"ok": True, "message": "密码修改成功"}
