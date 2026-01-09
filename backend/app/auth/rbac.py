"""Role-Based Access Control (RBAC) implementation."""
from enum import Enum
from functools import wraps
from typing import List, Callable
from fastapi import HTTPException, status, Depends

from ..models.user import UserRole, TokenData
from .jwt import get_current_active_user


class Permission(str, Enum):
    """Fine-grained permissions."""
    # Metrics
    READ_METRICS = "read_metrics"
    CREATE_METRICS = "create_metrics"
    UPDATE_METRICS = "update_metrics"
    DELETE_METRICS = "delete_metrics"
    CERTIFY_METRICS = "certify_metrics"
    DEPRECATE_METRICS = "deprecate_metrics"
    
    # Versions
    CREATE_VERSIONS = "create_versions"
    
    # Approvals
    READ_APPROVALS = "read_approvals"
    CREATE_APPROVALS = "create_approvals"
    APPROVE_REQUESTS = "approve_requests"
    
    # Admin
    MANAGE_USERS = "manage_users"
    MANAGE_DOMAINS = "manage_domains"
    VIEW_ADMIN = "view_admin"


# Role to permissions mapping
ROLE_PERMISSIONS: dict[UserRole, set[Permission]] = {
    UserRole.VIEWER: {
        Permission.READ_METRICS,
        Permission.READ_APPROVALS,
    },
    UserRole.ANALYST: {
        Permission.READ_METRICS,
        Permission.CREATE_METRICS,
        Permission.UPDATE_METRICS,
        Permission.CREATE_VERSIONS,
        Permission.READ_APPROVALS,
        Permission.CREATE_APPROVALS,
    },
    UserRole.STEWARD: {
        Permission.READ_METRICS,
        Permission.CREATE_METRICS,
        Permission.UPDATE_METRICS,
        Permission.CERTIFY_METRICS,
        Permission.DEPRECATE_METRICS,
        Permission.CREATE_VERSIONS,
        Permission.READ_APPROVALS,
        Permission.CREATE_APPROVALS,
        Permission.APPROVE_REQUESTS,
    },
    UserRole.ADMIN: {
        # Admin has all permissions
        Permission.READ_METRICS,
        Permission.CREATE_METRICS,
        Permission.UPDATE_METRICS,
        Permission.DELETE_METRICS,
        Permission.CERTIFY_METRICS,
        Permission.DEPRECATE_METRICS,
        Permission.CREATE_VERSIONS,
        Permission.READ_APPROVALS,
        Permission.CREATE_APPROVALS,
        Permission.APPROVE_REQUESTS,
        Permission.MANAGE_USERS,
        Permission.MANAGE_DOMAINS,
        Permission.VIEW_ADMIN,
    },
}


def check_permission(role: UserRole, permission: Permission) -> bool:
    """Check if a role has a specific permission."""
    return permission in ROLE_PERMISSIONS.get(role, set())


def require_role(*allowed_roles: UserRole):
    """Dependency that requires specific roles."""
    async def role_checker(
        current_user: TokenData = Depends(get_current_active_user)
    ) -> TokenData:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {[r.value for r in allowed_roles]}"
            )
        return current_user
    return role_checker


def require_any_role(*allowed_roles: UserRole):
    """Alias for require_role for clarity."""
    return require_role(*allowed_roles)


def require_permission(permission: Permission):
    """Dependency that requires a specific permission."""
    async def permission_checker(
        current_user: TokenData = Depends(get_current_active_user)
    ) -> TokenData:
        if not check_permission(current_user.role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission.value}"
            )
        return current_user
    return permission_checker
