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
from .models import User, UploadedFile, ApiUsage, SystemConfig
from .auth import hash_password, verify_password, create_access_token, decode_token
from .crypto_utils import encrypt as _encrypt
from .config import SECRET_KEY
from .routes.auth import router as auth_router
from .routes.files import router as files_router
from .routes.client_routes import router as client_router

app = FastAPI(title="扫描件同步系统")

app.mount("/static", StaticFiles(directory="server/static"), name="static")
templates = Jinja2Templates(directory="server/templates")
templates.env.cache_size = 0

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


def _login_context(request: Request, db: Session, **extra) -> dict:
    cfg = _get_system_config(db)
    return {
        "request": request,
        "user": None,
        "dl_url": cfg.get("client_download_url", ""),
        "dl_desc": cfg.get("client_download_desc", ""),
        "dl_count": int(cfg.get("client_download_count", "0")),
        **extra,
    }


@app.get("/login")
def login_page(request: Request, db: Session = Depends(get_db)):
    user = _get_web_user(request, db)
    if user:
        return RedirectResponse("/files")
    return templates.TemplateResponse("login_form.html", {"request": request, "user": None})


@app.get("/")
def index(request: Request, db: Session = Depends(get_db)):
    user = _get_web_user(request, db)
    if user:
        return RedirectResponse("/files")
    return templates.TemplateResponse("login.html", _login_context(request, db))


@app.post("/login")
def login_post(request: Request, username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == username).first()

    if user and user.login_locked_until and user.login_locked_until > datetime.utcnow():
        remaining = int((user.login_locked_until - datetime.utcnow()).total_seconds() // 60) + 1
        return templates.TemplateResponse("login.html", _login_context(request, db, error=f"账号已锁定，请 {remaining} 分钟后重试"))

    if not user or not verify_password(password, user.password_hash):
        if user:
            user.failed_login_count += 1
            if user.failed_login_count >= 5:
                user.login_locked_until = datetime.utcnow() + timedelta(minutes=15)
            db.commit()
        import time
        time.sleep(1)
        return templates.TemplateResponse("login.html", _login_context(request, db, error="用户名或密码错误"))

    if user.expire_date and user.expire_date < date.today():
        return templates.TemplateResponse("login.html", _login_context(request, db, error="账号已到期，请联系管理员"))

    user.failed_login_count = 0
    user.login_locked_until = None
    db.commit()

    token = create_access_token(user.id, user.username)
    resp = RedirectResponse("/files", status_code=303)
    resp.set_cookie("token", token, httponly=True, max_age=604800)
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


@app.get("/preview/{file_id}")
def web_preview(file_id: int, request: Request, db: Session = Depends(get_db)):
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

    return FileResponse(
        path=record.file_path,
        media_type="application/pdf",
        headers={"Content-Disposition": "inline"},
    )


def _build_user_data(db: Session, page: int = 1, page_size: int = 10) -> tuple[list[dict], int]:
    today = date.today()
    total = db.query(User).count()
    users = (
        db.query(User)
        .order_by(User.created_at)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    result = []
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

        result.append({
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
    return result, total


@app.get("/admin")
def admin_page(request: Request, user_page: int = 1, db: Session = Depends(get_db)):
    user = _get_web_user(request, db)
    if not user or not user.is_admin:
        return RedirectResponse("/")

    return _render_admin(request, db, user_page=user_page)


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
    new_password: str = Form(""),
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
        if new_password.strip():
            target.password_hash = hash_password(new_password.strip())
        db.commit()

    return RedirectResponse("/admin", status_code=303)


def _get_system_config(db: Session) -> dict[str, str]:
    rows = db.query(SystemConfig).all()
    return {r.key: r.value for r in rows}


def _set_system_config(db: Session, key: str, value: str):
    row = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    if row:
        row.value = value
    else:
        db.add(SystemConfig(key=key, value=value))
    db.commit()


@app.post("/admin/save-config")
def admin_save_config(
    request: Request,
    baidu_api_key: str = Form(""),
    baidu_secret_key: str = Form(""),
    deepseek_api_key: str = Form(""),
    deepseek_base_url: str = Form("https://api.deepseek.com"),
    db: Session = Depends(get_db),
):
    admin = _get_web_user(request, db)
    if not admin or not admin.is_admin:
        return RedirectResponse("/")
    _set_system_config(db, "baidu_api_key", baidu_api_key.strip())
    _set_system_config(db, "baidu_secret_key", baidu_secret_key.strip())
    _set_system_config(db, "deepseek_api_key", deepseek_api_key.strip())
    _set_system_config(db, "deepseek_base_url", deepseek_base_url.strip())
    return RedirectResponse("/admin", status_code=303)


@app.post("/admin/save-download-config")
def admin_save_download_config(
    request: Request,
    download_url: str = Form(""),
    download_desc: str = Form(""),
    db: Session = Depends(get_db),
):
    admin = _get_web_user(request, db)
    if not admin or not admin.is_admin:
        return RedirectResponse("/")
    _set_system_config(db, "client_download_url", download_url.strip())
    _set_system_config(db, "client_download_desc", download_desc.strip())
    return RedirectResponse("/admin", status_code=303)


@app.get("/download-client")
def download_client(request: Request, db: Session = Depends(get_db)):
    cfg = _get_system_config(db)
    url = cfg.get("client_download_url", "")
    if not url:
        return RedirectResponse("/", status_code=303)
    count = int(cfg.get("client_download_count", "0")) + 1
    _set_system_config(db, "client_download_count", str(count))
    return RedirectResponse(url, status_code=302)


@app.post("/admin/cleanup")
def admin_cleanup(
    request: Request,
    mode: str = Form(...),
    action: str = Form("dry"),
    keep_count: int = Form(100),
    days: int = Form(30),
    db: Session = Depends(get_db),
):
    admin = _get_web_user(request, db)
    if not admin or not admin.is_admin:
        return RedirectResponse("/")

    if mode == "count":
        total = db.query(UploadedFile).count()
        if total <= keep_count:
            return _render_admin(request, db, cleanup_error=f"当前只有 {total} 个文件，无需清理")
        cutoff = (
            db.query(UploadedFile)
            .order_by(desc(UploadedFile.uploaded_at))
            .offset(keep_count)
            .limit(1)
            .first()
        )
        if cutoff is None:
            return _render_admin(request, db, cleanup_error="无需清理")
        records = (
            db.query(UploadedFile)
            .filter(UploadedFile.uploaded_at <= cutoff.uploaded_at)
            .all()
        )
    elif mode == "age":
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        records = (
            db.query(UploadedFile)
            .filter(UploadedFile.uploaded_at < cutoff_date)
            .all()
        )
    else:
        return _render_admin(request, db, cleanup_error="无效的清理模式")

    deleted = len(records)
    freed = 0
    for r in records:
        try:
            if os.path.exists(r.file_path):
                freed += os.path.getsize(r.file_path)
        except OSError:
            pass

    if action == "dry":
        return _render_admin(request, db, cleanup_preview={"deleted": deleted, "freed_mb": freed / 1024 / 1024})

    for r in records:
        try:
            if os.path.exists(r.file_path):
                os.remove(r.file_path)
        except OSError:
            pass
        db.delete(r)
    db.commit()

    return _render_admin(request, db, cleanup_result={"deleted": deleted, "freed_mb": freed / 1024 / 1024})


def _render_admin(request: Request, db: Session, user_page: int = 1, **extra):
    file_count = db.query(UploadedFile).count()
    total_size = 0
    if file_count > 0:
        total_size = db.query(func.sum(UploadedFile.file_size)).scalar() or 0
    USER_PAGE_SIZE = 10
    users_data, total_users = _build_user_data(db, page=user_page, page_size=USER_PAGE_SIZE)
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "user": {"username": "admin", "is_admin": True},
        "users": users_data,
        "total_users": total_users,
        "user_page": user_page,
        "total_user_pages": max((total_users + USER_PAGE_SIZE - 1) // USER_PAGE_SIZE, 1),
        "file_count": file_count,
        "file_total_size_mb": round(total_size / 1024 / 1024, 1),
        "system_config": _get_system_config(db),
        **extra,
    })


def _render_admin_error(request: Request, db: Session, error: str):
    return _render_admin(request, db, error=error)
