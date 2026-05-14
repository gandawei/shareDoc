from fastapi import FastAPI, Request, Form, Depends
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import desc
from .database import init_db, get_db
from .models import User, UploadedFile
from .auth import hash_password, verify_password, create_access_token, decode_token
from .routes.auth import router as auth_router
from .routes.files import router as files_router

app = FastAPI(title="扫描件同步系统")

app.mount("/static", StaticFiles(directory="server/static"), name="static")
templates = Jinja2Templates(directory="server/templates")

app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
app.include_router(files_router, prefix="/api/files", tags=["files"])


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


@app.get("/register")
def register_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "user": None, "is_register": True})


@app.post("/register")
def register_post(request: Request, username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.username == username).first()
    if existing:
        return templates.TemplateResponse("login.html", {"request": request, "user": None, "is_register": True, "error": "用户名已存在"})
    user = User(username=username, password_hash=hash_password(password))
    db.add(user)
    db.commit()
    token = create_access_token(user.id, user.username)
    resp = RedirectResponse("/files", status_code=303)
    resp.set_cookie("token", token, httponly=True, max_age=86400)
    return resp


@app.post("/login")
def login_post(request: Request, username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == username).first()
    if not user or not verify_password(password, user.password_hash):
        return templates.TemplateResponse("login.html", {"request": request, "user": None, "error": "用户名或密码错误"})
    token = create_access_token(user.id, user.username)
    resp = RedirectResponse("/files", status_code=303)
    resp.set_cookie("token", token, httponly=True, max_age=86400)
    return resp


@app.get("/logout")
def logout():
    resp = RedirectResponse("/")
    resp.delete_cookie("token")
    return resp


@app.get("/files")
def files_page(request: Request, page: int = 1, db: Session = Depends(get_db)):
    user = _get_web_user(request, db)
    if not user:
        return RedirectResponse("/")

    page_size = 20
    total = db.query(UploadedFile).count()
    records = (
        db.query(UploadedFile)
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
            "uploaded_at": str(f.uploaded_at),
            "uploader_name": f.uploader.username,
        }
        for f in records
    ]

    return templates.TemplateResponse("list.html", {
        "request": request,
        "user": {"username": user.username},
        "files": files_data,
        "page": page,
        "total": total,
        "total_pages": max((total + page_size - 1) // page_size, 1),
    })
