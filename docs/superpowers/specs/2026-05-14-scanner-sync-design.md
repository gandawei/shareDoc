# 扫描件同步系统 — 设计文档

## 概述

打印机扫描件自动重命名 + 同步系统。由三部分组成：Windows 客户端监视程序、FastAPI 服务端、Web 下载页面。

## 架构

```
打印机 → 监视文件夹 → 客户端(watchdog) → FastAPI 服务端 → SQLite
              ↓              ↓                  ↓
         PDF首页提取      DeepSeek命名       Web文件列表
         自动旋转校正      大小阈值过滤       用户下载
```

## 组件

### 1. 客户端监视程序

**触发：** `watchdog` 监听文件夹新增 PDF 事件

**处理流程：**
1. 检测到新 PDF → 等待文件写入完成（文件大小不再变化，超时 30s）
2. 提取首页为图片 (`pdf2image`)
3. 自动检测文字方向并旋转校正（Pillow + pytesseract / 直接尝试四个方向做 OCR 选置信度最高的）
4. 将首页图片发送给 DeepSeek Vision API，prompt 要求返回简洁文件主题名（中文，10 字以内）
5. 用返回的主题名重命名 PDF（处理特殊字符，同名追加序号）
6. 检查文件大小是否超过阈值（默认 50MB，.env 可配），超过则跳过同步
7. 上传至 FastAPI 服务端（multipart POST + JWT Bearer）
8. 上传成功 → 移动到 `已同步/` 子文件夹；失败 → 记录日志，保留原文件

**依赖：** watchdog, pdf2image, pytesseract, Pillow, requests, python-dotenv

**打包：** PyInstaller → 单个 Windows exe

### 2. FastAPI 服务端

**认证：** JWT，用户注册/登录

**API 端点：**
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /api/auth/register | 注册 |
| POST | /api/auth/login | 登录，返回 JWT |
| POST | /api/files/upload | 上传文件（需认证） |
| GET  | /api/files | 文件列表（分页，需认证） |
| GET  | /api/files/{id}/download | 下载文件（需认证） |

**数据模型（SQLite + SQLAlchemy）：**

```python
# users 表
id, username, password_hash, created_at

# files 表
id, filename, original_name, file_size, file_path, uploaded_at, uploader_id
```

**Web 页面：**
- 登录/注册页
- 文件列表页：表格展示（文件名、大小、上传时间），点击下载，分页
- 使用 Jinja2 模板渲染，简单的 HTML + CSS（无前端框架依赖）

**文件存储：** 服务端本地 `uploads/` 目录，SQLite 只存元数据和路径引用

### 3. 配置文件

`.env` 文件（客户端和服务端各一份）：

```
# 通用
DEEPSEEK_API_KEY=sk-xxx
DEEPSEEK_BASE_URL=https://api.deepseek.com
FILE_SIZE_LIMIT_MB=50

# 客户端
WATCH_FOLDER=C:\Scans
SERVER_URL=http://192.168.1.100:8000
CLIENT_USERNAME=scanner
CLIENT_PASSWORD=xxx

# 服务端
HOST=0.0.0.0
PORT=8000
SECRET_KEY=xxx
UPLOAD_DIR=./uploads
```

## 错误处理

- DeepSeek API 失败 → 使用原文件名 + 时间戳作为新文件名
- 网络上传失败 → 重试 3 次，指数退避；全部失败则记录日志，跳过
- 文件写入未完成 → 大小稳定检测，最长等待 30s
- 磁盘空间不足 → 上传时检查，返回 507

## 技术栈

| 层 | 选型 |
|----|------|
| 文件监视 | Python + watchdog |
| PDF 处理 | pdf2image + poppler |
| OCR/旋转 | pytesseract + Tesseract OCR |
| AI 命名 | DeepSeek API (deepseek-chat vision) |
| 服务端框架 | FastAPI |
| 数据库 | SQLite + SQLAlchemy |
| 认证 | JWT (python-jose + passlib) |
| 模板 | Jinja2 |
| 打包 | PyInstaller |

## 目录结构

```
shareDoc/
├── client/              # 客户端监视程序
│   ├── main.py
│   ├── watcher.py        # watchdog 监听
│   ├── pdf_processor.py  # PDF 提取 + 旋转
│   ├── ai_namer.py       # DeepSeek 命名
│   ├── uploader.py       # 上传至服务端
│   ├── config.py
│   └── .env
├── server/              # FastAPI 服务端
│   ├── main.py
│   ├── models.py         # SQLAlchemy models
│   ├── auth.py           # JWT 认证
│   ├── routes/
│   │   ├── auth.py
│   │   └── files.py
│   ├── templates/
│   │   ├── base.html
│   │   ├── login.html
│   │   └── list.html
│   ├── static/
│   │   └── style.css
│   └── .env
└── requirements.txt
```
