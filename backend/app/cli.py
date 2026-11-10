"""Admin CLI (§B10). Run from backend/:

    python -m app.cli create-admin --email a@b.c --username admin --display-name "Quản trị"
    python -m app.cli set-password --login admin
    python -m app.cli reseed-content
    python -m app.cli content-stats [--data-dir DIR]
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from sqlalchemy import select

from app.config import Settings
from app.content import stats
from app.content.validation import validate_map
from app.db import Database
from app.models import Base, User
from app.security import hash_password
from app.seed import SeedError, load_data_dir
from app.services.content import load_map
from app.services.content_admin import apply_data_dir
from app.services.users import set_password


def _read_password(confirm: bool = True) -> str:
    password = getpass.getpass("Mật khẩu: ")
    if confirm and getpass.getpass("Nhập lại mật khẩu: ") != password:
        raise SystemExit("Hai mật khẩu không khớp.")
    if not 8 <= len(password) <= 128 or not any(c.isalpha() for c in password) or not any(
        c.isdigit() for c in password
    ):
        raise SystemExit("Mật khẩu cần 8–128 ký tự, gồm chữ và số.")
    return password


def cmd_create_admin(db: Database, args, _settings) -> int:
    email, username = args.email.strip().lower(), args.username.strip().lower()
    with db.SessionLocal() as session:
        if session.scalar(select(User).where((User.email == email) | (User.username == username))):
            print("Email hoặc tên đăng nhập đã tồn tại.")
            return 1
        session.add(
            User(
                email=email,
                username=username,
                display_name=args.display_name.strip()[:50],
                password_hash=hash_password(_read_password()),
                role="admin",
                is_active=True,
            )
        )
        session.commit()
    print(f"Đã tạo quản trị viên {username}.")
    return 0


def cmd_set_password(db: Database, args, _settings) -> int:
    login = args.login.strip().lower()
    with db.SessionLocal() as session:
        column = User.email if "@" in login else User.username
        user = session.scalar(select(User).where(column == login))
        if user is None:
            print("Không tìm thấy người dùng.")
            return 1
        set_password(session, user, _read_password())
    print("Đã đổi mật khẩu; các phiên đăng nhập cũ bị vô hiệu.")
    return 0


def cmd_reseed(db: Database, _args, settings) -> int:
    map_geo = load_map(settings.DATA_DIR)
    errors = [i for i in validate_map(map_geo) if i.level == "error"]
    if errors:
        for i in errors:
            print(f"ERROR {i.path}: {i.message}")
        return 1
    try:
        data = load_data_dir(settings.DATA_DIR, map_geo)
    except SeedError as exc:
        print(exc)
        return 1
    with db.SessionLocal() as session:
        counts = apply_data_dir(session, data)
    for key in ("created", "updated", "deleted"):
        print(f"{key}: " + ", ".join(f"{k}={v}" for k, v in counts[key].items()))
    return 0


def cmd_content_stats(args, settings) -> int:
    """Counts per chapter and the events whose sources break the rules; read-only, never opens the DB."""
    data_dir = args.data_dir or settings.DATA_DIR
    files, issues = stats.collect(data_dir)
    for line in stats.format_report(files, issues):
        print(line)
    return 1 if any(i.level == "error" for i in issues) else 0


def main(argv=None, settings: Settings | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-admin", help="tạo tài khoản quản trị")
    p.add_argument("--email", required=True)
    p.add_argument("--username", required=True)
    p.add_argument("--display-name", required=True)
    p = sub.add_parser("set-password", help="đổi mật khẩu (tăng token_version)")
    p.add_argument("--login", required=True)
    sub.add_parser("reseed-content", help="áp dụng lại nội dung từ /data (giữ tiến độ người chơi)")
    p = sub.add_parser("content-stats", help="thống kê nội dung /data và liệt kê sự kiện thiếu nguồn (không đụng CSDL)")
    p.add_argument("--data-dir", type=Path, default=None, help="thư mục nội dung (mặc định: DATA_DIR)")
    args = parser.parse_args(argv)

    settings = settings or Settings()
    if args.command == "content-stats":
        return cmd_content_stats(args, settings)
    db = Database(settings.DATABASE_URL)
    Base.metadata.create_all(db.engine)
    try:
        handler = {"create-admin": cmd_create_admin, "set-password": cmd_set_password, "reseed-content": cmd_reseed}
        return handler[args.command](db, args, settings)
    finally:
        db.dispose()


if __name__ == "__main__":
    sys.exit(main())
