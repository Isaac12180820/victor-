from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from app.config import Settings


ProcessingMode = Literal[
    "turbo",
    "fast_reproduce",
    "standard_reproduce",
    "standard_stealth",
    "strong_stealth",
    "brute_force",
    "test_mode_1",
    "test_mode_2",
]

Provider = Literal["deepseek", "volcengine", "zhipu", "siliconflow"]

# Human-readable provider labels for error messages.
_PROVIDER_LABEL: dict[Provider, str] = {
    "deepseek": "DeepSeek",
    "volcengine": "Volcengine（火山引擎）",
    "zhipu": "GLM（智譜）",
    "siliconflow": "SiliconFlow（硅基流動）",
}

# Environment variable key for each provider's API key.
_PROVIDER_KEY_ENV: dict[Provider, str] = {
    "deepseek": "DEEPSEEK_API_KEY",
    "volcengine": "VOLCENGINE_API_KEY",
    "zhipu": "ZHIPU_API_KEY",
    "siliconflow": "SILICONFLOW_API_KEY",
}

# Settings attribute name for each provider's API key.
_PROVIDER_KEY_ATTR: dict[Provider, str] = {
    "deepseek": "api_key",
    "volcengine": "volcengine_api_key",
    "zhipu": "zhipu_api_key",
    "siliconflow": "siliconflow_api_key",
}


@dataclass(frozen=True)
class ModePolicy:
    name: ProcessingMode
    reproduction: bool
    style_model: Literal["light", "primary"]
    rewrite_model: Literal["light", "primary"]
    thinking_enabled: bool
    evaluation: Literal["never", "uncertain", "always"]
    repair: Literal["never", "critical", "standard"]
    auto_reuse_style_profile: bool
    allow_cross_model_humanization: bool
    allow_imperfection_injection: bool
    # ── 跨 Provider 指紋混合 ──
    evaluation_provider: Provider = "deepseek"
    evasion_provider: Provider = "deepseek"
    humanization_provider: Provider = "deepseek"
    disruption_provider: Provider = "deepseek"
    injection_provider: Provider = "deepseek"
    sweep_provider: Provider = "deepseek"
    audit_provider: Provider = "deepseek"
    # ── Brute force 翻譯鏈路由 ──
    _translation_chain_providers: tuple[Provider, ...] = field(
        default=("deepseek", "zhipu", "volcengine"), repr=False,
    )

    def required_providers(self) -> frozenset[Provider]:
        """Return the set of providers this mode requires API keys for."""
        providers: set[Provider] = {"deepseek"}  # always needed for base rewrite

        if self.name == "brute_force":
            providers.update(self._translation_chain_providers)
            return frozenset(providers)

        for attr in (
            "evaluation_provider",
            "evasion_provider",
            "humanization_provider",
            "disruption_provider",
            "injection_provider",
            "sweep_provider",
            "audit_provider",
        ):
            p: Provider = getattr(self, attr)  # type: ignore[assignment]
            if p != "deepseek":
                providers.add(p)

        return frozenset(providers)

    def required_provider_labels(self) -> dict[Provider, str]:
        """Human-readable labels for required providers."""
        return {p: _PROVIDER_LABEL[p] for p in self.required_providers()}


_POLICIES: dict[ProcessingMode, ModePolicy] = {
    "turbo": ModePolicy(
        name="turbo",
        reproduction=True,
        style_model="light",
        rewrite_model="light",
        thinking_enabled=False,
        evaluation="never",
        repair="never",
        auto_reuse_style_profile=True,
        allow_cross_model_humanization=False,
        allow_imperfection_injection=False,
    ),
    "fast_reproduce": ModePolicy(
        name="fast_reproduce",
        reproduction=True,
        style_model="light",
        rewrite_model="light",
        thinking_enabled=False,
        evaluation="never",
        repair="critical",
        auto_reuse_style_profile=True,
        allow_cross_model_humanization=False,
        allow_imperfection_injection=False,
    ),
    "standard_reproduce": ModePolicy(
        name="standard_reproduce",
        reproduction=True,
        style_model="light",
        rewrite_model="primary",
        thinking_enabled=False,
        evaluation="uncertain",
        repair="standard",
        auto_reuse_style_profile=False,
        allow_cross_model_humanization=False,
        allow_imperfection_injection=False,
    ),
    # Deprecated — archived from UI dropdown as of 2026-07.
    # Kept for history backward compat; mapped to test_mode_2 via policy_for().
    "standard_stealth": ModePolicy(
        name="standard_stealth",
        reproduction=False,
        style_model="primary",
        rewrite_model="light",  # v4-flash — fast pipeline, decent quality
        thinking_enabled=False,
        evaluation="always",
        repair="standard",
        auto_reuse_style_profile=False,
        allow_cross_model_humanization=True,
        allow_imperfection_injection=True,
        # Three-model fingerprint (DS + GLM + Doubao)
        # DeepSeek: evaluation + repair + humanization — quality-critical
        # GLM: evasion — cross-model fingerprint, one task only
        # Doubao: disruption, injection, sweep, audit
        evaluation_provider="deepseek",
        evasion_provider="zhipu",
        humanization_provider="deepseek",
        disruption_provider="volcengine",
        injection_provider="volcengine",
        sweep_provider="volcengine",
        audit_provider="volcengine",
    ),
    # Deprecated — archived from UI dropdown as of 2026-07.
    # Kept for history backward compat; mapped to test_mode_2 via policy_for().
    "strong_stealth": ModePolicy(
        name="strong_stealth",
        reproduction=False,
        style_model="primary",
        rewrite_model="primary",  # v4-pro — deeper rewrite, higher quality
        thinking_enabled=False,
        evaluation="always",
        repair="standard",
        auto_reuse_style_profile=False,
        allow_cross_model_humanization=True,
        allow_imperfection_injection=True,
        # Three-model fingerprint (DS + GLM + Doubao)
        # DeepSeek: evaluation + repair + humanization — quality-critical
        # GLM: evasion — cross-model fingerprint, one task only
        # Doubao: disruption, injection, sweep, audit
        evaluation_provider="deepseek",
        evasion_provider="zhipu",
        humanization_provider="deepseek",
        disruption_provider="volcengine",
        injection_provider="volcengine",
        sweep_provider="volcengine",
        audit_provider="volcengine",
    ),
    "brute_force": ModePolicy(
        name="brute_force",
        reproduction=False,
        style_model="light",
        rewrite_model="light",
        thinking_enabled=False,
        evaluation="never",
        repair="never",
        auto_reuse_style_profile=True,
        allow_cross_model_humanization=False,
        allow_imperfection_injection=False,
        # Provider fields unused — translation chain uses explicit client routing.
    ),
    "test_mode_1": ModePolicy(
        name="test_mode_1",
        reproduction=True,
        style_model="primary",
        rewrite_model="primary",
        thinking_enabled=False,
        evaluation="always",
        repair="standard",
        auto_reuse_style_profile=False,
        allow_cross_model_humanization=False,
        allow_imperfection_injection=False,
        # Single-provider (DeepSeek only) — Humanizer-zh rewrite only,
        # no cross-model fingerprint mixing.
        evaluation_provider="deepseek",
        evasion_provider="deepseek",
        humanization_provider="deepseek",
        disruption_provider="deepseek",
        injection_provider="deepseek",
        sweep_provider="deepseek",
        audit_provider="deepseek",
    ),
    "test_mode_2": ModePolicy(
        name="test_mode_2",
        reproduction=True,
        style_model="primary",
        rewrite_model="primary",
        thinking_enabled=False,
        evaluation="always",
        repair="standard",
        auto_reuse_style_profile=False,
        allow_cross_model_humanization=True,
        allow_imperfection_injection=True,
        # Three-model fingerprint (DS + GLM + Doubao)
        # DeepSeek: evaluation + repair + humanization — quality-critical
        # GLM: evasion — cross-model fingerprint, one task only
        # Doubao: disruption, injection, sweep, audit
        evaluation_provider="deepseek",
        evasion_provider="zhipu",
        humanization_provider="deepseek",
        disruption_provider="volcengine",
        injection_provider="volcengine",
        sweep_provider="volcengine",
        audit_provider="volcengine",
    ),
}


def policy_for(mode: ProcessingMode | str) -> ModePolicy:
    # Backwards compatibility: legacy "test_mode" → "test_mode_2"
    if mode == "test_mode":
        mode = "test_mode_2"
    # Backwards compatibility: archived modes → closest equivalent
    if mode == "standard_stealth":
        mode = "test_mode_2"
    if mode == "strong_stealth":
        mode = "test_mode_2"
    try:
        return _POLICIES[mode]  # type: ignore[index]
    except KeyError as exc:
        raise ValueError(f"Unsupported processing mode: {mode}") from exc


class ProviderCheckFailed(ValueError):
    """Raised before any API call when required providers are missing.

    The message is safe to display directly to the user — it contains no
    secrets or internal identifiers.
    """


def validate_providers(
    mode: ProcessingMode | str,
    settings: "Settings",
) -> None:
    """Check that all required API keys are configured for *mode*.

    Raises ``ProviderCheckFailed`` with a bilingual user-facing message
    when one or more required providers are missing.  This MUST be called
    **before** any API request so the user is not charged for a job that
    cannot complete.
    """
    policy = policy_for(mode)
    missing: list[str] = []
    for provider in sorted(policy.required_providers()):
        attr = _PROVIDER_KEY_ATTR.get(provider)
        if attr is None:
            continue
        if not getattr(settings, attr, "").strip():
            env_var = _PROVIDER_KEY_ENV.get(provider, provider.upper())
            label = _PROVIDER_LABEL.get(provider, provider)
            missing.append(f"  • {label} — 環境變數 {env_var} 未設定 / missing")

    if not missing:
        return

    provider_list = "\n".join(missing)
    raise ProviderCheckFailed(
        f"無法啟動「{policy.name}」模式，缺少必要的 API 金鑰：\n"
        f"{provider_list}\n\n"
        f"請在 .env 檔案中設定上述金鑰後重新啟動伺服器。\n"
        f"目前尚未呼叫任何 API，不會扣除額度。\n"
        f"\n"
        f"Cannot start \"{policy.name}\" — required API keys are missing:\n"
        f"{provider_list}\n\n"
        f"Add the keys to your .env file and restart the server.\n"
        f"No API calls have been made; no quota has been consumed."
    )


def output_token_budget(character_count: int, output_language: str) -> int:
    """Return a bounded output allowance sized for a full-length JSON rewrite."""
    token_ratio = 0.75 if output_language.startswith("zh-") else 0.45
    estimated = round(max(0, character_count) * token_ratio) + 2_048
    return max(2_048, min(65_536, estimated))
