"""管理员工具：创建/管理用户账号"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server.database import init_db, SessionLocal
from server.models import User
from server.auth import hash_password


def create_user(username: str, password: str):
    init_db()
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == username).first()
        if existing:
            print(f"用户 '{username}' 已存在")
            return
        user = User(username=username, password_hash=hash_password(password))
        db.add(user)
        db.commit()
        print(f"用户 '{username}' 创建成功")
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
        print(f"{'ID':<5} {'用户名':<20} {'创建时间'}")
        print("-" * 50)
        for u in users:
            print(f"{u.id:<5} {u.username:<20} {str(u.created_at)[:19]}")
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


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="扫描件同步系统 - 用户管理")
    sub = parser.add_subparsers(dest="cmd")

    c = sub.add_parser("create", help="创建用户")
    c.add_argument("username")
    c.add_argument("password")

    sub.add_parser("list", help="列出所有用户")

    d = sub.add_parser("delete", help="删除用户")
    d.add_argument("username")

    args = parser.parse_args()

    if args.cmd == "create":
        create_user(args.username, args.password)
    elif args.cmd == "list":
        list_users()
    elif args.cmd == "delete":
        delete_user(args.username)
    else:
        parser.print_help()
