"""Admin routes for user and domain management."""
import uuid
from datetime import datetime, timezone
from typing import Optional, List
from fastapi import APIRouter, HTTPException, status, Depends, Query
from pydantic import BaseModel

from ..auth.jwt import get_current_active_user, get_password_hash
from ..auth.rbac import require_permission, Permission
from ..models.user import User, UserCreate, UserUpdate, UserRole, TokenData
from ..models.activity import ActivityAction
from ..db.lakebase import get_db

router = APIRouter()


class DomainCreate(BaseModel):
    """Domain creation payload."""
    name: str
    description: Optional[str] = None


class Domain(BaseModel):
    """Domain model."""
    id: str
    name: str
    description: Optional[str] = None
    metric_count: int = 0


def log_activity(
    actor_id: str,
    actor_name: str,
    action: ActivityAction,
    entity_type: str,
    entity_id: str,
    entity_name: str,
    summary: str,
    metadata: Optional[dict] = None
):
    """Log an activity event."""
    db = get_db()
    activity = {
        "id": str(uuid.uuid4()),
        "ts": datetime.now(timezone.utc),
        "actor_id": actor_id,
        "actor_name": actor_name,
        "action": action.value,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "entity_name": entity_name,
        "summary": summary,
        "metadata": metadata
    }
    db.demo_insert("activity_logs", activity)


@router.get("/users")
async def list_users(
    role: Optional[str] = Query(None, description="Filter by role"),
    current_user: TokenData = Depends(require_permission(Permission.MANAGE_USERS))
):
    """List all users (admin only)."""
    db = get_db()
    
    filters = {}
    if role:
        filters["role"] = role
    
    users = db.demo_query(
        "users",
        filters=filters if filters else None,
        sort_by="name",
        sort_order="asc"
    )
    
    # Remove password hashes from response
    for user in users:
        user.pop("password_hash", None)
    
    return users


@router.post("/users", status_code=status.HTTP_201_CREATED)
async def create_user(
    user_data: UserCreate,
    current_user: TokenData = Depends(require_permission(Permission.MANAGE_USERS))
):
    """Create a new user (admin only)."""
    db = get_db()
    
    # Check for existing user with same email
    existing = db.demo_query("users", {"email": user_data.email})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists"
        )
    
    # Get current user info
    admin = db.demo_get("users", current_user.user_id)
    admin_name = admin["name"] if admin else current_user.email
    
    now = datetime.now(timezone.utc)
    user_id = str(uuid.uuid4())
    
    user = {
        "id": user_id,
        "email": user_data.email,
        "name": user_data.name,
        "password_hash": get_password_hash(user_data.password),
        "role": user_data.role.value,
        "domain": user_data.domain,
        "is_active": True,
        "created_at": now,
        "updated_at": now
    }
    db.demo_insert("users", user)
    
    # Log activity
    log_activity(
        actor_id=current_user.user_id,
        actor_name=admin_name,
        action=ActivityAction.USER_CREATED,
        entity_type="user",
        entity_id=user_id,
        entity_name=user_data.name,
        summary=f"Created user: {user_data.name} ({user_data.role.value})"
    )
    
    # Remove password hash from response
    user.pop("password_hash", None)
    
    return user


@router.get("/users/{user_id}")
async def get_user(
    user_id: str,
    current_user: TokenData = Depends(require_permission(Permission.MANAGE_USERS))
):
    """Get a user by ID (admin only)."""
    db = get_db()
    
    user = db.demo_get("users", user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Remove password hash
    user.pop("password_hash", None)
    
    return user


@router.put("/users/{user_id}")
async def update_user(
    user_id: str,
    update: UserUpdate,
    current_user: TokenData = Depends(require_permission(Permission.MANAGE_USERS))
):
    """Update a user (admin only)."""
    db = get_db()
    
    user = db.demo_get("users", user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Get current user info
    admin = db.demo_get("users", current_user.user_id)
    admin_name = admin["name"] if admin else current_user.email
    
    # Build update dict
    updates = {}
    if update.name is not None:
        updates["name"] = update.name
    if update.role is not None:
        updates["role"] = update.role.value
    if update.domain is not None:
        updates["domain"] = update.domain
    if update.password is not None:
        updates["password_hash"] = get_password_hash(update.password)
    
    updates["updated_at"] = datetime.now(timezone.utc)
    
    old_role = user.get("role")
    
    db.demo_update("users", user_id, updates)
    updated_user = db.demo_get("users", user_id)
    
    # Log appropriate activity
    if update.role and update.role.value != old_role:
        log_activity(
            actor_id=current_user.user_id,
            actor_name=admin_name,
            action=ActivityAction.USER_ROLE_CHANGED,
            entity_type="user",
            entity_id=user_id,
            entity_name=user["name"],
            summary=f"Changed role for {user['name']}: {old_role} → {update.role.value}"
        )
    else:
        log_activity(
            actor_id=current_user.user_id,
            actor_name=admin_name,
            action=ActivityAction.USER_UPDATED,
            entity_type="user",
            entity_id=user_id,
            entity_name=user["name"],
            summary=f"Updated user: {user['name']}"
        )
    
    # Remove password hash
    updated_user.pop("password_hash", None)
    
    return updated_user


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: str,
    current_user: TokenData = Depends(require_permission(Permission.MANAGE_USERS))
):
    """Deactivate a user (admin only)."""
    db = get_db()
    
    user = db.demo_get("users", user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Prevent self-deletion
    if user_id == current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate your own account"
        )
    
    # Soft delete - just deactivate
    db.demo_update("users", user_id, {
        "is_active": False,
        "updated_at": datetime.now(timezone.utc)
    })
    
    return {"message": "User deactivated"}


@router.get("/domains")
async def list_domains(
    current_user: TokenData = Depends(get_current_active_user)
):
    """List all domains with metric counts."""
    db = get_db()
    
    # Get all metrics and count by domain
    metrics = db.demo_get_all("metrics")
    
    domain_counts = {}
    for metric in metrics:
        domain = metric.get("domain", "Unknown")
        domain_counts[domain] = domain_counts.get(domain, 0) + 1
    
    # Build domain list
    domains = []
    for domain_name, count in sorted(domain_counts.items()):
        domains.append({
            "id": domain_name.lower().replace(" ", "-"),
            "name": domain_name,
            "description": f"Metrics related to {domain_name}",
            "metric_count": count
        })
    
    return domains


@router.get("/stats")
async def get_admin_stats(
    current_user: TokenData = Depends(require_permission(Permission.VIEW_ADMIN))
):
    """Get admin dashboard statistics."""
    db = get_db()
    
    users = db.demo_get_all("users")
    metrics = db.demo_get_all("metrics")
    approvals = db.demo_get_all("approvals")
    
    # Count by status
    metric_status_counts = {}
    for metric in metrics:
        status = metric.get("status", "draft")
        metric_status_counts[status] = metric_status_counts.get(status, 0) + 1
    
    approval_status_counts = {}
    for approval in approvals:
        status = approval.get("status", "pending")
        approval_status_counts[status] = approval_status_counts.get(status, 0) + 1
    
    # Count users by role
    role_counts = {}
    for user in users:
        role = user.get("role", "viewer")
        role_counts[role] = role_counts.get(role, 0) + 1
    
    return {
        "total_users": len(users),
        "active_users": len([u for u in users if u.get("is_active", True)]),
        "total_metrics": len(metrics),
        "metric_status_counts": metric_status_counts,
        "total_approvals": len(approvals),
        "pending_approvals": approval_status_counts.get("pending", 0),
        "approval_status_counts": approval_status_counts,
        "role_counts": role_counts
    }
