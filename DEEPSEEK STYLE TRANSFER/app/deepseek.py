from __future__ import annotations

import json
from datetime import datetime, timezone
from time import perf_counter
from typing import Any, Callable

import httpx

from .config import Settings


class DeepSeekError(RuntimeError):
    def __init__(self, message: str, *, api_status: str = "ERROR") -> None:
        super().__init__(message)
        self.api_status = api_status


def append_operation_log(
    logs: list[dict[str, Any]] | None,
    *,
    stage: str,
    api_status: str,
    duration_ms: int,
    message: str,
    retry: int = 0,
    level: str = "info",
    model: str | None = None,
    usage: dict[str, Any] | None = None,
    intermediate_article: str | None = None,
) -> None:
    if logs is None:
        return
    item: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "stage": stage,
        "api_status": api_status,
        "duration_ms": max(0, duration_ms),
        "retry": retry,
        "level": level,
        "message": message,
    }
    if model:
        item["model"] = model
    if intermediate_article is not None:
        item["intermediate_article"] = intermediate_article
        # 前 120 字預覽，避免輪詢帶寬過大
        item["intermediate_article_preview"] = intermediate_article[:120]
    if usage:
        usage_fields = {
            "prompt_tokens": "prompt_tokens",
            "completion_tokens": "completion_tokens",
            "cache_hit_tokens": "prompt_cache_hit_tokens",
            "cache_miss_tokens": "prompt_cache_miss_tokens",
        }
        for log_key, api_key in usage_fields.items():
            value = usage.get(api_key)
            if isinstance(value, int) and value >= 0:
                item[log_key] = value
    logs.append(item)


class DeepSeekClient:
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
                timeout=self.settings.request_timeout_seconds,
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
                "DeepSeek connected, but the test response was invalid."
                if english
                else "DeepSeek 已連線，但測試回應格式無效。",
                api_status="HTTP 200 / RESPONSE ERROR" if english else "HTTP 200 / 回應錯誤",
            ) from exc
        return round((perf_counter() - started) * 1000)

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
        stage: str = "DeepSeek 呼叫",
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
                        "The model JSON root is not an object."
                        if english
                        else "模型 JSON 頂層不是物件"
                    )
                append_operation_log(
                    operation_logs,
                    stage=stage,
                    api_status="HTTP 200",
                    duration_ms=round((perf_counter() - started) * 1000),
                    retry=attempt,
                    message=(
                        "DeepSeek API call succeeded and returned valid JSON."
                        if english
                        else "DeepSeek API 呼叫成功，已取得有效 JSON。"
                    ),
                    model=model or self.settings.model,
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
        headers = {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": model or self.settings.model,
            "messages": messages,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "stream": False,
        }
        if frequency_penalty:
            payload["frequency_penalty"] = frequency_penalty
        if presence_penalty:
            payload["presence_penalty"] = presence_penalty
        if top_p < 1.0:
            payload["top_p"] = top_p
        if thinking is not None:
            payload["thinking"] = {
                "type": "enabled" if thinking else "disabled"
            }
        if max_tokens is not None:
            payload["max_tokens"] = max(1, max_tokens)
        payload["stream"] = stream
        try:
            if stream:
                fragments: list[str] = []
                streamed_usage: dict[str, Any] = {}
                async with self._client().stream(
                    "POST",
                    f"{self.settings.base_url}/chat/completions",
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
                    "choices": [{
                        "message": {"content": "".join(fragments)}
                    }],
                    "usage": streamed_usage,
                }
            else:
                response = await self._client().post(
                    f"{self.settings.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                body = response.json()
        except httpx.TimeoutException as exc:
            raise DeepSeekError(
                "The DeepSeek request timed out. Please try again later."
                if english
                else "DeepSeek 請求逾時，請稍後再試。",
                api_status="TIMEOUT",
            ) from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 401:
                message = (
                    "The DeepSeek API key is invalid or lacks permission."
                    if english
                    else "DeepSeek API 金鑰無效或沒有權限。"
                )
            elif status == 429:
                message = (
                    "Too many DeepSeek requests or insufficient quota. Please try again later."
                    if english
                    else "DeepSeek 請求過於頻繁或額度不足，請稍後再試。"
                )
            else:
                message = (
                    f"DeepSeek API returned an error (HTTP {status})."
                    if english
                    else f"DeepSeek API 傳回錯誤（HTTP {status}）。"
                )
            raise DeepSeekError(message, api_status=f"HTTP {status}") from exc
        except httpx.RequestError as exc:
            raise DeepSeekError(
                "Unable to connect to the DeepSeek API. Check the network, proxy and endpoint."
                if english
                else "無法連線至 DeepSeek API，請檢查網路、代理伺服器與介面位址。",
                api_status="CONNECTION ERROR",
            ) from exc

        try:
            content = body["choices"][0]["message"]["content"]
            if not content or not content.strip():
                raise ValueError("The model returned empty content" if english else "模型傳回空白內容")
            usage = body.get("usage")
            return json.loads(content), usage if isinstance(usage, dict) else {}
        except (KeyError, IndexError, TypeError) as exc:
            raise DeepSeekError(
                "DeepSeek returned an unrecognisable response structure."
                if english
                else "DeepSeek 傳回了無法辨識的回應結構。",
                api_status="HTTP 200 / RESPONSE ERROR" if english else "HTTP 200 / 回應錯誤",
            ) from exc
