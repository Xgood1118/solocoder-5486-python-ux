from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import datetime


EVENT_TYPES = {"page_view", "click", "input", "scroll", "stay", "leave", "error"}


class UXEvent(BaseModel):
    user_id: str
    session_id: str
    event_type: str
    page: Optional[str] = None
    element_id: Optional[str] = None
    element_text: Optional[str] = None
    timestamp: int
    extra: Dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context):
        if self.event_type not in EVENT_TYPES:
            raise ValueError(f"Invalid event_type: {self.event_type}, must be one of {EVENT_TYPES}")


class EventBatch(BaseModel):
    events: List[UXEvent]


class FunnelStep(BaseModel):
    event_type: str
    page: Optional[str] = None
    element_id: Optional[str] = None
    name: Optional[str] = None


class FunnelDefine(BaseModel):
    name: str
    steps: List[FunnelStep]
    description: Optional[str] = None
    user_group: Optional[str] = None
    device_group: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None


class FunnelDefineResponse(BaseModel):
    funnel_id: str
    name: str
    steps: List[FunnelStep]


class FunnelStepResult(BaseModel):
    step_index: int
    step_name: str
    event_type: str
    page: Optional[str]
    element_id: Optional[str]
    enter_users: int
    conversion_rate: float
    drop_users: int
    drop_user_list: List[str]


class FunnelResult(BaseModel):
    funnel_id: str
    name: str
    total_users: int
    steps: List[FunnelStepResult]


class PathNode(BaseModel):
    page: str
    count: int


class PathLink(BaseModel):
    source: str
    target: str
    value: int


class PathAnalysisResult(BaseModel):
    sankey_nodes: List[PathNode]
    sankey_links: List[PathLink]
    top_paths: List[Dict[str, Any]]


class StayStats(BaseModel):
    page: str
    avg_ms: float
    p50_ms: float
    p95_ms: float
    count: int


class StayAnomaly(BaseModel):
    page: str
    current_p95_ms: float
    previous_p95_ms: float
    drop_ratio: float
    is_anomaly: bool


class InputStats(BaseModel):
    page: str
    element_id: str
    total_attempts: int
    abandoned_count: int
    abandoned_avg_chars: float
    abandoned_avg_stay_ms: float
    submitted_count: int
    abandon_rate: float


class ErrorStats(BaseModel):
    error_type: str
    page: Optional[str]
    count: int
    affected_users: int


class ErrorAlert(BaseModel):
    error_type: str
    error_key: str
    page: Optional[str]
    count: int
    first_seen: int
    last_seen: int


class RetentionPoint(BaseModel):
    day: int
    retained_users: int
    retention_rate: float


class RetentionResult(BaseModel):
    cohort_date: str
    total_users: int
    retention: List[RetentionPoint]


class BasicStats(BaseModel):
    event_counts: Dict[str, int]
    top_users_by_events: List[Dict[str, Any]]
    top_pages_by_bounce: List[Dict[str, Any]]
