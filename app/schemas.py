# -*- coding: utf-8 -*-
"""Mẫu dữ liệu vào/ra của API. Lưu ý: KHÔNG có trường 'vai trò' nào do người dùng gửi lên - vai trò luôn lấy từ phiên đăng nhập."""
from typing import Optional
from pydantic import BaseModel, Field

class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)

class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: Optional[str] = Field(default=None, max_length=40)
    query_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")

class TicketIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    contact: Optional[str] = None
    reason: Optional[str] = Field(default=None, max_length=300)

class NewUserIn(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9._-]+$")
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)
    dept_id: Optional[str] = None
    roles: list[str] = Field(min_length=1)

class RolesIn(BaseModel):
    roles: list[str] = Field(min_length=1)

class PasswordIn(BaseModel):
    password: str = Field(min_length=8, max_length=128)

class StatusIn(BaseModel):
    status: str = Field(pattern=r"^(active|disabled)$")

class TicketUpdateIn(BaseModel):
    status: str = Field(pattern=r"^(moi|dang_xu_ly|da_xong)$")
    note: Optional[str] = Field(default=None, max_length=300)
