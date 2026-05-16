import os
import uuid
from datetime import date
from typing import Tuple
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc
from ..database import get_db
from ..models import User, UploadedFile, ApiUsage
from ..auth import decode_token
from ..config import UPLOAD_DIR

router = APIRouter()

MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50MB


def get_current_user(request: Request, db: Session = Depends(get_db)) -> Tuple[User, Session]:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未登录")
    payload = decode_token(auth_header[7:])
    if payload is None:
        raise HTTPException(status_code=401, detail="Token 无效或已过期")
    try:
        user_id = int(payload["sub"])
    except (ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Token 无效或已过期")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=401, detail="用户不存在")
    if user.expire_date and user.expire_date < date.today():
        raise HTTPException(status_code=403, detail="账号已到期，请联系管理员")
    return user, db


@router.post("/upload")
def upload_file(
    request: Request,
    file: UploadFile = File(...),
    user_and_db: Tuple[User, Session] = Depends(get_current_user),
):
    current_user, db = user_and_db

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="只支持 PDF 文件")

    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"文件超过大小限制 ({MAX_UPLOAD_BYTES // 1024 // 1024}MB)")

    content = file.file.read()
    file_size = len(content)

    if file_size > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"文件超过大小限制 ({MAX_UPLOAD_BYTES // 1024 // 1024}MB)")

    unique_name = f"{uuid.uuid4().hex}.pdf"
    save_path = os.path.join(UPLOAD_DIR, unique_name)

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    try:
        with open(save_path, "wb") as f:
            f.write(content)
    except OSError:
        raise HTTPException(status_code=507, detail="服务器存储空间不足")

    try:
        record = UploadedFile(
            filename=file.filename,
            original_name=file.filename,
            file_size=file_size,
            file_path=save_path,
            uploader_id=current_user.id,
        )
        db.add(record)
        db.commit()
        db.refresh(record)

        # 上报上传用量
        today = date.today()
        usage = db.query(ApiUsage).filter(
            ApiUsage.user_id == current_user.id,
            ApiUsage.date == today,
            ApiUsage.api_type == "upload",
        ).first()
        if usage:
            usage.count += 1
        else:
            db.add(ApiUsage(user_id=current_user.id, date=today, api_type="upload", count=1))
        db.commit()
    except Exception:
        if os.path.exists(save_path):
            os.remove(save_path)
        raise HTTPException(status_code=500, detail="文件保存失败")

    return {"id": record.id, "filename": record.filename, "file_size": record.file_size, "message": "上传成功"}


@router.get("/")
def list_files(
    page: int = 1,
    page_size: int = 20,
    user_and_db: Tuple[User, Session] = Depends(get_current_user),
):
    current_user, db = user_and_db

    if page < 1:
        page = 1
    if page_size < 1 or page_size > 100:
        page_size = 20

    query = db.query(UploadedFile)
    if not current_user.is_admin:
        query = query.filter(UploadedFile.uploader_id == current_user.id)
    total = query.count()
    files = (
        query
        .order_by(desc(UploadedFile.uploaded_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "items": [
            {
                "id": f.id,
                "filename": f.filename,
                "file_size": f.file_size,
                "download_count": f.download_count,
                "uploaded_at": f.uploaded_at.isoformat(),
                "uploader": f.uploader.username,
            }
            for f in files
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max((total + page_size - 1) // page_size, 1) if total > 0 else 0,
    }


@router.get("/{file_id}/download")
def download_file(
    file_id: int,
    user_and_db: Tuple[User, Session] = Depends(get_current_user),
):
    current_user, db = user_and_db

    record = db.query(UploadedFile).filter(UploadedFile.id == file_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail="文件不存在")
    if not current_user.is_admin and record.uploader_id != current_user.id:
        raise HTTPException(status_code=403, detail="无权访问此文件")
    if not os.path.exists(record.file_path):
        raise HTTPException(status_code=404, detail="文件已被删除")

    record.download_count += 1
    db.commit()

    return FileResponse(
        path=record.file_path,
        filename=record.filename,
        media_type="application/pdf",
    )
