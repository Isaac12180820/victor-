from __future__ import annotations

import json
from time import perf_counter
from typing import Any, Callable

import httpx

from .config import Settings
from .deepseek import DeepSeekError, append_operation_log


class VolcengineClient:
    """Mirrors :class:`DeepSeekClient` so service.py uses duck-typing.

    When ``VOLCENGINE_API_KEY`` is absent this client is never instantiated;
    ``_select_client()`` gracefully falls back to the DeepSeek primary.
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
                timeout=self.settings.volcengine_timeout_seconds,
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
        except DeepSeekError:
            raise
        except Exception as exc:
            raise DeepSeekError(
                f"Volcengine ping failed: {exc}" if english else f"火山引擎 ping 失敗：{exc}",
                api_status="PING ERROR",
            ) from exc
        _ = result  # {"reply": "hi"}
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
        stage: str = "火山引擎 呼叫",
        operation_logs: list[dict[str, Any]] | None = None,
        workspace_mode: str = "zh",
    ) -> dict[str, Any]:
        english = workspace_mode == "en"
        last_error: Exception | None = None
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
                    thinking=thinking,
                    max_tokens=max_tokens,
                    stream=stream,
                    on_delta=on_delta,
                    workspace_mode=workspace_mode,
                )
                if not isinstance(result, dict):
                    raise ValueError(
                        "The Volcengine JSON root is not an object."
                        if english
                        else "火山引擎 JSON 頂層不是物件"
                    )
                append_operation_log(
                    operation_logs,
                    stage=stage,
                    api_status="HTTP 200",
                    duration_ms=round((perf_counter() - started) * 1000),
                    retry=attempt,
                    message=(
                        "Volcengine API call succeeded and returned valid JSON."
                        if english
                        else "火山引擎 API 呼叫成功，已取得有效 JSON。"
                    ),
                    model=model or self.settings.volcengine_model,
                    usage=usage,
                )
                return result
            except (ValueError, json.JSONDecodeError) as exc:
                last_error = exc
                will_retry = attempt == 0
                append_operation_log(
                    operation_logs,
                    stage=stage,
                    api_status="HTTP 200 / INVALID JSON" if english else "HTTP 200 / JSON 無效",
                    duration_ms=round((perf_counter() - started) * 1000),
                    retry=attempt,
                    level="warning" if will_retry else "error",
                    message=(
                        "The model response was invalid; retrying once."
                        if will_retry
                        else "The model still returned invalid JSON after retrying."
                    ) if english else (
                        "模型回應格式無效，將重試一次。"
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

    @staticmethod
    def _normalize_usage(usage: dict[str, Any]) -> dict[str, Any]:
        """Translate Responses API token keys to the standard log keys
        expected by :func:`append_operation_log`."""
        result: dict[str, Any] = {}
        for api_key, log_key in (
            ("input_tokens", "prompt_tokens"),
            ("output_tokens", "completion_tokens"),
            ("cache_read_input_tokens", "prompt_cache_hit_tokens"),
            ("cache_creation_input_tokens", "prompt_cache_miss_tokens"),
        ):
            value = usage.get(api_key)
            if isinstance(value, int) and value >= 0:
                result[log_key] = value
        return result

    @staticmethod
    def _extract_text(output: list[dict[str, Any]], english: bool) -> str:
        """Walk the Responses API *output* array and return the first
        ``output_text`` string found inside a ``message`` item."""
        for item in output:
            if item.get("type") != "message":
                continue
            role = item.get("role", "")
            if role not in ("assistant", ""):
                continue
            for block in item.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "output_text":
                    text = block.get("text", "")
                    if text and text.strip():
                        return text
        raise ValueError(
            "The model returned empty content"
            if english
            else "模型傳回空白內容"
        )

    async def _request(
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
        workspace_mode: str = "zh",
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        english = workspace_mode == "en"

        # ── Convert Chat Completions messages → Responses API input ──
        # The Responses API accepts system / user / assistant roles directly
        # inside the ``input`` array.  ``instructions`` and ``response_format``
        # are NOT supported by this endpoint.
        input_items: list[dict[str, Any]] = [
            {"role": m["role"], "content": m["content"]} for m in messages
        ]

        headers = {
            "Authorization": f"Bearer {self.settings.volcengine_api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model or self.settings.volcengine_model,
            "input": input_items,
            "temperature": temperature,
            "stream": stream,
        }
        # NOTE: The Volcengine Responses API does NOT support
        # frequency_penalty or presence_penalty — silently skip them.
        if top_p < 1.0:
            payload["top_p"] = top_p
        if thinking is not None:
            payload["thinking"] = {
                "type": "enabled" if thinking else "disabled"
            }
        if max_tokens is not None:
            payload["max_output_tokens"] = max(1, max_tokens)

        try:
            if stream:
                fragments: list[str] = []
                streamed_usage: dict[str, Any] = {}
                async with self._client().stream(
                    "POST",
                    f"{self.settings.volcengine_base_url}/responses",
                    headers=headers,
                    json=payload,
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line or line.startswith(":"):
                            continue
                        # Responses API SSE: "data: <json>" or
                        # "event: <name>\ndata: <json>"
                        if line.startswith("event:"):
                            continue  # event-type line — payload follows
                        if not line.startswith("data:"):
                            continue
                        event_data = line[len("data:"):].strip()
                        if event_data == "[DONE]":
                            break
                        try:
                            event = json.loads(event_data)
                        except json.JSONDecodeError:
                            continue
                        # Capture usage from any event that carries it.
                        usage = event.get("usage")
                        if isinstance(usage, dict):
                            streamed_usage = usage
                        # ── Delta text (responses API stream) ──
                        delta = event.get("delta")
                        if isinstance(delta, str) and delta:
                            fragments.append(delta)
                            if on_delta is not None:
                                on_delta(delta)
                        # ── Also try output_text.content parts ──
                        content_parts = event.get("content")
                        if isinstance(content_parts, list):
                            for part in content_parts:
                                if isinstance(part, dict) and part.get("type") == "output_text":
                                    text_part = part.get("text", "")
                                    if text_part:
                                        fragments.append(text_part)
                                        if on_delta is not None:
                                            on_delta(text_part)
                body: dict[str, Any] = {
                    "output": [{
                        "type": "message",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": "".join(fragments)}],
                    }],
                    "usage": streamed_usage,
                }
            else:
                resp = await self._client().post(
                    f"{self.settings.volcengine_base_url}/responses",
                    headers=headers,
                    json=payload,
                )
                resp.raise_for_status()
                body = resp.json()
        except httpx.TimeoutException as exc:
            raise DeepSeekError(
                "The Volcengine request timed out. Please try again later."
                if english
                else "火山引擎請求逾時，請稍後再試。",
                api_status="TIMEOUT",
            ) from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 401:
                message = (
                    "The Volcengine API key is invalid or lacks permission."
                    if english
                    else "火山引擎 API 金鑰無效或沒有權限。"
                )
            elif status == 429:
                message = (
                    "Too many Volcengine requests or insufficient quota. Please try again later."
                    if english
                    else "火山引擎請求過於頻繁或額度不足，請稍後再試。"
                )
            else:
                message = (
                    f"Volcengine API returned an error (HTTP {status})."
                    if english
                    else f"火山引擎 API 傳回錯誤（HTTP {status}）。"
                )
            raise DeepSeekError(message, api_status=f"HTTP {status}") from exc
        except httpx.RequestError as exc:
            raise DeepSeekError(
                "Unable to connect to the Volcengine API. Check the network, proxy and endpoint."
                if english
                else "無法連線至火山引擎 API，請檢查網路、代理伺服器與介面位址。",
                api_status="CONNECTION ERROR",
            ) from exc

        # ── Parse Responses API body ──
        try:
            output: list[dict[str, Any]] = body.get("output") or []
            content = self._extract_text(output, english)
            raw_usage = body.get("usage")
            usage = self._normalize_usage(raw_usage) if isinstance(raw_usage, dict) else {}
            return json.loads(content), usage
        except (KeyError, IndexError, TypeError) as exc:
            raise DeepSeekError(
                "Volcengine returned an unrecognisable response structure."
                if english
                else "火山引擎傳回了無法辨識的回應結構。",
                api_status="HTTP 200 / RESPONSE ERROR" if english else "HTTP 200 / 回應錯誤",
            ) from exc
        # json.JSONDecodeError intentionally NOT caught here —
        # let it propagate to complete_json() for retry logic.
