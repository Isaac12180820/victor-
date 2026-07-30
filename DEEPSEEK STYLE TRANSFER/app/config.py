from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    # ── DeepSeek ──
    api_key: str = ""
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-v4-pro"
    light_model: str = "deepseek-v4-flash"
    # ── 火山引擎 Ark ──
    volcengine_api_key: str = ""
    volcengine_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    volcengine_model: str = "doubao-seed-evolving"
    volcengine_light_model: str = "doubao-seed-evolving"
    # ── 智譜 GLM ──
    zhipu_api_key: str = ""
    zhipu_base_url: str = "https://open.bigmodel.cn/api/paas/v4"
    zhipu_model: str = "glm-4-flash"
    zhipu_light_model: str = "glm-4-flash"
    # ── 硅基流動 SiliconFlow ──
    siliconflow_api_key: str = ""
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    siliconflow_model: str = "Qwen/Qwen3-30B-A3B-Instruct-2507"
    siliconflow_light_model: str = "Qwen/Qwen3.5-9B"
    siliconflow_timeout_seconds: float = 180.0
    volcengine_timeout_seconds: float = 180.0
    # ── 通用 ──
    request_timeout_seconds: float = 90.0
    max_input_chars: int = 50_000
    history_days: int = 30
    database_path: Path = PROJECT_ROOT / "data" / "style_transfer.db"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            api_key=os.getenv("DEEPSEEK_API_KEY", "").strip(),
            base_url=os.getenv("DEEPSEEK_BASE_URL", cls.base_url).rstrip("/"),
            model=os.getenv("DEEPSEEK_MODEL", cls.model).strip(),
            light_model=os.getenv("DEEPSEEK_LIGHT_MODEL", cls.light_model).strip(),
            volcengine_api_key=os.getenv("VOLCENGINE_API_KEY", "").strip(),
            volcengine_base_url=os.getenv(
                "VOLCENGINE_BASE_URL", cls.volcengine_base_url
            ).rstrip("/"),
            volcengine_model=os.getenv("VOLCENGINE_MODEL", cls.volcengine_model).strip(),
            volcengine_light_model=os.getenv(
                "VOLCENGINE_LIGHT_MODEL", cls.volcengine_light_model
            ).strip(),
            zhipu_api_key=os.getenv("ZHIPU_API_KEY", "").strip(),
            zhipu_base_url=os.getenv(
                "ZHIPU_BASE_URL", cls.zhipu_base_url
            ).rstrip("/"),
            zhipu_model=os.getenv("ZHIPU_MODEL", cls.zhipu_model).strip(),
            zhipu_light_model=os.getenv(
                "ZHIPU_LIGHT_MODEL", cls.zhipu_light_model
            ).strip(),
            siliconflow_api_key=os.getenv("SILICONFLOW_API_KEY", "").strip(),
            siliconflow_base_url=os.getenv(
                "SILICONFLOW_BASE_URL", cls.siliconflow_base_url
            ).rstrip("/"),
            siliconflow_model=os.getenv(
                "SILICONFLOW_MODEL", cls.siliconflow_model
            ).strip(),
            siliconflow_light_model=os.getenv(
                "SILICONFLOW_LIGHT_MODEL", cls.siliconflow_light_model
            ).strip(),
            request_timeout_seconds=float(
                os.getenv("DEEPSEEK_TIMEOUT_SECONDS", str(cls.request_timeout_seconds))
            ),
            siliconflow_timeout_seconds=float(
                os.getenv(
                    "SILICONFLOW_TIMEOUT_SECONDS",
                    str(cls.siliconflow_timeout_seconds),
                )
            ),
            volcengine_timeout_seconds=float(
                os.getenv(
                    "VOLCENGINE_TIMEOUT_SECONDS",
                    str(cls.volcengine_timeout_seconds),
                )
            ),
            max_input_chars=int(os.getenv("MAX_INPUT_CHARS", str(cls.max_input_chars))),
            history_days=int(os.getenv("HISTORY_RETENTION_DAYS", str(cls.history_days))),
            database_path=Path(
                os.getenv("DATABASE_PATH", str(PROJECT_ROOT / "data" / "style_transfer.db"))
            ),
        )
