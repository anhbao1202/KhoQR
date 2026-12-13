
import getpass
import sqlite3
from pathlib import Path

from backend.security import hash_password


# Duong dan database cua du an
ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "quanlykho.db"


def reset_admin():
    print("=== DAT LAI TAI KHOAN ADMIN ===")

    if not DB_PATH.exists():
        print("Khong tim thay database!")
        return

    with sqlite3.connect(DB_PATH) as conn:
        admins = conn.execute("""
            SELECT id, username, full_name
            FROM users
            WHERE role = 'ADMIN'
            ORDER BY id
        """).fetchall()

    if not admins:
        print("Khong tim thay tai khoan ADMIN.")
        return

    print("\nDanh sach ADMIN:")

    for admin in admins:
        print(
            f"ID: {admin[0]} | "
            f"Username: {admin[1]} | "
            f"Ho ten: {admin[2]}"
        )

    try:
        admin_id = int(
            input("\nNhap ID ADMIN can sua: ")
        )
    except ValueError:
        print("ID khong hop le.")
        return

    if admin_id not in [a[0] for a in admins]:
        print("Khong tim thay ID ADMIN.")
        return

    username = input(
        "Nhap ten dang nhap moi: "
    ).strip()

    password = getpass.getpass(
        "Nhap mat khau moi: "
    )

    confirm = getpass.getpass(
        "Nhap lai mat khau: "
    )

    if len(username) < 3:
        print("Ten dang nhap phai co it nhat 3 ky tu.")
        return

    if len(password) < 8:
        print("Mat khau phai co it nhat 8 ky tu.")
        return

    if password != confirm:
        print("Mat khau nhap lai khong khop.")
        return

    new_hash = hash_password(password)

    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("""
                UPDATE users
                SET username = ?,
                    password_hash = ?,
                    active = 1
                WHERE id = ? AND role = 'ADMIN'
            """, (
                username,
                new_hash,
                admin_id
            ))

            conn.commit()

        print("\nDAT LAI TAI KHOAN THANH CONG!")
        print("Ten dang nhap moi:", username)

    except sqlite3.IntegrityError:
        print("Ten dang nhap da duoc su dung.")


if __name__ == "__main__":
    reset_admin()
