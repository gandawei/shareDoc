"""管理员工具：创建/管理用户账号"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server.database import init_db, SessionLocal
from server.models import User
from server.auth import hash_password


def create_user(username: str, password: str, admin: bool = False):
    init_db()
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == username).first()
        if existing:
            print(f"用户 '{username}' 已存在")
            return
        # 第一个用户自动设为管理员
        is_first = db.query(User).count() == 0
        user = User(
            username=username,
            password_hash=hash_password(password),
            is_admin=admin or is_first,
        )
        db.add(user)
        db.commit()
        role = "管理员" if user.is_admin else "普通用户"
        print(f"{role} '{username}' 创建成功")
    finally:
        db.close()


def list_users():
    init_db()
    db = SessionLocal()
    try:
        users = db.query(User).all()
        if not users:
            print("暂无用户")
            return
        print(f"{'ID':<5} {'用户名':<20} {'角色':<10} {'创建时间'}")
        print("-" * 65)
        for u in users:
            role = "管理员" if u.is_admin else "普通用户"
            print(f"{u.id:<5} {u.username:<20} {role:<10} {str(u.created_at)[:19]}")
    finally:
        db.close()


def delete_user(username: str):
    init_db()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        if not user:
            print(f"用户 '{username}' 不存在")
            return
        db.delete(user)
        db.commit()
        print(f"用户 '{username}' 已删除")
    finally:
        db.close()


def promote_user(username: str):
    init_db()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        if not user:
            print(f"用户 '{username}' 不存在")
            return
        user.is_admin = True
        db.commit()
        print(f"用户 '{username}' 已提升为管理员")
    finally:
        db.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="扫描件同步系统 - 用户管理")
    sub = parser.add_subparsers(dest="cmd")

    c = sub.add_parser("create", help="创建用户")
    c.add_argument("username")
    c.add_argument("password")
    c.add_argument("--admin", action="store_true", help="设为管理员")

    sub.add_parser("list", help="列出所有用户")

    d = sub.add_parser("delete", help="删除用户")
    d.add_argument("username")

    p = sub.add_parser("promote", help="提升用户为管理员")
    p.add_argument("username")

    args = parser.parse_args()

    if args.cmd == "create":
        create_user(args.username, args.password, args.admin)
    elif args.cmd == "list":
        list_users()
    elif args.cmd == "delete":
        delete_user(args.username)
    elif args.cmd == "promote":
        promote_user(args.username)
    else:
        parser.print_help()
