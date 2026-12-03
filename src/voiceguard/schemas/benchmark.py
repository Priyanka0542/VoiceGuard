"""Pydantic schemas for reproducible benchmark results."""

from __future__ import annotations

from typing import Dict, Optional

from pydantic import BaseModel, Field


class EnvironmentInfo(BaseModel):
    timestamp_utc: str
    python_version: str
    platform: str
    machine: str
    cpu_count_logical: Optional[int] = None


class LatencyMetrics(BaseModel):
    mean: Optional[float] = Field(default=None, ge=0.0)
    p50: float = Field(..., ge=0.0)
    p95: float = Field(..., ge=0.0)
    p99: float = Field(..., ge=0.0)
    max: Optional[float] = Field(default=None, ge=0.0)


class MemoryMetrics(BaseModel):
    rss_before_mb: float = Field(..., ge=0.0)
    rss_after_mb: float = Field(..., ge=0.0)
    peak_python_heap_mb: float = Field(..., ge=0.0)


class PipelineBenchmarkResult(BaseModel):
    mode: str
    total_calls: int = Field(..., ge=1)
    policy_version: str
    elapsed_seconds: float = Field(..., gt=0.0)
    throughput_calls_per_sec: float = Field(..., ge=0.0)
    simulated_daily_capacity: int = Field(..., ge=0)
    latency_ms: LatencyMetrics
    errors: int = Field(..., ge=0)
    memory: MemoryMetrics
    verdict_distribution: Dict[str, int]
    severity_distribution: Dict[str, int]
    finding_category_counts: Dict[str, int]


class DatabaseBenchmarkResult(BaseModel):
    mode: str
    database_dialect: str
    total_calls: int = Field(..., ge=1)
    batch_size: int = Field(..., ge=1)
    elapsed_seconds: float = Field(..., gt=0.0)
    throughput_calls_per_sec: float = Field(..., ge=0.0)
    batch_latency_ms: LatencyMetrics
    created: int = Field(..., ge=0)
    duplicates: int = Field(..., ge=0)
    conflicts: int = Field(..., ge=0)
    errors: int = Field(..., ge=0)


class BenchmarkReportSchema(BaseModel):
    environment: EnvironmentInfo
    pipeline_benchmark: PipelineBenchmarkResult
    database_benchmark: Optional[DatabaseBenchmarkResult] = None
