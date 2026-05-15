import os
from datetime import date, datetime, timedelta
from fastapi import FastAPI, Request, Form, Depends
from fastapi.responses import RedirectResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
from pydantic import BaseModel, Field
from .database import init_db, get_db
from .models import User, UploadedFile, ApiUsage
from .auth import hash_password, verify_password, create_access_token, decode_token
from .routes.auth import router as auth_router
from .routes.files import router as files_router
from .routes.client_routes import router as client_router

app = FastAPI(title="扫描件同步系统")

app.mount("/static", StaticFiles(directory="server/static"), name="static")
templates = Jinja2Templates(directory="server/templates")

app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
app.include_router(files_router, prefix="/api/files", tags=["files"])
app.include_router(client_router, prefix="/api/client", tags=["client"])


@app.on_event("startup")
def startup():
    init_db()


def _get_web_user(request: Request, db: Session) -> User | None:
    token = request.cookies.get("token")
    if not token:
        return None
    payload = decode_token(token)
    if payload is None:
        return None
    return db.query(User).filter(User.id == int(payload["sub"])).first()


@app.get("/")
def index(request: Request, db: Session = Depends(get_db)):
    user = _get_web_user(request, db)
    if user:
        return RedirectResponse("/files")
    return templates.TemplateResponse("login.html", {"request": request, "user": None})


@app.post("/login")
def login_post(request: Request, username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == username).first()

    if user and user.login_locked_until and user.login_locked_until > datetime.utcnow():
        remaining = int((user.login_locked_until - datetime.utcnow()).total_seconds() // 60) + 1
        return templates.TemplateResponse("login.html", {"request": request, "user": None, "error": f"账号已锁定，请 {remaining} 分钟后重试"})

    if not user or not verify_password(password, user.password_hash):
        if user:
            user.failed_login_count += 1
            if user.failed_login_count >= 5:
                user.login_locked_until = datetime.utcnow() + timedelta(minutes=15)
            db.commit()
        import time
        time.sleep(1)
        return templates.TemplateResponse("login.html", {"request": request, "user": None, "error": "用户名或密码错误"})

    if user.expire_date and user.expire_date < date.today():
        return templates.TemplateResponse("login.html", {"request": request, "user": None, "error": "账号已到期，请联系管理员"})

    user.failed_login_count = 0
    user.login_locked_until = None
    db.commit()

    token = create_access_token(user.id, user.username)
    resp = RedirectResponse("/files", status_code=303)
    resp.set_cookie("token", token, httponly=True, max_age=86400)
    return resp


@app.get("/logout")
def logout():
    resp = RedirectResponse("/")
    resp.delete_cookie("token")
    return resp


@app.get("/change-password")
def change_password_page(request: Request, db: Session = Depends(get_db)):
    user = _get_web_user(request, db)
    if not user:
        return RedirectResponse("/")
    return templates.TemplateResponse("change_password.html", {
        "request": request,
        "user": {"username": user.username, "is_admin": user.is_admin},
    })


@app.post("/change-password")
def change_password_post(
    request: Request,
    old_password: str = Form(...),
    new_password: str = Form(min_length=4),
    db: Session = Depends(get_db),
):
    user = _get_web_user(request, db)
    if not user:
        return RedirectResponse("/")

    if not verify_password(old_password, user.password_hash):
        return templates.TemplateResponse("change_password.html", {
            "request": request,
            "user": {"username": user.username, "is_admin": user.is_admin},
            "error": "原密码错误",
        })

    user.password_hash = hash_password(new_password)
    db.commit()
    return templates.TemplateResponse("change_password.html", {
        "request": request,
        "user": {"username": user.username, "is_admin": user.is_admin},
        "success": "密码修改成功",
    })


@app.get("/files")
def files_page(request: Request, page: int = 1, db: Session = Depends(get_db)):
    user = _get_web_user(request, db)
    if not user:
        return RedirectResponse("/")

    page_size = 20
    query = db.query(UploadedFile)
    if not user.is_admin:
        query = query.filter(UploadedFile.uploader_id == user.id)
    total = query.count()
    records = (
        query
        .order_by(desc(UploadedFile.uploaded_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    files_data = [
        {
            "id": f.id,
            "filename": f.filename,
            "file_size": f.file_size,
            "download_count": f.download_count,
            "uploaded_at": str(f.uploaded_at),
            "uploader_name": f.uploader.username,
        }
        for f in records
    ]

    return templates.TemplateResponse("list.html", {
        "request": request,
        "user": {"username": user.username, "is_admin": user.is_admin},
        "files": files_data,
        "page": page,
        "total": total,
        "total_pages": max((total + page_size - 1) // page_size, 1),
    })


@app.get("/download/{file_id}")
def web_download(file_id: int, request: Request, db: Session = Depends(get_db)):
    user = _get_web_user(request, db)
    if not user:
        return RedirectResponse("/")

    record = db.query(UploadedFile).filter(UploadedFile.id == file_id).first()
    if record is None:
        return templates.TemplateResponse("login.html", {"request": request, "user": None, "error": "文件不存在"})
    if not user.is_admin and record.uploader_id != user.id:
        return templates.TemplateResponse("login.html", {"request": request, "user": None, "error": "无权访问"})
    if not os.path.exists(record.file_path):
        return templates.TemplateResponse("login.html", {"request": request, "user": None, "error": "文件已被删除"})

    record.download_count += 1
    db.commit()

    return FileResponse(
        path=record.file_path,
        filename=record.filename,
        media_type="application/pdf",
    )


@app.get("/admin")
def admin_page(request: Request, db: Session = Depends(get_db)):
    user = _get_web_user(request, db)
    if not user or not user.is_admin:
        return RedirectResponse("/")

    today = date.today()
    users = db.query(User).order_by(User.created_at).all()

    user_data = []
    for u in users:
        baidu_usage = db.query(ApiUsage).filter(
            ApiUsage.user_id == u.id, ApiUsage.date == today, ApiUsage.api_type == "baidu_ocr"
        ).first()
        deepseek_usage = db.query(ApiUsage).filter(
            ApiUsage.user_id == u.id, ApiUsage.date == today, ApiUsage.api_type == "deepseek"
        ).first()
        upload_usage = db.query(ApiUsage).filter(
            ApiUsage.user_id == u.id, ApiUsage.date == today, ApiUsage.api_type == "upload"
        ).first()

        def _total(api_type):
            return db.query(ApiUsage).filter(
                ApiUsage.user_id == u.id, ApiUsage.api_type == api_type
            ).with_entities(func.sum(ApiUsage.count)).scalar() or 0

        user_data.append({
            "id": u.id,
            "username": u.username,
            "is_admin": u.is_admin,
            "enable_rename": u.enable_rename,
            "enable_rotate": u.enable_rotate,
            "file_size_limit_mb": u.file_size_limit_mb,
            "baidu_ocr_daily_limit": u.baidu_ocr_daily_limit,
            "deepseek_daily_limit": u.deepseek_daily_limit,
            "upload_daily_limit": u.upload_daily_limit,
            "baidu_ocr_today": baidu_usage.count if baidu_usage else 0,
            "deepseek_today": deepseek_usage.count if deepseek_usage else 0,
            "upload_today": upload_usage.count if upload_usage else 0,
            "baidu_ocr_total": _total("baidu_ocr"),
            "deepseek_total": _total("deepseek"),
            "upload_total": _total("upload"),
            "expire_date": str(u.expire_date) if u.expire_date else "",
            "created_at": str(u.created_at)[:19],
        })

    return templates.TemplateResponse("admin.html", {
        "request": request,
        "user": {"username": user.username, "is_admin": True},
        "users": user_data,
        "file_count": db.query(UploadedFile).count(),
    })


@app.post("/admin/create-user")
def admin_create_user(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = _get_web_user(request, db)
    if not user or not user.is_admin:
        return RedirectResponse("/")

    existing = db.query(User).filter(User.username == username).first()
    if existing:
        return _render_admin_error(request, db, f"用户名 '{username}' 已存在")

    new_user = User(username=username, password_hash=hash_password(password))
    db.add(new_user)
    db.commit()
    return RedirectResponse("/admin", status_code=303)


@app.post("/admin/update-user")
def admin_update_user(
    request: Request,
    user_id: int = Form(...),
    enable_rename: str = Form("true"),
    enable_rotate: str = Form("true"),
    file_size_limit_mb: int = Form(10),
    baidu_ocr_daily_limit: int = Form(100),
    deepseek_daily_limit: int = Form(50),
    upload_daily_limit: int = Form(0),
    expire_date: str = Form(""),
    db: Session = Depends(get_db),
):
    admin = _get_web_user(request, db)
    if not admin or not admin.is_admin:
        return RedirectResponse("/")

    target = db.query(User).filter(User.id == user_id).first()
    if target:
        target.enable_rename = enable_rename in ("1", "true", "yes", "on")
        target.enable_rotate = enable_rotate in ("1", "true", "yes", "on")
        target.file_size_limit_mb = file_size_limit_mb
        target.baidu_ocr_daily_limit = baidu_ocr_daily_limit
        target.deepseek_daily_limit = deepseek_daily_limit
        target.upload_daily_limit = upload_daily_limit
        if expire_date.strip():
            target.expire_date = datetime.strptime(expire_date.strip(), "%Y-%m-%d").date()
        else:
            target.expire_date = None
        db.commit()

    return RedirectResponse("/admin", status_code=303)


def _render_admin_error(request: Request, db: Session, error: str):
    today = date.today()
    users = db.query(User).order_by(User.created_at).all()
    user_data = [{"id": u.id, "username": u.username, "is_admin": u.is_admin, "created_at": str(u.created_at)[:19]} for u in users]
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "user": {"username": "admin", "is_admin": True},
        "users": user_data,
        "file_count": db.query(UploadedFile).count(),
        "error": error,
    })
