"""Pydantic schemas for reproducible sequential and bounded-concurrent benchmarks."""

from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class EnvironmentInfo(BaseModel):
    timestamp_utc: str
    os: str
    python_version: str
    cpu_model: str
    cpu_count_physical: Optional[int] = None
    cpu_count_logical: Optional[int] = None
    total_ram_gb: float = Field(..., ge=0.0)
    database_config: str


class WorkloadAssumptions(BaseModel):
    total_calls: int = Field(..., ge=1)
    seed: int
    policy_version: str
    semantic_evaluator: str
    transcript_turn_range: str
    scenario_mix: Dict[str, str]


class LatencyMetrics(BaseModel):
    mean_ms: float = Field(..., ge=0.0)
    p50_ms: float = Field(..., ge=0.0)
    p95_ms: float = Field(..., ge=0.0)
    p99_ms: float = Field(..., ge=0.0)
    max_ms: float = Field(..., ge=0.0)


class MemoryMetrics(BaseModel):
    rss_before_mb: float = Field(..., ge=0.0)
    rss_after_mb: float = Field(..., ge=0.0)
    rss_delta_mb: float
    peak_python_heap_mb: float = Field(..., ge=0.0)


class PipelineBenchmarkResult(BaseModel):
    mode: str
    workers: int = Field(..., ge=1)
    chunk_size: Optional[int] = None
    max_in_flight_chunks: Optional[int] = None
    total_calls: int = Field(..., ge=1)
    successful_audits: int = Field(..., ge=0)
    failed_audits: int = Field(..., ge=0)
    elapsed_seconds: float = Field(..., gt=0.0)
    throughput_calls_per_sec: float = Field(..., ge=0.0)
    simulated_daily_capacity: int = Field(..., ge=0)
    latency_ms: LatencyMetrics
    memory: MemoryMetrics
    verdict_distribution: Dict[str, int]
    severity_distribution: Dict[str, int]
    finding_category_counts: Dict[str, int]


class ComparisonSummary(BaseModel):
    speedup_factor: float = Field(..., ge=0.0)
    throughput_gain_pct: float
    sequential_p95_ms: float = Field(..., ge=0.0)
    concurrent_p95_ms: float = Field(..., ge=0.0)
    observed_bottlenecks: List[str]


class DatabaseBenchmarkResult(BaseModel):
    mode: str
    database_dialect: str
    total_calls: int = Field(..., ge=1)
    batch_size: int = Field(..., ge=1)
    elapsed_seconds: float = Field(..., gt=0.0)
    throughput_calls_per_sec: float = Field(..., ge=0.0)
    batch_p50_ms: float = Field(..., ge=0.0)
    batch_p95_ms: float = Field(..., ge=0.0)
    batch_p99_ms: float = Field(..., ge=0.0)
    created: int = Field(..., ge=0)
    duplicates: int = Field(..., ge=0)
    conflicts: int = Field(..., ge=0)
    errors: int = Field(..., ge=0)


class BenchmarkReportSchema(BaseModel):
    environment: EnvironmentInfo
    workload_assumptions: WorkloadAssumptions
    sequential: PipelineBenchmarkResult
    concurrent: PipelineBenchmarkResult
    comparison: ComparisonSummary
    database_benchmark: Optional[DatabaseBenchmarkResult] = None
