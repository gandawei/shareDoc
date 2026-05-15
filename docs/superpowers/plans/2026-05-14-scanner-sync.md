# 扫描件同步系统 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建打印机扫描件自动重命名+同步系统：Windows 客户端监视文件夹→DeepSeek 命名→FastAPI 服务端存储→Web 页面下载

**Architecture:** 两个独立进程。服务端 FastAPI + SQLite + Jinja2 模板；客户端 Python watchdog + pdf2image + DeepSeek API，通过 JWT 认证上传文件

**Tech Stack:** Python 3.10+, FastAPI, SQLAlchemy, SQLite, watchdog, pdf2image, pytesseract, DeepSeek API, JWT, Jinja2, PyInstaller

---

## 前置准备

在开始前，确认以下系统依赖已安装：

- **Poppler**: 下载 [poppler for Windows](http://blog.alivate.com.au/poppler-windows/)，解压后将 `bin/` 目录加入 PATH
- **Tesseract OCR**: 下载安装 [Tesseract](https://github.com/UB-Mannheim/tesseract/wiki)，安装时勾选中文语言包

---

### Task 1: 项目骨架与依赖

**Files:**
- Create: `requirements.txt`
- Create: `client/__init__.py`
- Create: `server/__init__.py`
- Create: `server/routes/__init__.py`

- [ ] **Step 1: 创建 requirements.txt**

```bash
mkdir -p client server/server/routes server/templates server/static
```

- [ ] **Step 2: 写入 requirements.txt**

写入 `requirements.txt`：

```
# Server
fastapi>=0.100.0
uvicorn[standard]
sqlalchemy>=2.0.0
python-jose[cryptography]>=3.3.0
passlib[bcrypt]>=1.7.4
python-multipart>=0.0.6
jinja2>=3.1.0
python-dotenv>=1.0.0

# Client
watchdog>=3.0.0
pdf2image>=1.16.0
pytesseract>=0.3.0
Pillow>=10.0.0
requests>=2.31.0
python-dotenv>=1.0.0

# Build
pyinstaller>=6.0.0
```

- [ ] **Step 3: 创建空 __init__.py**

```bash
touch client/__init__.py server/__init__.py server/routes/__init__.py
```

- [ ] **Step 4: 安装依赖**

```bash
pip install -r requirements.txt
```

- [ ] **Step 5: Commit**

```bash
git add requirements.txt client/__init__.py server/__init__.py server/routes/__init__.py
git commit -m "chore: add project skeleton and dependencies"
```

---

### Task 2: 服务端配置与数据库

**Files:**
- Create: `server/config.py`
- Create: `server/database.py`

- [ ] **Step 1: 写 server/config.py**

```python
import os
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data.db")
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./uploads")
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))
```

- [ ] **Step 2: 写 server/database.py**

```python
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from .config import DATABASE_URL

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from .models import Base
    Base.metadata.create_all(bind=engine)
    os.makedirs("uploads", exist_ok=True)
```

- [ ] **Step 3：Commit**

```bash
git add server/config.py server/database.py
git commit -m "feat: add server config and database setup"
```

---

### Task 3: 数据模型

**Files:**
- Create: `server/models.py`

- [ ] **Step 1: 写 server/models.py**

```python
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    files = relationship("UploadedFile", back_populates="uploader")


class UploadedFile(Base):
    __tablename__ = "files"

    id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String(256), nullable=False)
    original_name = Column(String(256), nullable=False)
    file_size = Column(Integer, nullable=False)
    file_path = Column(String(512), nullable=False)
    uploaded_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    uploader_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    uploader = relationship("User", back_populates="files")
```

- [ ] **Step 2: Commit**

```bash
git add server/models.py
git commit -m "feat: add SQLAlchemy models for User and UploadedFile"
```

---

### Task 4: JWT 认证与密码工具

**Files:**
- Create: `server/auth.py`

- [ ] **Step 1: 写 server/auth.py**

```python
from datetime import datetime, timedelta, timezone
from jose import JWTError, jwt
from passlib.context import CryptContext
from .config import SECRET_KEY, ACCESS_TOKEN_EXPIRE_MINUTES

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(user_id: int, username: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": str(user_id), "username": username, "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None
```

- [ ] **Step 2: Commit**

```bash
git add server/auth.py
git commit -m "feat: add JWT and password hashing utilities"
```

---

### Task 5: 认证路由（注册/登录）

**Files:**
- Create: `server/routes/auth.py`

- [ ] **Step 1: 写 server/routes/auth.py**

```python
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User
from ..auth import hash_password, verify_password, create_access_token

router = APIRouter()


class RegisterRequest(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    password: str = Field(min_length=4, max_length=100)


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


@router.post("/register", response_model=TokenResponse)
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.username == body.username).first()
    if existing:
        raise HTTPException(status_code=409, detail="用户名已存在")

    user = User(
        username=body.username,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.username)
    return TokenResponse(access_token=token, username=user.username)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = create_access_token(user.id, user.username)
    return TokenResponse(access_token=token, username=user.username)
```

- [ ] **Step 2: Commit**

```bash
git add server/routes/auth.py
git commit -m "feat: add auth routes (register/login)"
```

---

### Task 6: 文件路由（上传/列表/下载）

**Files:**
- Create: `server/routes/files.py`

- [ ] **Step 1: 写 server/routes/files.py**

```python
import os
import uuid
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc
from ..database import get_db
from ..models import User, UploadedFile
from ..auth import decode_token
from ..config import UPLOAD_DIR

router = APIRouter()


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="未登录")
    payload = decode_token(auth_header[7:])
    if payload is None:
        raise HTTPException(status_code=401, detail="Token 无效或已过期")
    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if user is None:
        raise HTTPException(status_code=401, detail="用户不存在")
    return user


@router.post("/upload")
def upload_file(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename or not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="只支持 PDF 文件")

    content = file.file.read()
    file_size = len(content)

    unique_name = f"{uuid.uuid4().hex}.pdf"
    save_path = os.path.join(UPLOAD_DIR, unique_name)

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with open(save_path, "wb") as f:
        f.write(content)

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

    return {"id": record.id, "filename": record.filename, "file_size": record.file_size, "message": "上传成功"}


@router.get("/")
def list_files(
    request: Request,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    total = db.query(UploadedFile).count()
    files = (
        db.query(UploadedFile)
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
                "uploaded_at": f.uploaded_at.isoformat(),
                "uploader": f.uploader.username,
            }
            for f in files
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size if total else 0,
    }


@router.get("/{file_id}/download")
def download_file(
    file_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    record = db.query(UploadedFile).filter(UploadedFile.id == file_id).first()
    if record is None:
        raise HTTPException(status_code=404, detail="文件不存在")
    if not os.path.exists(record.file_path):
        raise HTTPException(status_code=404, detail="文件已被删除")

    return FileResponse(
        path=record.file_path,
        filename=record.filename,
        media_type="application/pdf",
    )
```

- [ ] **Step 2: Commit**

```bash
git add server/routes/files.py
git commit -m "feat: add file routes (upload/list/download)"
```

---

### Task 7: Web 模板与静态文件

**Files:**
- Create: `server/templates/base.html`
- Create: `server/templates/login.html`
- Create: `server/templates/list.html`
- Create: `server/static/style.css`

- [ ] **Step 1: 写 base.html**

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>扫描件同步系统</title>
    <link rel="stylesheet" href="/static/style.css">
</head>
<body>
    <header>
        <h1>扫描件同步系统</h1>
        <nav>
            {% if user %}
                <span>{{ user.username }}</span>
                <a href="/logout">退出</a>
            {% endif %}
        </nav>
    </header>
    <main>
        {% block content %}{% endblock %}
    </main>
</body>
</html>
```

- [ ] **Step 2: 写 login.html**

```html
{% extends "base.html" %}
{% block content %}
<div class="auth-container">
    <h2>登录</h2>
    <form method="post" action="/login">
        <label>用户名 <input type="text" name="username" required></label>
        <label>密码 <input type="password" name="password" required></label>
        <button type="submit">登录</button>
    </form>
    <p class="hint">没有账号？<a href="/register">注册</a></p>
    {% if error %}<p class="error">{{ error }}</p>{% endif %}
</div>
{% endblock %}
```

- [ ] **Step 3: 写 list.html**

```html
{% extends "base.html" %}
{% block content %}
<div class="file-list-container">
    <h2>文件列表</h2>
    <table>
        <thead>
            <tr>
                <th>文件名</th>
                <th>大小</th>
                <th>上传时间</th>
                <th>上传者</th>
                <th>操作</th>
            </tr>
        </thead>
        <tbody>
            {% for f in files %}
            <tr>
                <td>{{ f.filename }}</td>
                <td>{{ "%.1f"|format(f.file_size / 1024 / 1024) }} MB</td>
                <td>{{ f.uploaded_at[:19] }}</td>
                <td>{{ f.uploader_name }}</td>
                <td><a href="/api/files/{{ f.id }}/download" class="btn-download">下载</a></td>
            </tr>
            {% endfor %}
            {% if not files %}
            <tr><td colspan="5" class="empty">暂无文件</td></tr>
            {% endif %}
        </tbody>
    </table>

    <div class="pagination">
        {% if page > 1 %}<a href="/files?page={{ page - 1 }}">上一页</a>{% endif %}
        <span>第 {{ page }} / {{ total_pages }} 页（共 {{ total }} 个文件）</span>
        {% if page < total_pages %}<a href="/files?page={{ page + 1 }}">下一页</a>{% endif %}
    </div>
</div>
{% endblock %}
```

- [ ] **Step 4: 写 style.css**

```css
* { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: -apple-system, "Microsoft YaHei", sans-serif; background: #f5f5f5; color: #333; }
header { background: #1a73e8; color: #fff; padding: 16px 24px; display: flex; justify-content: space-between; align-items: center; }
header h1 { font-size: 20px; }
header nav a { color: #fff; margin-left: 16px; text-decoration: none; }
main { max-width: 960px; margin: 32px auto; padding: 0 16px; }
.auth-container { max-width: 360px; margin: 60px auto; background: #fff; padding: 32px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
.auth-container h2 { margin-bottom: 20px; }
.auth-container label { display: block; margin-bottom: 12px; }
.auth-container input { width: 100%; padding: 8px 12px; border: 1px solid #ddd; border-radius: 4px; margin-top: 4px; }
.auth-container button { width: 100%; padding: 10px; background: #1a73e8; color: #fff; border: none; border-radius: 4px; font-size: 16px; cursor: pointer; margin-top: 8px; }
.auth-container button:hover { background: #1557b0; }
.hint { margin-top: 12px; text-align: center; font-size: 14px; color: #666; }
.error { color: #d93025; margin-top: 12px; }
.file-list-container { background: #fff; padding: 24px; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
table { width: 100%; border-collapse: collapse; margin-top: 16px; }
th, td { padding: 12px 16px; text-align: left; border-bottom: 1px solid #eee; }
th { background: #fafafa; font-weight: 600; }
.empty { text-align: center; color: #999; padding: 40px; }
.btn-download { color: #1a73e8; text-decoration: none; }
.btn-download:hover { text-decoration: underline; }
.pagination { margin-top: 20px; text-align: center; display: flex; justify-content: center; align-items: center; gap: 16px; }
.pagination a { color: #1a73e8; text-decoration: none; }
```

- [ ] **Step 5: Commit**

```bash
git add server/templates/ server/static/
git commit -m "feat: add web templates and styles"
```

---

### Task 8: 服务端主入口

**Files:**
- Create: `server/main.py`
- Create: `server/.env`

- [ ] **Step 1: 写 server/main.py**

```python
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
```

- [ ] **Step 2: 写 server/.env**

```
SECRET_KEY=change-this-to-a-random-string
DATABASE_URL=sqlite:///./data.db
UPLOAD_DIR=./uploads
HOST=0.0.0.0
PORT=8000
```

- [ ] **Step 3: 验证服务端启动**

```bash
cd server && uvicorn main:app --host 0.0.0.0 --port 8000 &
sleep 3
curl http://localhost:8000/api/auth/register -X POST -H "Content-Type: application/json" -d '{"username":"test","password":"1234"}'
# 应返回 TokenResponse
```

- [ ] **Step 4: Commit**

```bash
git add server/main.py server/.env
git commit -m "feat: add server main entry point with web routes"
```

---

### Task 9: 客户端配置

**Files:**
- Create: `client/config.py`
- Create: `client/.env`

- [ ] **Step 1: 写 client/config.py**

```python
import os
from dotenv import load_dotenv

load_dotenv()


def _require(key: str) -> str:
    val = os.getenv(key, "").strip()
    if not val:
        raise RuntimeError(f"缺少配置项: {key}，请在 .env 文件中设置")
    return val


DEEPSEEK_API_KEY = _require("DEEPSEEK_API_KEY")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
FILE_SIZE_LIMIT_MB = int(os.getenv("FILE_SIZE_LIMIT_MB", "50"))
WATCH_FOLDER = _require("WATCH_FOLDER")
SERVER_URL = _require("SERVER_URL")
CLIENT_USERNAME = _require("CLIENT_USERNAME")
CLIENT_PASSWORD = _require("CLIENT_PASSWORD")

FILE_SIZE_LIMIT_BYTES = FILE_SIZE_LIMIT_MB * 1024 * 1024
SYNCED_DIR = os.path.join(WATCH_FOLDER, "已同步")
```

- [ ] **Step 2: 写 client/.env**

```
DEEPSEEK_API_KEY=sk-your-key-here
DEEPSEEK_BASE_URL=https://api.deepseek.com
FILE_SIZE_LIMIT_MB=50
WATCH_FOLDER=C:\Scans
SERVER_URL=http://192.168.1.100:8000
CLIENT_USERNAME=scanner
CLIENT_PASSWORD=your-password
```

- [ ] **Step 3: Commit**

```bash
git add client/config.py client/.env
git commit -m "feat: add client configuration"
```

---

### Task 10: PDF 处理（提取首页 + 自动旋转）

**Files:**
- Create: `client/pdf_processor.py`

- [ ] **Step 1: 写 client/pdf_processor.py**

```python
import logging
from PIL import Image
from pdf2image import convert_from_path
import pytesseract

logger = logging.getLogger(__name__)


def extract_first_page(pdf_path: str) -> Image.Image:
    """从 PDF 提取首页为 PIL Image。"""
    images = convert_from_path(pdf_path, first_page=1, last_page=1, dpi=200)
    if not images:
        raise RuntimeError(f"无法从 PDF 提取页面: {pdf_path}")
    return images[0]


def auto_rotate(image: Image.Image) -> Image.Image:
    """自动检测文字方向并旋转校正。
    
    对 0/90/180/270 四个角度分别 OCR，选择识别字数最多的角度。
    """
    best_angle = 0
    best_score = -1

    for angle in [0, 90, 180, 270]:
        rotated = image.rotate(angle, expand=True)
        try:
            data = pytesseract.image_to_data(rotated, output_type=pytesseract.Output.DICT, lang="chi_sim+eng")
        except Exception:
            data = pytesseract.image_to_data(rotated, output_type=pytesseract.Output.DICT, lang="eng")

        score = 0
        for i, conf in enumerate(data["conf"]):
            if conf != "-1" and int(conf) > 30:
                text = data["text"][i].strip()
                if text:
                    score += len(text)

        if score > best_score:
            best_score = score
            best_angle = angle

    logger.info(f"旋转校正: {best_angle}° (score={best_score})")
    return image.rotate(best_angle, expand=True)
```

- [ ] **Step 2: Commit**

```bash
git add client/pdf_processor.py
git commit -m "feat: add PDF first-page extraction and auto-rotate"
```

---

### Task 11: DeepSeek AI 命名

**Files:**
- Create: `client/ai_namer.py`

- [ ] **Step 1: 写 client/ai_namer.py**

```python
import base64
import logging
import re
from io import BytesIO
from PIL import Image
import requests

logger = logging.getLogger(__name__)

PROMPT = """请根据这张扫描件首页图片，提取文档主题作为文件名。
要求：
- 只返回文件名，不要包含扩展名
- 使用中文，10个字以内
- 不要包含标点符号和特殊字符（如 . , / \ : * ? " < > |）
- 如果无法识别内容，返回"未知文档"
- 只返回文件名本身，不要有任何其他文字"""


def get_topic_name(image: Image.Image, api_key: str, base_url: str) -> str:
    """通过 DeepSeek Vision API 获取文件主题名。"""
    buf = BytesIO()
    image.save(buf, format="PNG")
    img_base64 = base64.b64encode(buf.getvalue()).decode()

    try:
        resp = requests.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "deepseek-chat",
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": PROMPT},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_base64}"}},
                    ],
                }],
                "max_tokens": 50,
                "temperature": 0.1,
            },
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        name = data["choices"][0]["message"]["content"].strip()
    except Exception as e:
        logger.error(f"DeepSeek API 调用失败: {e}")
        raise

    name = re.sub(r"\.pdf$", "", name, flags=re.IGNORECASE)
    name = re.sub(r'[<>:"/\\|?*]', "", name)
    name = name.strip()

    return name if name else "未知文档"
```

- [ ] **Step 2: Commit**

```bash
git add client/ai_namer.py
git commit -m "feat: add DeepSeek AI topic naming for scanned PDFs"
```

---

### Task 12: 客户端上传器（JWT 认证 + 重试）

**Files:**
- Create: `client/uploader.py`

- [ ] **Step 1: 写 client/uploader.py**

```python
import logging
import time
import requests

logger = logging.getLogger(__name__)


class Uploader:
    def __init__(self, server_url: str, username: str, password: str):
        self.server_url = server_url.rstrip("/")
        self.username = username
        self.password = password
        self._token: str | None = None

    def _ensure_auth(self):
        if self._token:
            return
        resp = requests.post(
            f"{self.server_url}/api/auth/login",
            json={"username": self.username, "password": self.password},
            timeout=10,
        )
        resp.raise_for_status()
        self._token = resp.json()["access_token"]
        logger.info("已登录服务端")

    def upload(self, filepath: str, filename: str, max_retries: int = 3) -> bool:
        """上传文件到服务端，返回是否成功。支持指数退避重试。"""
        self._ensure_auth()

        for attempt in range(max_retries):
            try:
                with open(filepath, "rb") as f:
                    resp = requests.post(
                        f"{self.server_url}/api/files/upload",
                        files={"file": (filename, f, "application/pdf")},
                        headers={"Authorization": f"Bearer {self._token}"},
                        timeout=60,
                    )
                if resp.status_code == 401:
                    self._token = None
                    self._ensure_auth()
                    continue
                if resp.status_code == 200:
                    logger.info(f"上传成功: {filename}")
                    return True
                logger.warning(f"上传失败 ({resp.status_code}): {resp.text}")
            except Exception as e:
                logger.warning(f"上传异常 (尝试 {attempt + 1}/{max_retries}): {e}")

            if attempt < max_retries - 1:
                wait = 2 ** attempt
                time.sleep(wait)

        return False
```

- [ ] **Step 2: Commit**

```bash
git add client/uploader.py
git commit -m "feat: add client uploader with JWT auth and retry"
```

---

### Task 13: 文件夹监视器

**Files:**
- Create: `client/watcher.py`

- [ ] **Step 1: 写 client/watcher.py**

```python
import logging
import os
import time
from datetime import datetime
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from . import config
from .pdf_processor import extract_first_page, auto_rotate
from .ai_namer import get_topic_name
from .uploader import Uploader

logger = logging.getLogger(__name__)


class ScanHandler(FileSystemEventHandler):
    def __init__(self, uploader: Uploader):
        self.uploader = uploader
        self._processing: set[str] = set()

    def on_created(self, event):
        if event.is_directory:
            return
        filepath = event.src_path
        if not filepath.lower().endswith(".pdf"):
            return
        if filepath in self._processing:
            return

        self._processing.add(filepath)
        try:
            self._handle(filepath)
        except Exception:
            logger.exception(f"处理文件失败: {filepath}")
        finally:
            self._processing.discard(filepath)

    def _wait_stable(self, filepath: str, timeout: float = 30) -> bool:
        """等待文件写入完成（大小不再变化）。"""
        start = time.time()
        last_size = -1
        while time.time() - start < timeout:
            try:
                size = os.path.getsize(filepath)
                if size == last_size and size > 0:
                    return True
                last_size = size
            except OSError:
                pass
            time.sleep(1)
        return False

    def _handle(self, filepath: str):
        logger.info(f"检测到新文件: {filepath}")

        # 1. 等待写入完成
        if not self._wait_stable(filepath):
            logger.error(f"文件写入超时: {filepath}")
            return

        file_size = os.path.getsize(filepath)

        # 2. 提取首页 + 旋转校正
        try:
            image = extract_first_page(filepath)
            image = auto_rotate(image)
        except Exception as e:
            logger.error(f"PDF 首页提取失败: {e}")
            return

        # 3. AI 命名
        try:
            topic = get_topic_name(image, config.DEEPSEEK_API_KEY, config.DEEPSEEK_BASE_URL)
        except Exception:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            topic = f"扫描件_{ts}"
            logger.warning(f"DeepSeek 命名失败，使用默认名: {topic}")

        # 4. 清理文件名
        safe_topic = "".join(c for c in topic if c not in r'<>:"/\|?*').strip()
        if not safe_topic:
            safe_topic = "未知文档"

        # 5. 重命名
        dir_name = os.path.dirname(filepath)
        new_name = f"{safe_topic}.pdf"
        new_path = os.path.join(dir_name, new_name)

        # 处理同名文件
        counter = 1
        while os.path.exists(new_path):
            new_name = f"{safe_topic}_{counter}.pdf"
            new_path = os.path.join(dir_name, new_name)
            counter += 1

        os.rename(filepath, new_path)
        logger.info(f"已重命名: {os.path.basename(filepath)} → {new_name}")

        # 6. 大小检查
        final_size = os.path.getsize(new_path)
        if final_size > config.FILE_SIZE_LIMIT_BYTES:
            logger.info(f"文件超过大小限制 ({final_size / 1024 / 1024:.1f}MB > {config.FILE_SIZE_LIMIT_MB}MB)，跳过同步")
            return

        # 7. 上传
        success = self.uploader.upload(new_path, new_name)

        # 8. 移动到已同步
        if success:
            os.makedirs(config.SYNCED_DIR, exist_ok=True)
            synced_path = os.path.join(config.SYNCED_DIR, new_name)
            counter = 1
            while os.path.exists(synced_path):
                base, ext = os.path.splitext(new_name)
                synced_path = os.path.join(config.SYNCED_DIR, f"{base}_{counter}{ext}")
                counter += 1
            os.rename(new_path, synced_path)
            logger.info(f"已移动到: {synced_path}")


def start_watching():
    os.makedirs(config.WATCH_FOLDER, exist_ok=True)
    os.makedirs(config.SYNCED_DIR, exist_ok=True)

    uploader = Uploader(config.SERVER_URL, config.CLIENT_USERNAME, config.CLIENT_PASSWORD)
    handler = ScanHandler(uploader)
    observer = Observer()
    observer.schedule(handler, config.WATCH_FOLDER, recursive=False)
    observer.start()
    logger.info(f"开始监视: {config.WATCH_FOLDER}")
    return observer
```

- [ ] **Step 2: Commit**

```bash
git add client/watcher.py
git commit -m "feat: add folder watcher with full processing pipeline"
```

---

### Task 14: 客户端主入口

**Files:**
- Create: `client/main.py`

- [ ] **Step 1: 写 client/main.py**

```python
import logging
import signal
import sys
from .watcher import start_watching

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("scanner_sync.log", encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)


def main():
    logger.info("扫描件同步客户端启动")

    try:
        observer = start_watching()
    except RuntimeError as e:
        logger.error(f"启动失败: {e}")
        sys.exit(1)

    def shutdown(sig, frame):
        logger.info("正在退出...")
        observer.stop()
        observer.join()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    try:
        observer.join()
    except KeyboardInterrupt:
        shutdown(None, None)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 验证客户端可启动（Ctrl+C 退出）**

```bash
cd client && python main.py
# 应看到: [INFO] 扫描件同步客户端启动
# 应看到: [INFO] 开始监视: C:\Scans
# 按 Ctrl+C 退出
```

- [ ] **Step 3: Commit**

```bash
git add client/main.py
git commit -m "feat: add client main entry point"
```

---

### Task 15: PyInstaller 打包

**Files:**
- Create: `build_client.spec`

- [ ] **Step 1: 写 build_client.spec**

```python
# -*- mode: python ; coding: utf-8 -*-
a = Analysis(
    ["client/main.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[
        "pdf2image",
        "pytesseract",
        "PIL",
        "watchdog",
        "requests",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="扫描件同步客户端",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
```

- [ ] **Step 2: 运行打包**

```bash
pyinstaller build_client.spec
# 输出在 dist/扫描件同步客户端.exe
```

- [ ] **Step 3: Commit**

```bash
git add build_client.spec
git commit -m "feat: add PyInstaller build spec"
```

---

## 运行说明

### 服务端

```bash
cd server
# 编辑 .env，设置 SECRET_KEY
uvicorn main:app --host 0.0.0.0 --port 8000
```

首次启动会自动创建 `data.db` 和 `uploads/` 目录。访问 `http://<服务器IP>:8000` 注册账号。

### 客户端

```bash
cd client
# 编辑 .env，设置 WATCH_FOLDER, SERVER_URL, DEEPSEEK_API_KEY 等
python main.py
```

客户端需要先在同一服务端注册一个账号（如 `scanner`），配置中填入用户名密码。

### 系统依赖（客户端 Windows）

| 依赖 | 下载 |
|------|------|
| Poppler | [poppler-windows](http://blog.alivate.com.au/poppler-windows/) — 解压后将 `bin/` 加入 PATH |
| Tesseract OCR | [UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki) — 安装时勾选中文语言包 |
