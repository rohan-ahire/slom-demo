"""Authentication routes."""
from datetime import timedelta
from typing import Optional
from fastapi import APIRouter, HTTPException, status, Response, Depends, Request
from pydantic import BaseModel

from ..config import settings
from ..auth.jwt import (
    verify_password, get_password_hash, create_access_token,
    get_current_active_user
)
from ..models.user import User, UserRole, Token, TokenData
from ..db.lakebase import get_db

router = APIRouter()


@router.get("/auth-test")
async def auth_test():
    """Test endpoint to verify auth routes are loaded."""
    return {"status": "ok", "demo_mode": settings.demo_mode}


class LoginRequest(BaseModel):
    """Login request payload."""
    email: str
    password: str


class DemoLoginRequest(BaseModel):
    """Demo mode login with role selection."""
    email: str
    role: UserRole


@router.post("/login", response_model=Token)
async def login(request: LoginRequest, response: Response):
    """Authenticate user and return JWT token."""
    db = get_db()
    
    # Find user by email
    users = db.demo_query("users", {"email": request.email})
    if not users:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    user = users[0]
    
    # Verify password
    if not verify_password(request.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    if not user.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is disabled"
        )
    
    # Create token
    access_token = create_access_token(
        user_id=user["id"],
        email=user["email"],
        role=UserRole(user["role"])
    )
    
    # Set httpOnly cookie
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
        max_age=settings.jwt_access_token_expire_minutes * 60
    )
    
    return Token(access_token=access_token)


@router.post("/demo-login", response_model=Token)
async def demo_login(request: DemoLoginRequest, response: Response):
    """Demo mode login with role selection (only in demo mode)."""
    print(f"[DEBUG] Demo login attempt: email={request.email}, role={request.role}, demo_mode={settings.demo_mode}")
    
    if not settings.demo_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo login is only available in demo mode"
        )
    
    db = get_db()
    
    # Find user by email or create temporary demo user
    users = db.demo_query("users", {"email": request.email})
    print(f"[DEBUG] Found {len(users)} users with email {request.email}")
    
    if users:
        user = users[0]
        user_id = user["id"]
        name = user["name"]
    else:
        # Create ephemeral demo user
        user_id = f"demo-{request.email.split('@')[0]}"
        name = request.email.split("@")[0].replace(".", " ").title()
        print(f"[DEBUG] Creating ephemeral user: {user_id}, {name}")
    
    # Create token with selected role
    access_token = create_access_token(
        user_id=user_id,
        email=request.email,
        role=request.role
    )
    
    # Set httpOnly cookie
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=False,  # Demo mode is always insecure
        samesite="lax",
        max_age=settings.jwt_access_token_expire_minutes * 60
    )
    
    return Token(access_token=access_token)


@router.post("/logout")
async def logout(response: Response):
    """Clear authentication cookie."""
    response.delete_cookie(key="access_token")
    return {"message": "Logged out successfully"}


@router.get("/me")
async def get_current_user_info(
    current_user: TokenData = Depends(get_current_active_user)
):
    """Get current authenticated user info."""
    db = get_db()
    
    # Try to get full user details
    user = db.demo_get("users", current_user.user_id)
    
    if user:
        return {
            "id": user["id"],
            "email": user["email"],
            "name": user["name"],
            "role": user["role"],
            "domain": user.get("domain"),
            "is_active": user.get("is_active", True)
        }
    
    # Fall back to token data for ephemeral users
    return {
        "id": current_user.user_id,
        "email": current_user.email,
        "name": current_user.email.split("@")[0].replace(".", " ").title(),
        "role": current_user.role.value,
        "domain": None,
        "is_active": True
    }
