"""User models and authentication types."""
from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, EmailStr, Field


class UserRole(str, Enum):
    """User roles for RBAC."""
    VIEWER = "viewer"
    ANALYST = "analyst"
    STEWARD = "steward"
    ADMIN = "admin"


class UserBase(BaseModel):
    """Base user fields."""
    email: str
    name: str
    role: UserRole = UserRole.VIEWER
    domain: Optional[str] = None


class UserCreate(UserBase):
    """User creation payload."""
    password: str = Field(min_length=8)


class UserUpdate(BaseModel):
    """User update payload."""
    name: Optional[str] = None
    role: Optional[UserRole] = None
    domain: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=8)


class User(UserBase):
    """Full user model."""
    id: str
    created_at: datetime
    updated_at: datetime
    is_active: bool = True

    class Config:
        from_attributes = True


class Token(BaseModel):
    """JWT token response."""
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    """JWT token payload data."""
    user_id: str
    email: str
    role: UserRole
    exp: Optional[datetime] = None
