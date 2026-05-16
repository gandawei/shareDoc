# ShareDoc - PDF 扫描件自动同步处理系统

自动监视文件夹，对扫描件 PDF 进行 OCR 识别 → AI 重命名 → 旋转校正 → 上传至服务端。管理员可通过 Web 后台管理用户、配置文件、清理旧文件。

## 架构

```
┌── 客户端 (client/) ──────┐         ┌── 服务端 (server/) ──────┐
│  watchdog → PDF 处理      │  HTTP   │  FastAPI + SQLite         │
│  Baidu OCR / DeepSeek    │ ◄─────► │  Jinja2 模板 + 管理后台   │
│  上传 → 服务端             │  JWT    │  用户管理 / API 配额       │
└─────────────────────────┘         └──────────────────────────┘
```

## 快速开始

### 服务端

```bash
# 1. 安装依赖
pip install -r server/requirements.txt

# 2. 配置
cp server/.env.example server/.env
# 编辑 server/.env，设置 SECRET_KEY 和 ENCRYPTION_KEY

# 3. 初始化数据库 & 创建管理员
python server/manage.py create admin <密码>

# 4. 启动
python run_server.py
# 访问 http://localhost:8002
```

### 客户端

```bash
pip install -r requirements.txt

# 配置 client/.env
cp server/.env.example client/.env  # 然后修改
# WATCH_FOLDER=D:\扫描件
# SERVER_URL=http://your-server:8002
# CLIENT_USERNAME=<用户名>
# CLIENT_PASSWORD=<密码>
# ENCRYPTION_KEY=<与服务端一致>

python run.py
```

### Windows 服务部署

```powershell
# 管理员 PowerShell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\deploy\install-service.ps1
```

详细步骤见 [deploy/README.md](deploy/README.md)。

## 功能

- **PDF 自动处理** — OCR 识别 → DeepSeek AI 重命名 → 旋转校正
- **上传同步** — 处理后自动上传至服务端
- **API 密钥加密传输** — 百度 OCR / DeepSeek 密钥由管理员服务端配置，客户端加密拉取
- **配额管理** — 按用户限制每日 API 调用次数和上传数量
- **账号时效** — 支持到期日期，到期自动禁用
- **自动清理** — 管理员按数量/按时间清理服务端文件
- **暴力破解保护** — 5 次失败锁定 15 分钟
- **免登录 7 天** — JWT Token 有效期 7 天

## 技术栈

| 层级 | 技术 |
|------|------|
| 服务端框架 | FastAPI + Uvicorn |
| 数据库 | SQLAlchemy + SQLite |
| 认证 | JWT (python-jose) + bcrypt |
| 模板引擎 | Jinja2 |
| PDF 处理 | PyMuPDF + Pillow + OpenCV |
| OCR | 百度 OCR API |
| AI 重命名 | DeepSeek API |
| 文件监视 | watchdog |

## 项目结构

```
shareDoc/
├── client/                 # 客户端
│   ├── main.py             # 入口
│   ├── watcher.py          # 文件夹监视 + 处理流程
│   ├── pdf_processor.py    # PDF 旋转校正
│   ├── baidu_ocr.py        # 百度 OCR 调用
│   ├── ai_namer.py         # DeepSeek AI 重命名
│   ├── server_config.py    # 服务端配置拉取
│   ├── crypto_utils.py     # 解密（客户端侧）
│   └── config.py           # 配置读取
├── server/                 # 服务端
│   ├── main.py             # FastAPI 入口 + 页面路由
│   ├── routes/             # API 路由
│   │   ├── auth.py         # 登录认证
│   │   ├── files.py        # 文件上传/下载/预览
│   │   └── client_routes.py# 客户端配置接口
│   ├── models.py           # 数据模型
│   ├── database.py         # 数据库连接
│   ├── auth.py             # 密码/JWT 工具
│   ├── crypto_utils.py     # 加密（服务端侧）
│   ├── manage.py           # 命令行用户管理
│   ├── templates/          # Jinja2 模板
│   └── static/             # CSS 静态资源
├── deploy/                 # 部署脚本
│   ├── start.bat           # 一键启动
│   ├── install-service.ps1 # Windows 服务安装
│   └── README.md           # 详细部署指南
├── run.py                  # 客户端启动入口
├── run_server.py           # 服务端启动入口
└── requirements.txt        # Python 依赖
```
