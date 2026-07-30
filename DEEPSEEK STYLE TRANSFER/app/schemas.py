from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RewriteRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    article_to_rewrite: str
    style_reference_text: str
    style_profile_id: int | None = Field(default=None, ge=1)
    author_context: str = ""
    workspace_mode: Literal["zh", "en"] = "zh"
    processing_mode: Literal[
        "turbo", "fast_reproduce", "standard_reproduce",
        "brute_force",
        "test_mode_1", "test_mode_2",
        "test_mode",  # deprecated — legacy compatibility
    ] = "standard_reproduce"

    @field_validator("processing_mode", mode="before")
    @classmethod
    def _normalize_archived_modes(cls, v: str) -> str:
        """Map archived modes to their closest equivalent."""
        if v in ("standard_stealth", "strong_stealth"):
            return "test_mode_2"
        return v
    output_language: Literal["zh-Hant", "zh-Hans", "en-GB", "en-US"] = "zh-Hant"
    temperature: int = Field(default=0, ge=0, le=100)
    error_injection: int = Field(default=0, ge=0, le=100)
    grammar_swapping: int = Field(default=0, ge=0, le=100)
    logic_humanization: int = Field(default=0, ge=0, le=100)
    noun_humanization: int = Field(default=0, ge=0, le=100)
    api_key: str | None = Field(default=None)
    ownership_confirmed: bool = False


class GenerationParameters(BaseModel):
    workspace_mode: Literal["zh", "en"]
    processing_mode: Literal[
        "turbo", "fast_reproduce", "standard_reproduce",
        "brute_force",
        "test_mode_1", "test_mode_2",
        "test_mode",  # deprecated — legacy compatibility
    ]
    output_language: Literal["zh-Hant", "zh-Hans", "en-GB", "en-US"]
    temperature: int
    error_injection: int
    grammar_swapping: int
    logic_humanization: int
    noun_humanization: int


class OperationLog(BaseModel):
    timestamp: str
    stage: str
    api_status: str
    duration_ms: int
    retry: int = 0
    level: str = "info"
    message: str
    model: str | None = None
    prompt_tokens: int | None = Field(default=None, ge=0)
    completion_tokens: int | None = Field(default=None, ge=0)
    cache_hit_tokens: int | None = Field(default=None, ge=0)
    cache_miss_tokens: int | None = Field(default=None, ge=0)
    intermediate_article: str | None = None
    intermediate_article_preview: str | None = None


class QualityMetrics(BaseModel):
    fact_preservation_rate: int | None = Field(default=None, ge=0, le=100)
    style_similarity: int | None = Field(default=None, ge=0, le=100)
    genre_consistency: int | None = Field(default=None, ge=0, le=100)
    source_genre: str | None = None
    rewritten_genre: str | None = None
    length_retention_rate: float | None = Field(default=None, ge=0)
    information_completeness: int | None = Field(default=None, ge=0, le=100)
    summary_compression_warning: bool = False
    sentence_paragraph_distribution_difference: int = Field(ge=0, le=100)
    repeated_sentence_pattern_warnings: list[str] = Field(default_factory=list)
    ai_pattern_warnings: list[str] = Field(default_factory=list)
    vague_assertion_template_sentence_count: int = Field(ge=0)
    human_edit_ratio: float = Field(default=0.0, ge=0, le=100)
    burstiness_score: float = Field(default=0.0, ge=0.0, le=1.0)
    detection_evasion_applied: bool = False
    detection_evasion_changes: list[str] = Field(default_factory=list)
    cross_model_humanized: bool = False
    evaluation_method: Literal["local", "model", "mixed", "skipped"] = "local"
    evaluation_notes: list[str] = Field(default_factory=list)
    audit_findings: list[dict] = Field(default_factory=list)
    # ── Brute Force translation chain status ──
    pipeline_status: Literal["completed", "partial", "failed"] | None = None
    fallback_reason: str | None = None
    completed_hops: int = 0
    required_providers: list[str] = Field(default_factory=list)


class RewriteResponse(BaseModel):
    record_id: int
    style_profile: dict[str, Any]
    rewritten_article: str
    style_consistency_report: list[str]
    parameters: GenerationParameters
    warnings: list[str] = Field(default_factory=list)
    operation_logs: list[OperationLog] = Field(default_factory=list)
    quality_metrics: QualityMetrics


class RewriteJobAccepted(BaseModel):
    job_id: str
    status: Literal["queued"] = "queued"


class RewriteJobStatus(BaseModel):
    job_id: str
    workspace_mode: Literal["zh", "en"]
    status: Literal["queued", "running", "completed", "failed"]
    operation_logs: list[OperationLog] = Field(default_factory=list)
    partial_output: str = ""
    result: RewriteResponse | None = None
    error: str | None = None


class DeepSeekConnectionTestRequest(BaseModel):
    workspace_mode: Literal["zh", "en"] = "zh"
    api_key: str | None = Field(default=None)


class DeepSeekConnectionTestResponse(BaseModel):
    connected: Literal[True] = True
    duration_ms: int = Field(ge=0)
    message: str


class ZhipuConnectionTestRequest(BaseModel):
    workspace_mode: Literal["zh", "en"] = "zh"


class ZhipuConnectionTestResponse(BaseModel):
    connected: Literal[True] = True
    duration_ms: int = Field(ge=0)
    message: str


class SiliconFlowConnectionTestRequest(BaseModel):
    workspace_mode: Literal["zh", "en"] = "zh"


class SiliconFlowConnectionTestResponse(BaseModel):
    connected: Literal[True] = True
    duration_ms: int = Field(ge=0)
    message: str


class VolcengineConnectionTestRequest(BaseModel):
    workspace_mode: Literal["zh", "en"] = "zh"


class VolcengineConnectionTestResponse(BaseModel):
    connected: Literal[True] = True
    duration_ms: int = Field(ge=0)
    message: str


class HistorySummary(BaseModel):
    id: int
    created_at: str
    article_preview: str
    parameters: GenerationParameters


class StyleProfileSummary(BaseModel):
    id: int
    created_at: str
    updated_at: str
    last_used_at: str
    workspace_mode: Literal["zh", "en"]
    reference_preview: str
    use_count: int = Field(ge=0)


class StyleProfileDetail(BaseModel):
    id: int
    created_at: str
    updated_at: str
    last_used_at: str
    workspace_mode: Literal["zh", "en"]
    style_reference_text: str
    style_profile: dict[str, Any]
    use_count: int = Field(ge=0)
