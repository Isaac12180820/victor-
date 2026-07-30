from __future__ import annotations

import asyncio
import json
import re
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import Settings
from .database import HistoryRepository
from .deepseek import DeepSeekClient, DeepSeekError
from .mode_policy import policy_for
from .siliconflow import SiliconFlowClient
from .volcengine import VolcengineClient
from .zhipu import ZhipuClient
from .schemas import (
    DeepSeekConnectionTestRequest,
    DeepSeekConnectionTestResponse,
    RewriteJobAccepted,
    RewriteJobStatus,
    RewriteRequest,
    RewriteResponse,
    SiliconFlowConnectionTestRequest,
    SiliconFlowConnectionTestResponse,
    VolcengineConnectionTestRequest,
    VolcengineConnectionTestResponse,
    StyleProfileDetail,
    StyleProfileSummary,
    ZhipuConnectionTestRequest,
    ZhipuConnectionTestResponse,
)
from .service import run_rewrite, validate_request


APP_DIR = Path(__file__).resolve().parent


def extract_partial_json_string(
    buffer: str,
    key: str = "rewritten_article",
) -> str:
    """Decode the complete portion of a JSON string while it is streaming."""
    match = re.search(rf'"{re.escape(key)}"\s*:\s*"', buffer)
    if match is None:
        return ""
    fragment = buffer[match.end():]
    escaped = False
    closing_index: int | None = None
    for index, character in enumerate(fragment):
        if escaped:
            escaped = False
            continue
        if character == "\\":
            escaped = True
        elif character == '"':
            closing_index = index
            break
    raw_value = fragment[:closing_index]
    for trim_count in range(0, min(6, len(raw_value)) + 1):
        candidate = raw_value[:-trim_count] if trim_count else raw_value
        try:
            return json.loads(f'"{candidate}"')
        except json.JSONDecodeError:
            continue
    return ""


def create_app(
    settings: Settings | None = None,
    repository: HistoryRepository | None = None,
    deepseek_client: DeepSeekClient | None = None,
    zhipu_client: ZhipuClient | None = None,
    siliconflow_client: SiliconFlowClient | None = None,
    volcengine_client: VolcengineClient | None = None,
) -> FastAPI:
    active_settings = settings or Settings.from_env()
    history = repository or HistoryRepository(
        active_settings.database_path, active_settings.history_days
    )
    client = deepseek_client or DeepSeekClient(active_settings)
    owns_client = deepseek_client is None
    # GLM (智譜) for cross-provider fingerprint mixing — only when key is set
    glm_client: ZhipuClient | None = zhipu_client
    if glm_client is None and active_settings.zhipu_api_key:
        glm_client = ZhipuClient(active_settings)
    # Qwen via SiliconFlow (硅基流動) — third provider for strong stealth
    sf_client: SiliconFlowClient | None = siliconflow_client
    if sf_client is None and active_settings.siliconflow_api_key:
        sf_client = SiliconFlowClient(active_settings)
    # Doubao (豆包) / Volcengine — third provider for strong stealth
    vc_client: VolcengineClient | None = volcengine_client
    if vc_client is None and active_settings.volcengine_api_key:
        vc_client = VolcengineClient(active_settings)
    rewrite_jobs: dict[str, dict] = {}
    rewrite_tasks: set[asyncio.Task] = set()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        history.initialize()
        yield
        for task in rewrite_tasks:
            task.cancel()
        if rewrite_tasks:
            await asyncio.gather(*rewrite_tasks, return_exceptions=True)
        if glm_client is not None:
            await glm_client.aclose()
        if sf_client is not None:
            await sf_client.aclose()
        if vc_client is not None:
            await vc_client.aclose()
        if owns_client:
            await client.aclose()

    app = FastAPI(title="文風映刻", version="1.0.0", lifespan=lifespan)
    app.state.settings = active_settings
    app.state.history = history
    app.state.deepseek = client
    app.state.zhipu = glm_client
    app.state.siliconflow = sf_client
    app.state.volcengine = vc_client
    app.state.rewrite_jobs = rewrite_jobs

    templates = Jinja2Templates(directory=APP_DIR / "templates")
    app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "max_input_chars": active_settings.max_input_chars,
                "api_configured": bool(active_settings.api_key),
            },
        )

    @app.get("/history", response_class=HTMLResponse)
    async def history_page(request: Request):
        history.cleanup_expired()
        return templates.TemplateResponse(request=request, name="history.html")

    def ensure_api_configured(payload: RewriteRequest) -> None:
        if active_settings.api_key or (payload.api_key or "").strip():
            return
        raise HTTPException(
            status_code=503,
            detail=(
                "DEEPSEEK_API_KEY is not configured, so the model cannot be called."
                if payload.workspace_mode == "en"
                else "尚未設定 DEEPSEEK_API_KEY，無法呼叫模型。"
            ),
        )

    def _client_for(payload_api_key: str | None) -> DeepSeekClient:
        key = (payload_api_key or "").strip()
        if key and key != active_settings.api_key:
            temp_settings = replace(active_settings, api_key=key)
            return DeepSeekClient(temp_settings)
        return client

    async def execute_rewrite(
        payload: RewriteRequest,
        operation_logs: list[dict] | None = None,
        on_rewrite_delta=None,
    ) -> RewriteResponse:
        logs = operation_logs if operation_logs is not None else []
        validate_request(payload, active_settings.max_input_chars)
        mode_policy = policy_for(payload.processing_mode)
        _is_stealth = mode_policy.name in ("test_mode_1", "test_mode_2")
        if mode_policy.reproduction and not _is_stealth and (
            payload.error_injection or payload.grammar_swapping
        ):
            payload = payload.model_copy(
                update={"error_injection": 0, "grammar_swapping": 0}
            )
        cached_profile = None
        if payload.style_profile_id is not None:
            saved_profile = history.get_style_profile(
                payload.style_profile_id,
                payload.workspace_mode,
            )
            if saved_profile is None:
                raise ValueError(
                    "The selected style profile does not exist in this version."
                    if payload.workspace_mode == "en"
                    else "所選風格檔案不存在，或不屬於目前版本。"
                )
            if saved_profile["style_reference_text"] != payload.style_reference_text:
                raise ValueError(
                    "The selected style profile does not match the current reference text."
                    if payload.workspace_mode == "en"
                    else "所選風格檔案與目前參考文字不一致。"
                )
            history.get_style_profile(
                payload.style_profile_id,
                payload.workspace_mode,
                mark_used=True,
            )
            cached_profile = saved_profile["style_profile"]
        elif mode_policy.auto_reuse_style_profile:
            cached_profile = history.find_style_profile(
                payload.style_reference_text, payload.workspace_mode
            )
        selected_client = _client_for(payload.api_key)
        temporary_client = selected_client is not client
        try:
            (
                profile,
                article,
                report,
                warnings,
                logs,
                quality_metrics,
            ) = await run_rewrite(
                payload,
                selected_client,
                logs,
                cached_style_profile=cached_profile,
                zhipu_client=glm_client,
                siliconflow_client=sf_client,
                volcengine_client=vc_client,
                on_style_profile_ready=lambda profile: history.save_style_profile(
                    payload.style_reference_text,
                    payload.workspace_mode,
                    profile,
                ),
                on_rewrite_delta=on_rewrite_delta,
            )
        finally:
            if temporary_client:
                await selected_client.aclose()
        record_id = history.create(
            article_to_rewrite=payload.article_to_rewrite,
            style_reference_text=payload.style_reference_text,
            author_context=payload.author_context,
            workspace_mode=payload.workspace_mode,
            processing_mode=payload.processing_mode,
            output_language=payload.output_language,
            temperature=payload.temperature,
            error_injection=payload.error_injection,
            grammar_swapping=payload.grammar_swapping,
            logic_humanization=payload.logic_humanization,
            noun_humanization=payload.noun_humanization,
            style_profile=profile,
            rewritten_article=article,
            style_consistency_report=report,
            warnings=warnings,
            operation_logs=logs,
            quality_metrics=quality_metrics,
        )
        return RewriteResponse(
            record_id=record_id,
            style_profile=profile,
            rewritten_article=article,
            style_consistency_report=report,
            parameters={
                "workspace_mode": payload.workspace_mode,
                "processing_mode": payload.processing_mode,
                "output_language": payload.output_language,
                "temperature": payload.temperature,
                "error_injection": payload.error_injection,
                "grammar_swapping": payload.grammar_swapping,
                "logic_humanization": payload.logic_humanization,
                "noun_humanization": payload.noun_humanization,
            },
            warnings=warnings,
            operation_logs=logs,
            quality_metrics=quality_metrics,
        )

    @app.post("/api/rewrite", response_model=RewriteResponse)
    async def rewrite(payload: RewriteRequest):
        ensure_api_configured(payload)
        operation_logs: list[dict] = []
        try:
            return await execute_rewrite(payload, operation_logs)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except DeepSeekError as exc:
            raise HTTPException(
                status_code=502,
                detail={"message": str(exc), "operation_logs": operation_logs},
            ) from exc

    async def run_rewrite_job(job_id: str, payload: RewriteRequest) -> None:
        job = rewrite_jobs[job_id]
        job["status"] = "running"
        stream_buffer: list[str] = []

        def on_rewrite_delta(delta: str) -> None:
            stream_buffer.append(delta)
            partial = extract_partial_json_string("".join(stream_buffer))
            if partial:
                job["partial_output"] = partial

        try:
            job["result"] = await execute_rewrite(
                payload,
                job["operation_logs"],
                on_rewrite_delta,
            )
        except ValueError as exc:
            job["error"] = str(exc)
            job["status"] = "failed"
        except DeepSeekError as exc:
            job["error"] = str(exc)
            job["status"] = "failed"
            import logging
            logging.getLogger("uvicorn.error").exception("Rewrite job %s failed", job_id)
        except Exception:
            job["error"] = (
                "The rewrite failed unexpectedly. Please review the operation log."
                if payload.workspace_mode == "en"
                else "重寫工作發生未預期錯誤，請查看運作日志。"
            )
            job["status"] = "failed"
            import logging
            logging.getLogger("uvicorn.error").exception(
                "Rewrite job %s failed unexpectedly", job_id
            )
        else:
            job["status"] = "completed"
            job["partial_output"] = job["result"].rewritten_article

    @app.post(
        "/api/rewrite/jobs",
        response_model=RewriteJobAccepted,
        status_code=202,
    )
    async def create_rewrite_job(payload: RewriteRequest):
        ensure_api_configured(payload)
        try:
            validate_request(payload, active_settings.max_input_chars)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        active_jobs = sum(
            job["status"] in {"queued", "running"}
            for job in rewrite_jobs.values()
        )
        if active_jobs >= 3:
            raise HTTPException(
                status_code=429,
                detail=(
                    "Too many rewrite jobs are already running."
                    if payload.workspace_mode == "en"
                    else "目前已有多個重寫工作正在執行，請稍後再試。"
                ),
            )
        if len(rewrite_jobs) >= 100:
            for existing_id in list(rewrite_jobs):
                if rewrite_jobs[existing_id]["status"] in {"completed", "failed"}:
                    rewrite_jobs.pop(existing_id)
                if len(rewrite_jobs) < 100:
                    break

        job_id = uuid4().hex
        rewrite_jobs[job_id] = {
            "status": "queued",
            "workspace_mode": payload.workspace_mode,
            "operation_logs": [],
            "partial_output": "",
            "result": None,
            "error": None,
        }
        task = asyncio.create_task(run_rewrite_job(job_id, payload))
        rewrite_tasks.add(task)
        task.add_done_callback(rewrite_tasks.discard)
        return RewriteJobAccepted(job_id=job_id)

    @app.get("/api/rewrite/jobs/{job_id}", response_model=RewriteJobStatus)
    async def get_rewrite_job(job_id: str):
        job = rewrite_jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="重寫工作不存在或服務已重啟。")

        # 輪詢時截斷 intermediate_article 以節省帶寬；completed 才返回完整內容
        is_completed = job["status"] == "completed"
        safe_logs: list[dict] = []
        for entry in job["operation_logs"]:
            entry_copy = dict(entry)
            if not is_completed and entry_copy.get("intermediate_article"):
                # 保留 preview 供前端顯示摘要；卸載完整文章
                entry_copy["intermediate_article"] = None
            safe_logs.append(entry_copy)

        return RewriteJobStatus(
            job_id=job_id,
            workspace_mode=job["workspace_mode"],
            status=job["status"],
            operation_logs=safe_logs,
            partial_output=job["partial_output"],
            result=job["result"],
            error=job["error"],
        )

    @app.post(
        "/api/deepseek/test",
        response_model=DeepSeekConnectionTestResponse,
    )
    async def test_deepseek_connection(payload: DeepSeekConnectionTestRequest):
        english = payload.workspace_mode == "en"
        if not active_settings.api_key and not (payload.api_key or "").strip():
            raise HTTPException(
                status_code=503,
                detail=(
                    "DEEPSEEK_API_KEY is not configured."
                    if english
                    else "尚未設定 DEEPSEEK_API_KEY。"
                ),
            )
        try:
            selected_client = _client_for(payload.api_key)
            temporary_client = selected_client is not client
            try:
                duration_ms = await selected_client.ping(payload.workspace_mode)
            finally:
                if temporary_client:
                    await selected_client.aclose()
        except DeepSeekError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return DeepSeekConnectionTestResponse(
            duration_ms=duration_ms,
            message=(
                "DeepSeek is connected."
                if english
                else "DeepSeek 連線正常。"
            ),
        )

    @app.post(
        "/api/zhipu/test",
        response_model=ZhipuConnectionTestResponse,
    )
    async def test_zhipu_connection(payload: ZhipuConnectionTestRequest):
        english = payload.workspace_mode == "en"
        if glm_client is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "ZHIPU_API_KEY is not configured."
                    if english
                    else "尚未設定 ZHIPU_API_KEY。"
                ),
            )
        try:
            duration_ms = await glm_client.ping(payload.workspace_mode)
        except DeepSeekError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return ZhipuConnectionTestResponse(
            duration_ms=duration_ms,
            message=(
                "Zhipu (GLM) is connected."
                if english
                else "智譜（GLM）連線正常。"
            ),
        )

    @app.post(
        "/api/siliconflow/test",
        response_model=SiliconFlowConnectionTestResponse,
    )
    async def test_siliconflow_connection(payload: SiliconFlowConnectionTestRequest):
        english = payload.workspace_mode == "en"
        if sf_client is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "SILICONFLOW_API_KEY is not configured."
                    if english
                    else "尚未設定 SILICONFLOW_API_KEY。"
                ),
            )
        try:
            duration_ms = await sf_client.ping(payload.workspace_mode)
        except DeepSeekError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return SiliconFlowConnectionTestResponse(
            duration_ms=duration_ms,
            message=(
                "SiliconFlow (Qwen) is connected."
                if english
                else "硅基流動（Qwen）連線正常。"
            ),
        )

    @app.post(
        "/api/volcengine/test",
        response_model=VolcengineConnectionTestResponse,
    )
    async def test_volcengine_connection(payload: VolcengineConnectionTestRequest):
        english = payload.workspace_mode == "en"
        if vc_client is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "VOLCENGINE_API_KEY is not configured."
                    if english
                    else "尚未設定 VOLCENGINE_API_KEY。"
                ),
            )
        try:
            duration_ms = await vc_client.ping(payload.workspace_mode)
        except DeepSeekError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return VolcengineConnectionTestResponse(
            duration_ms=duration_ms,
            message=(
                "Volcengine (Doubao) is connected."
                if english
                else "火山引擎（豆包）連線正常。"
            ),
        )

    @app.get("/api/history")
    async def list_history():
        return history.list()

    @app.get("/api/history/{record_id}")
    async def get_history(record_id: int):
        item = history.get(record_id)
        if item is None:
            raise HTTPException(status_code=404, detail="歷史記錄不存在。")
        return item

    @app.delete("/api/history/{record_id}")
    async def delete_history(record_id: int):
        if not history.delete(record_id):
            raise HTTPException(status_code=404, detail="歷史記錄不存在。")
        return {"deleted": True}

    @app.delete("/api/history")
    async def delete_all_history():
        return {"deleted": history.delete_all()}

    @app.get(
        "/api/style-profiles",
        response_model=list[StyleProfileSummary],
    )
    async def list_style_profiles(
        workspace_mode: Literal["zh", "en"] | None = None,
    ):
        return history.list_style_profiles(workspace_mode)

    @app.get(
        "/api/style-profiles/{profile_id}",
        response_model=StyleProfileDetail,
    )
    async def get_style_profile(profile_id: int):
        item = history.get_style_profile(profile_id)
        if item is None:
            raise HTTPException(status_code=404, detail="風格檔案不存在。")
        return item

    @app.delete("/api/style-profiles/{profile_id}")
    async def delete_style_profile(profile_id: int):
        if not history.delete_style_profile(profile_id):
            raise HTTPException(status_code=404, detail="風格檔案不存在。")
        return {"deleted": True}

    @app.delete("/api/style-profiles")
    async def delete_all_style_profiles():
        return {"deleted": history.delete_all_style_profiles()}

    return app


app = create_app()
