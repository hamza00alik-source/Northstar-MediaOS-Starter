from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from uuid import UUID, uuid4
from pydantic import BaseModel, Field

def now_utc() -> datetime:
    return datetime.now(timezone.utc)

class ApprovalState(str, Enum):
    DRAFT = "draft"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"

class ProviderCost(str, Enum):
    FREE = "free"
    PAID = "paid"
    UNKNOWN = "unknown"

class RightsStatus(str, Enum):
    UNREVIEWED = "unreviewed"
    APPROVED = "approved"
    RESTRICTED = "restricted"
    REJECTED = "rejected"

class Product(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: str
    description: str = ""
    market: str = "global"
    verified_facts: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=now_utc)

class Campaign(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    name: str
    product_id: UUID
    objective: str = "brand_awareness"
    target_market: str = "global"
    status: ApprovalState = ApprovalState.DRAFT
    created_at: datetime = Field(default_factory=now_utc)

class StoryIdea(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    product_id: UUID
    campaign_id: Optional[UUID] = None
    title: str
    angle: str
    audience: str = "general"
    status: ApprovalState = ApprovalState.DRAFT

class StoryboardShot(BaseModel):
    shot_number: int
    start_seconds: int
    duration_seconds: int
    voiceover: str
    visual_prompt: str

class StoryDraft(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    product_id: UUID
    campaign_id: Optional[UUID] = None
    title: str
    angle: str
    source_fact: str
    hook: str
    script: str
    target_duration_seconds: int = Field(ge=5, le=180)
    storyboard: list[StoryboardShot]
    duplicate_score: float = Field(default=0.0, ge=0.0, le=1.0)
    status: ApprovalState = ApprovalState.DRAFT
    created_at: datetime = Field(default_factory=now_utc)

class AssetProvenance(BaseModel):
    source: str
    rights_holder: Optional[str] = None
    licence_basis: str
    publication_allowed: bool = False
    training_allowed: bool = False
    status: RightsStatus = RightsStatus.UNREVIEWED
    notes: str = ""

class ProductionJob(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    product_id: UUID
    story_title: str
    target_duration_seconds: int = Field(default=25, ge=5, le=180)
    status: str = "draft"
    created_at: datetime = Field(default_factory=now_utc)
    error: Optional[str] = None

class AssetRecord(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    job_id: UUID
    story_draft_id: Optional[UUID] = None
    asset_type: str = "visual_prompt"
    prompt_or_description: str
    shot_number: Optional[int] = None
    sha256: Optional[str] = None
    byte_size: Optional[int] = None
    image_width: Optional[int] = None
    image_height: Optional[int] = None
    quality_status: str = "not_checked"
    quality_notes: str = ""
    video_metadata: dict = Field(default_factory=dict)
    visual_inspection_status: str = "not_checked"
    visual_flags: list[str] = Field(default_factory=list)
    provenance: AssetProvenance
    approval: ApprovalState = ApprovalState.PENDING
    created_at: datetime = Field(default_factory=now_utc)

class JobEvent(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    job_id: UUID
    from_status: str
    to_status: str
    note: str = ""
    created_at: datetime = Field(default_factory=now_utc)

class VideoSceneTask(BaseModel):
    shot_number: int
    prompt: str
    voiceover: str = ""
    start_seconds: int = 0
    duration_seconds: int
    provider_task_id: str = ""
    status: str = "not_submitted"
    local_video_path: str = ""
    error: str = ""


class ProductionRun(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    product_id: UUID
    story_draft_id: UUID
    job_id: UUID
    stage: str = "story_approval_required"
    visual_plan: dict = Field(default_factory=dict)
    video_scenes: list[VideoSceneTask] = Field(default_factory=list)
    video_generation_status: str = "not_started"
    video_workflow_mode: str = "scene_clips"
    narrated_task_id: str = ""
    audio_included: bool = False
    subtitles_burned_in: bool = False
    final_video_path: str = ""
    subtitle_path: str = ""
    blocker: str = "Human story approval required"
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)



class TaskRecord(BaseModel):
    """Durable provider-independent work item; execution is performed by a future worker."""
    id: UUID = Field(default_factory=uuid4)
    task_type: str = Field(min_length=1)
    payload: dict = Field(default_factory=dict)
    status: str = "queued"
    idempotency_key: str = Field(min_length=1)
    claim_token: Optional[UUID] = None
    attempts: int = 0
    max_attempts: int = Field(default=3, ge=1, le=20)
    available_at: datetime = Field(default_factory=now_utc)
    locked_until: Optional[datetime] = None
    last_error: str = ""
    result: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class TaskEvent(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    task_id: UUID
    event_type: str
    from_status: str = ""
    to_status: str
    note: str = ""
    created_at: datetime = Field(default_factory=now_utc)


class ModelBenchmark(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    model_id: str
    benchmark_name: str = "himalayan-pink-salt-20-30s"
    prompt: str = "Create an accurate, premium 20-30 second product story about Himalayan pink salt from Pakistan. No invented certifications, health claims, labels or logos."
    checkpoint: str = ""
    status: str = "planned"
    output_sha256: Optional[str] = None
    output_evidence_verified: bool = False
    hardware: dict = Field(default_factory=dict)
    runtime_seconds: Optional[float] = None
    scores: dict[str, int] = Field(default_factory=dict)
    weighted_score: Optional[float] = None
    quality_screen: str = "not_scored"
    reviewer_notes: str = ""
    publication_allowed: bool = False
    training_allowed: bool = False
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)
