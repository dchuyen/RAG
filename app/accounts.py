import argparse
import os
import sqlite3
from getpass import getpass
from app.database import connect, create_account, initialize_database, update_password


def main() -> None:
    parser = argparse.ArgumentParser(description="Quản lý tài khoản RAG")
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("list", help="Liệt kê các tài khoản")
    add_parser = subcommands.add_parser("add", help="Tạo tài khoản")
    add_parser.add_argument("username")
    password_parser = subcommands.add_parser("passwd", help="Đổi mật khẩu tài khoản")
    password_parser.add_argument("username")
    grant_parser = subcommands.add_parser("grant-admin", help="Cấp quyền quản trị")
    grant_parser.add_argument("username")
    args = parser.parse_args()
    path = initialize_database()

    if args.command == "list":
        with connect(path) as database:
            for account in database.execute("SELECT username FROM accounts ORDER BY username"):
                print(account["username"])
        return

    if args.command == "grant-admin":
        with connect(path) as database:
            account = database.execute(
                "SELECT id FROM accounts WHERE username = ?", (args.username.strip(),)
            ).fetchone()
            if account is None:
                parser.error("Không tìm thấy tài khoản.")
            database.execute(
                "INSERT INTO admin_accounts VALUES (?) ON CONFLICT DO NOTHING", (account["id"],)
            )
        print("Đã cấp quyền quản trị.")
        return

    if args.command == "passwd" and (
        args.username.strip() == os.getenv("RAG_LOGIN_USERNAME", "").strip()
        and os.getenv("RAG_LOGIN_PASSWORD")
    ):
        parser.error("Tài khoản này dùng RAG_LOGIN_PASSWORD. Hãy sửa .env rồi khởi động lại server.")

    password = getpass("Mật khẩu: ")
    if password != getpass("Nhập lại mật khẩu: "):
        parser.error("Hai mật khẩu không khớp.")
    if args.command == "passwd":
        if not 6 <= len(password) <= 1024:
            parser.error("Mật khẩu phải dài 6–1024 ký tự.")
        with connect(path) as database:
            if not update_password(database, args.username.strip(), password):
                parser.error("Không tìm thấy tài khoản.")
        print("Đã đổi mật khẩu.")
        return
    try:
        with connect(path) as database:
            create_account(database, args.username.strip(), password)
    except sqlite3.IntegrityError:
        parser.error("Tên đăng nhập đã tồn tại.")
    except ValueError as error:
        parser.error(str(error))
    print("Đã tạo tài khoản.")


if __name__ == "__main__":
    main()
