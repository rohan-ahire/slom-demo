"""API route handlers."""
from fastapi import APIRouter

from .auth import router as auth_router
from .metrics import router as metrics_router
from .approvals import router as approvals_router
from .activity import router as activity_router
from .admin import router as admin_router
from .registry import router as registry_router
from .proposals import router as proposals_router

api_router = APIRouter()

api_router.include_router(auth_router, tags=["auth"])
api_router.include_router(metrics_router, prefix="/metrics", tags=["metrics"])
api_router.include_router(approvals_router, prefix="/approvals", tags=["approvals"])
api_router.include_router(activity_router, prefix="/activity", tags=["activity"])
api_router.include_router(admin_router, prefix="/admin", tags=["admin"])
api_router.include_router(registry_router, prefix="/registry", tags=["registry"])
api_router.include_router(proposals_router, tags=["proposals"])