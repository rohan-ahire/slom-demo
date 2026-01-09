"""Usage and Impact models."""
from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel


class UsageDaily(BaseModel):
    """Daily usage stats for a metric."""
    metric_id: str
    date: date
    count: int
    unique_users: Optional[int] = None


class ImpactDashboard(BaseModel):
    """Dashboard impacted by a metric."""
    id: str
    name: str
    url: Optional[str] = None
    owner: Optional[str] = None


class ImpactPipeline(BaseModel):
    """Pipeline impacted by a metric."""
    id: str
    name: str
    job_id: Optional[str] = None
    schedule: Optional[str] = None


class Impact(BaseModel):
    """Impact analysis for a metric."""
    metric_id: str
    dashboards: List[ImpactDashboard] = []
    pipelines: List[ImpactPipeline] = []
    queries_count: int = 0
    downstream_metrics: List[str] = []
    last_analyzed: Optional[datetime] = None
