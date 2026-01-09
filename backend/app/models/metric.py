"""Metric and MetricVersion models."""
from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class MetricStatus(str, Enum):
    """Metric lifecycle status."""
    DRAFT = "draft"
    CERTIFIED = "certified"
    DEPRECATED = "deprecated"


class MetricBase(BaseModel):
    """Base metric fields."""
    name: str = Field(min_length=1, max_length=200)
    domain: str = Field(min_length=1, max_length=100)
    description: Optional[str] = None
    definition_text: Optional[str] = None  # Business intent
    logic_text: Optional[str] = None  # SQL or YAML


class MetricCreate(MetricBase):
    """Metric creation payload."""
    owner: Optional[str] = None
    steward: Optional[str] = None


class MetricUpdate(BaseModel):
    """Metric update payload."""
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    domain: Optional[str] = Field(default=None, min_length=1, max_length=100)
    status: Optional[MetricStatus] = None
    description: Optional[str] = None
    definition_text: Optional[str] = None
    logic_text: Optional[str] = None
    owner: Optional[str] = None
    steward: Optional[str] = None


class Metric(MetricBase):
    """Full metric model."""
    id: str
    status: MetricStatus = MetricStatus.DRAFT
    owner: str
    steward: Optional[str] = None
    version: int = 1
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MetricVersionCreate(BaseModel):
    """Metric version creation payload."""
    change_summary: str = Field(min_length=1, max_length=500)
    logic_text: str
    definition_text: Optional[str] = None


class MetricVersion(BaseModel):
    """Metric version model."""
    id: str
    metric_id: str
    version: int
    created_at: datetime
    created_by: str
    change_summary: str
    logic_text: str
    definition_text: Optional[str] = None

    class Config:
        from_attributes = True
