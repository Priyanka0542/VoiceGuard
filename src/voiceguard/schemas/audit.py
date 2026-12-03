"""Audit, policy, and analytics API response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AuditFindingResponse(BaseModel):
    id: Optional[str] = None
    rule_id: str
    category: str
    severity: str
    turn_index: Optional[int] = None
    evidence_snippet: str
    explanation: str
    recommended_action: str = ""
    detector_type: str = "deterministic"


class AuditResultResponse(BaseModel):
    audit_run_id: str
    external_call_id: str
    policy_version: str
    verdict: str
    highest_severity: str
    risk_score: int
    finding_count: int
    evaluation_ms: float
    semantic_status: str
    recommended_action: str = ""
    findings: List[AuditFindingResponse]
    created_at: datetime


class SingleIngestResponse(BaseModel):
    status: str  # "created" | "duplicate"
    idempotent: bool
    call_id: str
    audit: AuditResultResponse


class BatchIngestItemResult(BaseModel):
    index: int
    external_call_id: Optional[str] = None
    status: str  # "created" | "duplicate" | "conflict" | "error"
    verdict: Optional[str] = None
    highest_severity: Optional[str] = None
    finding_count: int = 0
    error: Optional[str] = None


class BatchIngestResponse(BaseModel):
    total: int
    created: int
    duplicates: int
    conflicts: int
    errors: int
    policy_version: str
    elapsed_ms: float
    results: List[BatchIngestItemResult]


class CallSummaryResponse(BaseModel):
    id: str
    external_call_id: str
    agent_id: str
    channel: str
    started_at: datetime
    duration_seconds: float
    turn_count: int
    policy_version: str
    verdict: str
    highest_severity: str
    risk_score: int
    finding_count: int
    evaluation_ms: float
    created_at: datetime


class CallListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[CallSummaryResponse]


class TurnDetailResponse(BaseModel):
    turn_index: int
    event_id: str
    speaker: str
    text: str
    timestamp_offset_ms: int


class CallDetailResponse(BaseModel):
    id: str
    external_call_id: str
    agent_id: str
    channel: str
    started_at: datetime
    ended_at: Optional[datetime]
    duration_seconds: float
    turn_count: int
    payload_hash: str
    metadata: Dict[str, Any]
    turns: List[TurnDetailResponse]
    audit: AuditResultResponse


class FindingListItemResponse(BaseModel):
    id: str
    external_call_id: str
    agent_id: str
    policy_version: str
    verdict: str
    rule_id: str
    category: str
    severity: str
    turn_index: Optional[int]
    evidence_snippet: str
    explanation: str
    detector_type: str
    created_at: datetime


class FindingListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: List[FindingListItemResponse]


class CategoryCount(BaseModel):
    category: str
    count: int


class SeverityCount(BaseModel):
    severity: str
    count: int


class RuleTriggerCount(BaseModel):
    rule_id: str
    count: int


class PolicyVersionSummary(BaseModel):
    version: str
    count: int


class AnalyticsOverviewResponse(BaseModel):
    total_calls: int
    audited_calls: int
    pass_count: int
    flag_count: int
    block_count: int
    violation_calls: int
    critical_violations: int
    pass_rate: float
    violation_rate: float
    total_findings: int
    avg_risk_score: float
    avg_evaluation_ms: float
    p95_evaluation_ms: float
    active_policy_version: str
    severity_breakdown: List[SeverityCount]
    category_breakdown: List[CategoryCount]
    top_rules: List[RuleTriggerCount]
    policy_breakdown: List[PolicyVersionSummary]
    recent_activity: List[CallSummaryResponse] = Field(default_factory=list)


class PolicyRuleToggleRequest(BaseModel):
    enabled: bool


class PolicyRuleSchema(BaseModel):
    rule_id: str = Field(..., min_length=3, max_length=32)
    name: str = Field(..., min_length=1, max_length=128)
    category: str
    severity: str
    enabled: bool = True
    description: str
    parameters: Dict[str, Any] = Field(default_factory=dict)


class VerdictPolicySchema(BaseModel):
    block_on_severities: List[str] = Field(default_factory=lambda: ["CRITICAL"])
    flag_on_severities: List[str] = Field(default_factory=lambda: ["LOW", "MEDIUM", "HIGH"])
    block_risk_score_threshold: int = Field(default=75, ge=1, le=100)
    flag_risk_score_threshold: int = Field(default=20, ge=1, le=100)


class PolicyCreateRequest(BaseModel):
    version: str = Field(..., min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(..., min_length=1, max_length=128)
    description: str = Field(default="", max_length=1024)
    verdict_policy: VerdictPolicySchema = Field(default_factory=VerdictPolicySchema)
    rules: List[PolicyRuleSchema] = Field(..., min_length=1)
    activate: bool = False


class PolicyVersionResponse(BaseModel):
    id: str
    version: str
    name: str
    description: str
    is_active: bool
    verdict_policy: VerdictPolicySchema
    rules: List[PolicyRuleSchema]
    created_at: datetime
