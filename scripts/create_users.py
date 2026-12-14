# -*- coding: utf-8 -*-
"""Tạo tài khoản thử cho từng vai trò (mật khẩu mặc định lấy từ DEMO_PASSWORD trong .env).
Chạy: python scripts/create_users.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import config
from app.db import db, ensure_schema
from app.security import hash_password

ACCOUNTS = [  # (tên đăng nhập, tên hiển thị, phòng ban, vai trò)
    ("nhanvien1", "Nguyễn Văn An (Nhân viên)", "HC", ["NV"]),
    ("nhanvien2", "Trần Thị Bình (Nhân viên)", "KD", ["NV"]),
    ("nhansu1", "Lê Hoàng Cúc (Nhân sự)", "NS", ["NS"]),
    ("cntt1", "Phạm Quốc Dũng (CNTT)", "CNTT", ["CNTT"]),
    ("ketoan1", "Võ Thanh Hà (Kế toán)", "KT", ["KT"]),
    ("kinhdoanh1", "Đặng Minh Khoa (Kinh doanh)", "KD", ["KD"]),
    ("phapche1", "Bùi Ngọc Lan (Pháp chế)", "PL", ["PL"]),
    ("quanly1", "Hoàng Gia Minh (Trưởng phòng)", "HC", ["QL"]),
    ("quanly_kt", "Ngô Thu Nga (Trưởng phòng Kế toán)", "KT", ["QL", "KT"]),
    ("bgd1", "Đỗ Anh Quân (Ban giám đốc)", "BGD", ["BGD"]),
    ("admin", "Quản trị hệ thống", "CNTT", ["ADMIN"]),
]

def main():
    ensure_schema()
    with db() as con:
        con.execute("DELETE FROM user_roles"); con.execute("DELETE FROM users")
        for i, (u, name, dept, roles) in enumerate(ACCOUNTS, start=1):
            uid = f"u{i:03d}"
            con.execute("INSERT INTO users (user_id, username, dept_id, role_ids, status, password_hash, display_name) VALUES (?,?,?,?,?,?,?)",
                        (uid, u, dept, ";".join(roles), "active", hash_password(config.DEMO_PASSWORD), name))
            for r in roles:
                con.execute("INSERT INTO user_roles VALUES (?,?)", (uid, r))
    print(f"Đã tạo {len(ACCOUNTS)} tài khoản. Mật khẩu chung: {config.DEMO_PASSWORD}")
    for u, name, _, roles in ACCOUNTS:
        print(f"  {u:12s} {'/'.join(roles):8s} {name}")

if __name__ == "__main__":
    main()
