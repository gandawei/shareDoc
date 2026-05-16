# Windows 服务器部署指南

## 一、准备工作

### 1. 检查 Python 是否安装

在服务器上打开 PowerShell 或 CMD，输入：

```
python --version
```

如果未安装，下载 Python 3.11+：
- 官网：https://www.python.org/downloads/
- 安装时**勾选** "Add Python to PATH"

---

## 二、复制项目到服务器

### 1. 在服务器桌面创建项目文件夹

```
mkdir C:\Users\Administrator\Desktop\shareDoc
```

### 2. 复制以下文件和文件夹到 `C:\Users\Administrator\Desktop\shareDoc`

只需要复制服务端相关文件，不需要客户端和构建文件：

```
shareDoc\
├── server\
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── models.py
│   ├── auth.py
│   ├── crypto_utils.py
│   ├── manage.py
│   ├── requirements.txt
│   ├── .env（见下一步）
│   ├── static\
│   │   └── style.css
│   ├── templates\
│   │   ├── base.html
│   │   ├── login.html
│   │   ├── login_form.html
│   │   ├── list.html
│   │   ├── admin.html
│   │   └── change_password.html
│   └── routes\
│       ├── __init__.py
│       ├── auth.py
│       ├── files.py
│       └── client_routes.py
├── deploy\
│   ├── start.bat
│   └── install-service.ps1
```

> 最简单的方式：整个 `shareDoc` 文件夹打包成 zip，拷贝到服务器桌面解压。

---

## 三、配置环境变量

### 1. 生成两个随机密钥

在服务器上打开 PowerShell，执行：

```powershell
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32)); print('ENCRYPTION_KEY=' + secrets.token_hex(32))"
```

会输出两行，例如：
```
SECRET_KEY=a1b2c3d4e5f6...（64个字符）
ENCRYPTION_KEY=7890abcd...（64个字符）
```

### 2. 创建 server\.env 文件

在 `C:\Users\Administrator\Desktop\shareDoc\server\` 下创建 `.env` 文件，内容如下：

```
SECRET_KEY=把上面生成的SECRET_KEY粘贴到这里
ENCRYPTION_KEY=把上面生成的ENCRYPTION_KEY粘贴到这里
DATABASE_URL=sqlite:///./data.db
UPLOAD_DIR=./uploads
HOST=0.0.0.0
PORT=8002
ACCESS_TOKEN_EXPIRE_MINUTES=10080
```

---

## 四、启动方式（二选一）

### 方式A：简易启动（适合测试）

1. 双击 `deploy\start.bat`
2. 脚本会自动完成以下步骤（全程无需手动干预）：
   - 检查 `server\.env` 配置文件
   - 自动创建 Python 虚拟环境（首次运行时）
   - 安装服务端依赖到虚拟环境
   - 启动 uvicorn 服务
3. 浏览器访问 `http://localhost:8002`
4. **缺点**：关闭命令窗口后服务会停止

---

### 方式B：安装为 Windows 服务（推荐）

> 服务会随系统自动启动，崩溃自动重启，无需登录桌面。

#### 步骤1：以管理员身份打开 PowerShell

右键 Windows 开始菜单 → "终端(管理员)" 或 "Windows PowerShell(管理员)"

#### 步骤2：进入项目目录

```powershell
cd C:\Users\Administrator\Desktop\shareDoc
```

#### 步骤3：允许脚本执行

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

#### 步骤4：运行安装脚本

```powershell
.\deploy\install-service.ps1
```

脚本会自动完成：
- 下载 NSSM（服务管理工具）
- 创建 Python 虚拟环境（首次运行时）
- 安装 Python 依赖到虚拟环境
- 注册 Windows 服务
- 启动服务

#### 步骤5：验证

浏览器访问 `http://localhost:8002`，看到登录页面即表示成功。

---

## 五、服务管理命令

以管理员身份打开 CMD 或 PowerShell：

| 操作 | 命令 |
|------|------|
| 停止服务 | `nssm stop ShareDocServer` |
| 启动服务 | `nssm start ShareDocServer` |
| 重启服务 | `nssm restart ShareDocServer` |
| 查看状态 | `nssm status ShareDocServer` |
| 卸载服务 | `nssm stop ShareDocServer` 然后 `nssm remove ShareDocServer confirm` |

也可以通过 Windows 服务管理器查看：
1. 按 `Win + R`，输入 `services.msc`
2. 找到 "ShareDocServer"

---

## 六、开放端口（如需要外网访问）

### Windows 防火墙放行 8002 端口

以管理员身份打开 CMD：

```
netsh advfirewall firewall add rule name="ShareDoc" dir=in action=allow protocol=tcp localport=8002
```

> 如果使用云服务器（阿里云/腾讯云等），还需要在云控制台的安全组中放行 8002 端口。

---

## 七、首次登录

1. 浏览器打开 `http://服务器IP:8002`
2. 使用管理员账号登录（账号在数据库中，可通过 `python server/manage.py create-admin` 创建）
3. 进入后台配置百度 OCR / DeepSeek API 等
