from __future__ import annotations

import json
from time import perf_counter
from typing import Any, Callable

import httpx

from .config import Settings
from .deepseek import DeepSeekError, append_operation_log


class SiliconFlowClient:
    """OpenAI-compatible client for SiliconFlow (硅基流动).

    Mirrors :class:`DeepSeekClient` and :class:`ZhipuClient` so
    ``service.py`` uses duck-typing across all three providers.

    SiliconFlow provides 100+ models including Qwen3.6-27B with a
    generous free tier (10M tokens on signup).  Their endpoint at
    ``https://api.siliconflow.cn/v1`` is fully OpenAI-compatible
    and supports ``frequency_penalty``, ``presence_penalty`` and
    ``response_format``.
    """

    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.transport = transport
        self._http_client: httpx.AsyncClient | None = None

    def _client(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=self.settings.siliconflow_timeout_seconds,
                transport=self.transport,
            )
        return self._http_client

    async def aclose(self) -> None:
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()

    async def ping(self, workspace_mode: str = "zh") -> int:
        """Make one minimal model call and return its wall-clock duration."""
        english = workspace_mode == "en"
        started = perf_counter()
        try:
            result, _usage = await self._request(
                [
                    {
                        "role": "system",
                        "content": 'Reply only with a JSON object: {"reply":"hi"}.',
                    },
                    {"role": "user", "content": "hi"},
                ],
                temperature=0,
                workspace_mode=workspace_mode,
            )
            if not isinstance(result.get("reply"), str):
                raise ValueError("missing reply")
        except (ValueError, json.JSONDecodeError) as exc:
            raise DeepSeekError(
                "SiliconFlow connected, but the test response was invalid."
                if english
                else "硅基流動已連線，但測試回應格式無效。",
                api_status="HTTP 200 / RESPONSE ERROR"
                if english
                else "HTTP 200 / 回應錯誤",
            ) from exc
        return round((perf_counter() - started) * 1000)

    # ── public API (mirrors DeepSeekClient.complete_json exactly) ──────────

    async def complete_json(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        model: str | None = None,
        frequency_penalty: float = 0.0,
        presence_penalty: float = 0.0,
        top_p: float = 1.0,
        thinking: bool | None = None,
        max_tokens: int | None = None,
        stream: bool = False,
        on_delta: Callable[[str], None] | None = None,
        stage: str = "硅基流動 呼叫",
        operation_logs: list[dict[str, Any]] | None = None,
        workspace_mode: str = "zh",
    ) -> dict[str, Any]:
        english = workspace_mode == "en"
        last_error: Exception | None = None
        json_mode = True
        for attempt in range(2):
            started = perf_counter()
            try:
                result, usage = await self._request(
                    messages,
                    temperature=temperature,
                    model=model,
                    frequency_penalty=frequency_penalty,
                    presence_penalty=presence_penalty,
                    top_p=top_p,
                    max_tokens=max_tokens,
                    stream=stream,
                    on_delta=on_delta,
                    workspace_mode=workspace_mode,
                    json_mode=json_mode,
                )
                if not isinstance(result, dict):
                    raise ValueError(
                        "The SiliconFlow JSON root is not an object."
                        if english
                        else "硅基流動 JSON 頂層不是物件"
                    )
                append_operation_log(
                    operation_logs,
                    stage=stage,
                    api_status="HTTP 200",
                    duration_ms=round((perf_counter() - started) * 1000),
                    retry=attempt,
                    message=(
                        "SiliconFlow API call succeeded and returned valid JSON."
                        if english
                        else "硅基流動 API 呼叫成功，已取得有效 JSON。"
                    ),
                    model=model or self.settings.siliconflow_model,
                    usage=usage,
                )
                return result
            except (ValueError, json.JSONDecodeError) as exc:
                last_error = exc
                will_retry = attempt == 0
                if will_retry:
                    json_mode = False
                append_operation_log(
                    operation_logs,
                    stage=stage,
                    api_status=(
                        "HTTP 200 / INVALID JSON" if english else "HTTP 200 / JSON 無效"
                    ),
                    duration_ms=round((perf_counter() - started) * 1000),
                    retry=attempt,
                    level="warning" if will_retry else "error",
                    message=(
                        (
                            "The model response was invalid; "
                            "retrying without JSON mode."
                        )
                        if will_retry
                        else "The model still returned invalid JSON after retrying."
                    )
                    if english
                    else (
                        "模型回應格式無效，將關閉 JSON 模式重試。"
                        if will_retry
                        else "模型重試後仍未傳回有效 JSON。"
                    ),
                )
            except DeepSeekError as exc:
                append_operation_log(
                    operation_logs,
                    stage=stage,
                    api_status=exc.api_status,
                    duration_ms=round((perf_counter() - started) * 1000),
                    retry=attempt,
                    level="error",
                    message=str(exc),
                )
                raise
        raise DeepSeekError(
            "The model returned empty or invalid JSON twice. Please try again later."
            if english
            else "模型連續兩次傳回空白或無效 JSON，請稍後再試。",
            api_status="HTTP 200 / INVALID JSON" if english else "HTTP 200 / JSON 無效",
        ) from last_error

    # ── internal ───────────────────────────────────────────────────────────

    async def _request(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        model: str | None = None,
        frequency_penalty: float = 0.0,
        presence_penalty: float = 0.0,
        top_p: float = 1.0,
        max_tokens: int | None = None,
        stream: bool = False,
        on_delta: Callable[[str], None] | None = None,
        workspace_mode: str = "zh",
        json_mode: bool = True,
        _thinking: bool | None = None,  # ignored — Qwen doesn't use it
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        english = workspace_mode == "en"
        headers = {
            "Authorization": f"Bearer {self.settings.siliconflow_api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model or self.settings.siliconflow_model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        # SiliconFlow supports both penalty parameters — pass them through.
        if frequency_penalty:
            payload["frequency_penalty"] = frequency_penalty
        if presence_penalty:
            payload["presence_penalty"] = presence_penalty
        if top_p < 1.0:
            payload["top_p"] = top_p
        if max_tokens is not None:
            payload["max_tokens"] = max(1, max_tokens)
        payload["stream"] = stream
        try:
            if stream:
                fragments: list[str] = []
                streamed_usage: dict[str, Any] = {}
                async with self._client().stream(
                    "POST",
                    f"{self.settings.siliconflow_base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line or line.startswith(":"):
                            continue
                        if not line.startswith("data:"):
                            continue
                        event_data = line[5:].strip()
                        if event_data == "[DONE]":
                            break
                        event = json.loads(event_data)
                        usage = event.get("usage")
                        if isinstance(usage, dict):
                            streamed_usage = usage
                        choices = event.get("choices")
                        if not isinstance(choices, list) or not choices:
                            continue
                        delta = choices[0].get("delta")
                        content_delta = (
                            delta.get("content")
                            if isinstance(delta, dict)
                            else None
                        )
                        if isinstance(content_delta, str) and content_delta:
                            fragments.append(content_delta)
                            if on_delta is not None:
                                on_delta(content_delta)
                body = {
                    "choices": [{"message": {"content": "".join(fragments)}}],
                    "usage": streamed_usage,
                }
            else:
                response = await self._client().post(
                    f"{self.settings.siliconflow_base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                body = response.json()
        except httpx.TimeoutException as exc:
            raise DeepSeekError(
                "The SiliconFlow request timed out. Please try again later."
                if english
                else "硅基流動請求逾時，請稍後再試。",
                api_status="TIMEOUT",
            ) from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 401:
                message = (
                    "The SiliconFlow API key is invalid or lacks permission."
                    if english
                    else "硅基流動 API 金鑰無效或沒有權限。"
                )
            elif status == 429:
                message = (
                    "Too many SiliconFlow requests or rate-limited. "
                    "Please try again later."
                    if english
                    else "硅基流動請求過於頻繁或已達速率限制，請稍後再試。"
                )
            elif status == 402:
                message = (
                    "SiliconFlow account has insufficient balance."
                    if english
                    else "硅基流動帳戶餘額不足。"
                )
            else:
                message = (
                    f"SiliconFlow API returned an error (HTTP {status})."
                    if english
                    else f"硅基流動 API 傳回錯誤（HTTP {status}）。"
                )
            raise DeepSeekError(message, api_status=f"HTTP {status}") from exc
        except httpx.RequestError as exc:
            raise DeepSeekError(
                "Unable to connect to SiliconFlow. "
                "Check the network, proxy and endpoint."
                if english
                else "無法連線至硅基流動，請檢查網路、代理伺服器與介面位址。",
                api_status="CONNECTION ERROR",
            ) from exc

        try:
            choice = body["choices"][0]
            finish_reason = choice.get("finish_reason", "")
            content = choice["message"]["content"]
            # ── detect safety refusals ──────────────────────────────
            if finish_reason in ("sensitive", "content_filter", "safety"):
                raise DeepSeekError(
                    (
                        f"SiliconFlow content filter blocked the request "
                        f"(finish_reason={finish_reason})."
                    )
                    if english
                    else (
                        f"硅基流動內容過濾器阻擋了請求 "
                        f"(finish_reason={finish_reason})。"
                    ),
                    api_status="HTTP 200 / CONTENT FILTERED"
                    if english
                    else "HTTP 200 / 內容被過濾",
                )
            if not content or not content.strip():
                raise ValueError(
                    (
                        f"The model returned empty content "
                        f"(finish_reason={finish_reason or 'missing'})."
                    )
                    if english
                    else (
                        f"模型傳回空白內容 "
                        f"(finish_reason={finish_reason or '缺失'})。"
                    )
                )
            usage = body.get("usage")
            return json.loads(content), usage if isinstance(usage, dict) else {}
        except (KeyError, IndexError, TypeError) as exc:
            raw_preview = str(body)[:500]
            raise DeepSeekError(
                (
                    f"SiliconFlow returned an unrecognisable response structure. "
                    f"Raw: {raw_preview}"
                )
                if english
                else (
                    f"硅基流動傳回了無法辨識的回應結構。"
                    f"原始回應：{raw_preview}"
                ),
                api_status="HTTP 200 / RESPONSE ERROR"
                if english
                else "HTTP 200 / 回應錯誤",
            ) from exc
