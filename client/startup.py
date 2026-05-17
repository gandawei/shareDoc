import logging
import os
import sys
import winreg

logger = logging.getLogger(__name__)

REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_NAME = "ShareDocScanner"


def _env_path():
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), ".env")
    else:
        return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


def is_enabled_in_registry():
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_READ)
        try:
            value, _ = winreg.QueryValueEx(key, REG_NAME)
            return True
        except FileNotFoundError:
            return False
        finally:
            winreg.CloseKey(key)
    except OSError:
        return False


def pick_watch_folder():
    """弹出文件夹选择窗口，返回用户选择的路径；取消返回 None。"""
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)

    folder = filedialog.askdirectory(title="请选择扫描件监视文件夹")
    root.destroy()

    if not folder:
        return None

    env = _env_path()
    if os.path.exists(env):
        with open(env, "r", encoding="utf-8") as f:
            lines = f.readlines()
    else:
        lines = []

    found = False
    for i, line in enumerate(lines):
        if line.strip().startswith("WATCH_FOLDER"):
            lines[i] = f"WATCH_FOLDER={folder}\n"
            found = True
            break

    if not found:
        lines.append("\n# 文件监视\n")
        lines.append(f"WATCH_FOLDER={folder}\n")

    with open(env, "w", encoding="utf-8") as f:
        f.writelines(lines)

    logger.info(f"已设置监视文件夹: {folder}")
    return folder


def _write_env_kv(key: str, value: str):
    env = _env_path()
    if os.path.exists(env):
        with open(env, "r", encoding="utf-8") as f:
            lines = f.readlines()
    else:
        lines = []

    found = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(f"{key}="):
            lines[i] = f"{key}={value}\n"
            found = True
            break

    if not found:
        lines.append(f"{key}={value}\n")

    with open(env, "w", encoding="utf-8") as f:
        f.writelines(lines)


def verify_credentials(server_url: str, username: str, password: str) -> bool:
    """向服务端验证用户名密码，返回 True/False。"""
    import requests
    try:
        resp = requests.post(
            f"{server_url.rstrip('/')}/api/auth/login",
            json={"username": username, "password": password},
            timeout=10,
        )
        return resp.status_code == 200
    except Exception:
        return False


def prompt_credentials(server_url: str) -> bool:
    """命令行提示输入用户名密码，验证通过后保存到 .env 并更新内存配置。"""
    print("\n" + "=" * 45)
    print("  请输入服务端登录凭证")
    print("=" * 45)
    username = input("用户名: ").strip()
    password = input("密  码: ").strip()

    if not username or not password:
        print("用户名或密码不能为空！")
        return False

    if not verify_credentials(server_url, username, password):
        print("登录失败，用户名或密码错误！")
        return False

    _write_env_kv("CLIENT_USERNAME", username)
    _write_env_kv("CLIENT_PASSWORD", password)

    from . import config
    config.CLIENT_USERNAME = username
    config.CLIENT_PASSWORD = password

    print("登录成功！\n")
    return True


def enable_auto_start():
    if not getattr(sys, "frozen", False):
        logger.info("开发模式，跳过开机自启设置")
        return

    exe_path = sys.executable

    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH, 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, REG_NAME, 0, winreg.REG_SZ, exe_path)
        winreg.CloseKey(key)

        env = _env_path()
        if os.path.exists(env):
            with open(env, "r", encoding="utf-8") as f:
                lines = f.readlines()
        else:
            lines = []

        found = False
        for i, line in enumerate(lines):
            if line.strip().startswith("AUTO_START_ENABLED"):
                lines[i] = "AUTO_START_ENABLED=true\n"
                found = True
                break

        if not found:
            lines.append("\n# 开机自启（程序自动设置）\n")
            lines.append("AUTO_START_ENABLED=true\n")

        with open(env, "w", encoding="utf-8") as f:
            f.writelines(lines)

        logger.info("已设置为开机自启")
    except OSError as e:
        logger.warning(f"设置开机自启失败: {e}")
