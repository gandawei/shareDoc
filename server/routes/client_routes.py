"""客户端配置接口：获取账户设置、上报 API 用量、获取加密密钥配置"""
import json
from datetime import date
from typing import Tuple
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, ApiUsage, SystemConfig
from ..auth import decode_token
from ..crypto_utils import encrypt as _encrypt
from ..config import ENCRYPTION_KEY

router = APIRouter()


def _get_user(request: Request, db: Session = Depends(get_db)) -> Tuple[User, Session]:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未登录")
    payload = decode_token(auth_header[7:])
    if payload is None:
        raise HTTPException(status_code=401, detail="Token 无效")
    try:
        user_id = int(payload["sub"])
    except (ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Token 无效")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="用户不存在")
    return user, db


@router.get("/config", response_model=None)
def get_config(user_and_db: Tuple[User, Session] = Depends(_get_user)):
    user, db = user_and_db

    # 检查账号到期
    if user.expire_date and user.expire_date < date.today():
        return {
            "enable_rename": False, "enable_rotate": False,
            "enable_upload": False, "file_size_limit_mb": 0,
            "expired": True,
        }

    today = date.today()

    def _get_count(api_type: str) -> int:
        row = db.query(ApiUsage).filter(
            ApiUsage.user_id == user.id,
            ApiUsage.date == today,
            ApiUsage.api_type == api_type,
        ).first()
        return row.count if row else 0

    baidu_count = _get_count("baidu_ocr")
    deepseek_count = _get_count("deepseek")
    upload_count = _get_count("upload")

    rename_enabled = user.enable_rename
    rotate_enabled = user.enable_rotate
    upload_enabled = True

    if user.baidu_ocr_daily_limit > 0 and baidu_count >= user.baidu_ocr_daily_limit:
        rename_enabled = False
        rotate_enabled = False
    if user.deepseek_daily_limit > 0 and deepseek_count >= user.deepseek_daily_limit:
        rename_enabled = False
    if user.upload_daily_limit > 0 and upload_count >= user.upload_daily_limit:
        upload_enabled = False

    return {
        "enable_rename": rename_enabled,
        "enable_rotate": rotate_enabled,
        "enable_upload": upload_enabled,
        "file_size_limit_mb": user.file_size_limit_mb,
        "baidu_ocr_daily_limit": user.baidu_ocr_daily_limit,
        "deepseek_daily_limit": user.deepseek_daily_limit,
        "upload_daily_limit": user.upload_daily_limit,
        "baidu_ocr_used_today": baidu_count,
        "deepseek_used_today": deepseek_count,
        "upload_used_today": upload_count,
    }


class ReportUsageRequest(BaseModel):
    api_type: str  # "baidu_ocr" or "deepseek"


@router.post("/report-usage", response_model=None)
def report_usage(
    body: ReportUsageRequest,
    user_and_db: Tuple[User, Session] = Depends(_get_user),
):
    user, db = user_and_db
    if user.expire_date and user.expire_date < date.today():
        raise HTTPException(status_code=403, detail="账号已到期")
    today = date.today()

    usage = db.query(ApiUsage).filter(
        ApiUsage.user_id == user.id,
        ApiUsage.date == today,
        ApiUsage.api_type == body.api_type,
    ).first()

    if usage:
        usage.count += 1
    else:
        usage = ApiUsage(user_id=user.id, date=today, api_type=body.api_type, count=1)
        db.add(usage)

    db.commit()
    return {"ok": True, "count": usage.count}


@router.get("/secret-config")
def get_secret_config(request: Request, user_and_db: Tuple[User, Session] = Depends(_get_user)):
    """返回加密后的第三方 API 密钥配置。"""
    user, db = user_and_db

    rows = db.query(SystemConfig).all()
    cfg = {r.key: r.value for r in rows}

    payload = json.dumps({
        "baidu_api_key": cfg.get("baidu_api_key", ""),
        "baidu_secret_key": cfg.get("baidu_secret_key", ""),
        "deepseek_api_key": cfg.get("deepseek_api_key", ""),
        "deepseek_base_url": cfg.get("deepseek_base_url", "https://api.deepseek.com"),
    }, ensure_ascii=False)

    encrypted = _encrypt(payload, ENCRYPTION_KEY)
    return {"data": encrypted}
