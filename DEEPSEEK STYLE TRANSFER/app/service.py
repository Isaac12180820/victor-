from __future__ import annotations

import asyncio
import random
import re
import unicodedata
from collections import Counter
from statistics import mean, median, pstdev
from typing import Any, Callable

from .deepseek import DeepSeekClient, DeepSeekError, append_operation_log
from .exemplar_profiles import get_exemplar_profile
from .mode_policy import Provider, output_token_budget, policy_for, validate_providers
from .prompts import (
    build_audit_messages,
    build_detection_evasion_messages,
    build_evaluation_messages,
    build_humanization_messages,
    build_humanizer_rewrite_messages,
    build_humanizer_sentence_polish_messages,
    build_perplexity_disruption_messages,
    build_rule_repair_messages,
    build_rewrite_messages,
    build_style_messages,
    build_translate_en_ja_messages,
    build_translate_ja_zh_messages,
    build_translate_zh_en_final_messages,
    build_translate_zh_en_messages,
    HUMANIZER_BANNED_WORDS_ZH,
    HUMANIZER_BANNED_WORDS_EN,
)
from .schemas import RewriteRequest


# ── AI meta-response detection ─────────────────────────────────────
# Users sometimes paste articles that contain residual AI chat responses
# (apologies, corrections, acknowledgements).  These must be stripped
# before processing so they don't pollute the rewrite.

_AI_META_PATTERNS_EN: list[re.Pattern[str]] = [
    # Standalone AI‑meta paragraphs — only when bounded by \n\n on BOTH sides.
    # Rely on sentence-level patterns for AI meta merged with real text.
    re.compile(
        r"(?:^|\n\n)(?:Ah,?\s*)?[Mm]y apologies?(?:\sfor\b[^\n]{0,300}?)\n\n",
    ),
    re.compile(
        r"(?:^|\n\n)(?:I\s+)?[Aa]polog(?:y|ize|ies)(?:\sfor\b[^\n]{0,300}?)\n\n",
    ),
    # Acknowledgments / corrections
    re.compile(
        r"(?:^|\n\n)(?:You(?:'re| are)\s+(?:correct|right)|Good\s+(?:catch|point)|"
        r"Thank\s+you\s+for\b)[^\n]{0,300}?\n\n",
    ),
    # Revision markers
    re.compile(
        r"(?:^|\n\n)(?:Let\s+me\s+(?:revise|try|clarify|be\s+more|fix)|"
        r"Here(?:'s|\s+is)\s+a\s+more|I(?:'ll|\s+will)\s+(?:revise|try|fix|adjust))"
        r"[^\n]{0,300}?\n\n",
    ),
    # Meta-commentary
    re.compile(
        r"(?:^|\n\n)(?:I\s+(?:understand|see)\s+(?:now|what\s+you|your)|"
        r"Thanks?\s+for\s+(?:the\s+)?(?:clarification|correction|pointing|flagging|letting)|"
        r"That(?:'s|\s+is)\s+a?\s?(?:much\s+)?(?:better|fair|clearer))"
        r"[^\n]{0,300}?\n\n",
    ),
]

_AI_META_PATTERNS_ZH: list[re.Pattern[str]] = [
    # Standalone AI‑meta paragraphs — bounded by \n\n on BOTH sides.
    # Rely on sentence-level patterns for AI meta merged with real text.
    re.compile(
        r"(?:^|\n\n)(?:抱歉|對不起|不好意思|我的錯)(?:，|,)[^\n]{0,300}?\n\n",
    ),
    # Acknowledgments
    re.compile(
        r"(?:^|\n\n)(?:你說得對|你說的對|沒錯|確實|感謝(?:你的|您的)?(?:指正|提醒|補充|糾正))"
        r"[^\n]{0,300}?\n\n",
    ),
    # Revision markers
    re.compile(
        r"(?:^|\n\n)(?:讓我(?:重新|再|修正|調整)|我(?:重新|再|修正|調整)一下|"
        r"好的[,，]\s*(?:讓我|我來|以下))[^\n]{0,300}?\n\n",
    ),
    # Meta-commentary
    re.compile(
        r"(?:^|\n\n)(?:我(?:理解|懂|明白|知道)了|"
        r"謝謝(?:你的|您的)?(?:指正|提醒|說明|補充))"
        r"[^\n]{0,300}?\n\n",
    ),
]

# Per-sentence patterns — strip individual meta sentences even mid-paragraph
_AI_META_SENTENCE_EN = re.compile(
    r"(?:^|[.!?]\s+)"
    r"(?:Ah,?\s*my\s+apologies|I\s+apolog(?:y|ize)|You(?:'re| are)\s+(?:correct|right)|"
    r"Good\s+(?:catch|point)|Let\s+me\s+(?:revise|try|clarify|fix|be\s+more)|"
    r"Here(?:'s|\s+is)\s+a\s+(?:more|better|revised)|"
    r"I(?:'ll|\s+will)\s+(?:revise|try|fix|adjust|clarify)|"
    r"Thanks?\s+for\s+(?:the\s+)?(?:clarification|correction|pointing|flagging|letting)|"
    r"I\s+(?:understand|see)\s+(?:now|what\s+you|your)|"
    r"That(?:'s|\s+is)\s+a?\s?(?:much\s+)?(?:better|fair|clearer))"
    r"[^\n]{0,250}?(?=\n\n|$|[.!?])",  # lookahead — don't consume terminator
    re.IGNORECASE,
)

_AI_META_SENTENCE_ZH = re.compile(
    r"(?:^|[。！?]\s*)"
    r"(?:抱歉|對不起|不好意思|我的錯|"
    r"你說得對|你說的對|沒錯|確實|"
    r"感謝(?:你的|您的)?(?:指正|提醒|補充|糾正)|"
    r"讓我(?:重新|再|修正|調整)|"
    r"我(?:理解|懂|明白|知道)了|"
    r"好的[,，]\s*(?:讓我|我來|以下))"
    r"[^\n]{0,250}?(?=\n\n|$|[。！?])",  # lookahead — don't consume terminator
)


def strip_ai_meta_responses(text: str, workspace_mode: str = "zh") -> tuple[str, list[str]]:
    """Remove residual AI chat responses from user-pasted articles.

    Returns (cleaned_text, removed_snippets).  Each removed snippet is a short
    preview so the user can verify nothing important was stripped.
    """
    if not text or not text.strip():
        return text, []

    english = workspace_mode == "en"
    removed: list[str] = []
    cleaned = text

    # ── Paragraph-level: remove standalone AI‑meta paragraphs ──────────
    patterns = _AI_META_PATTERNS_EN if english else _AI_META_PATTERNS_ZH
    for pattern in patterns:
        for match in pattern.finditer(cleaned):
            snippet = match.group(0).strip()
            if len(snippet) >= 8:  # ignore trivial matches
                removed.append(
                    snippet[:120] + ("…" if len(snippet) > 120 else "")
                )
        cleaned = pattern.sub("\n\n", cleaned)

    # ── Sentence-level: strip meta sentences mid‑paragraph ─────────────
    sent_pattern = _AI_META_SENTENCE_EN if english else _AI_META_SENTENCE_ZH
    for match in sent_pattern.finditer(cleaned):
        snippet = match.group(0).strip()
        if len(snippet) >= 8 and snippet not in removed:
            removed.append(
                snippet[:120] + ("…" if len(snippet) > 120 else "")
            )
    cleaned = sent_pattern.sub("", cleaned)

    # ── Cleanup: collapse runs of blank lines & strip dangling punctuation ─
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    # Remove leading punctuation / whitespace left behind by sentence-level
    # lookahead matches (e.g. ". " at start after stripping AI sentences)
    cleaned = re.sub(r"^[.!?。！?]\s*", "", cleaned).strip()

    return cleaned, removed


NUMBER_PATTERN = re.compile(r"(?<!\w)[+-]?(?:\d[\d,，]*(?:\.\d+)?%?)(?!\w)")
URL_PATTERN = re.compile(
    r"https?://[^\s<>\]\[）)。，、；：！？“”‘’]+", re.IGNORECASE
)
DOI_PATTERN = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+\b", re.IGNORECASE)
ISBN_PATTERN = re.compile(
    r"\bISBN(?:-1[03])?\s*:?\s*(?:97[89][\s-]?)?[0-9X](?:[0-9X\s-]{8,16})\b",
    re.IGNORECASE,
)
SENTENCE_PATTERN = re.compile(r"[^。！？!?；;\n]+[。！？!?；;]?")
FULL_SENTENCE_PATTERN = re.compile(r"[^。！？!?\n]+[。！？!?]?")
TEMPLATE_PATTERN = re.compile(
    r"值得注意的是|綜上所述|總而言之|顯而易見|不可否認|毋庸置疑|毫無疑問|"
    r"在當今.{0,8}(?:時代|社會)|隨著.{0,16}(?:發展|進步)|可衡量的|可證明的|"
    r"(?:彰顯|凸顯|強調).{0,16}重要性|持續相關性|關鍵時刻|更廣泛的運動|"
    r"it is worth noting|in conclusion|to sum up|underscores? the importance|"
    r"highlights? the significance|enduring relevance|pivotal moment|broader movement",
    re.IGNORECASE,
)
AI_PATTERN_GROUPS = (
    (
        re.compile(
            r"關鍵時刻|更廣泛的運動|里程碑式|歷史性突破|時代轉折|"
            r"pivotal moment|broader movement|landmark achievement|historic breakthrough",
            re.IGNORECASE,
        ),
        "宏大但空泛的主題重要性詞語",
        "grand but unsupported significance language",
    ),
    (
        re.compile(
            r"(?:彰顯|凸顯|強調|反映).{0,20}(?:重要性|持續相關性|深遠影響)|"
            r"(?:underscores?|highlights?|reflects?).{0,30}(?:importance|significance|enduring relevance)",
            re.IGNORECASE,
        ),
        "缺乏具體證據的重要性宣稱",
        "unsupported claims of importance or continuing relevance",
    ),
    (
        re.compile(
            r"風景如畫|令人驚[嘆歎]|壯麗景色|世界級|頂尖|引領潮流|前沿|無縫|"
            r"picturesque|breathtaking vistas?|world-class|cutting-edge|state-of-the-art|seamless experience",
            re.IGNORECASE,
        ),
        "廣告式或宣傳式形容詞",
        "advertising or promotional language",
    ),
    (
        re.compile(
            r"(?:這是|以下是)(?:你|您)(?:要|所需|要求)的|作為(?:一個|一名)?\s*(?:AI|人工智能|人工智慧)|"
            r"here is (?:your|the requested)|as an ai (?:model|assistant)",
            re.IGNORECASE,
        ),
        "聊天機器人式開場或身分聲明",
        "chatbot-style opening or identity statement",
    ),
    (
        re.compile(
            r"截至我(?:最後|最近)的(?:知識|資料)(?:更新|截止)|我的知識截止|"
            r"as of my (?:last )?knowledge (?:update|cutoff)|my knowledge cutoff",
            re.IGNORECASE,
        ),
        "AI 知識截止日期聲明",
        "AI knowledge-cutoff disclaimer",
    ),
)
FORMAL_CONNECTOR_PATTERN = re.compile(
    r"因此|此外|首先|其次|再者|而且|進一步而言|綜上所述|"
    r"\b(?:moreover|furthermore|in addition|firstly|secondly|therefore|thus)\b",
    re.IGNORECASE,
)
PARAGRAPH_SUMMARY_PATTERN = re.compile(
    r"(?:這|此)(?:再次)?(?:表明|說明|凸顯|彰顯).{0,24}[。！？!?]?$|"
    r"(?:總而言之|綜上所述).{0,40}[。！？!?]?$|"
    r"(?:this|it) (?:therefore )?(?:shows|demonstrates|underscores|highlights).{0,80}[.!?]?$|"
    r"(?:in conclusion|overall|to sum up).{0,80}[.!?]?$",
    re.IGNORECASE,
)
EMOJI_PATTERN = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF]"
)
CJK_PATTERN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
LATIN_PATTERN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")
MARKDOWN_HEADING_PATTERN = re.compile(r"(?m)^[ \t]{0,3}#{1,6}[ \t]+")
MARKDOWN_FENCE_PATTERN = re.compile(
    r"(?m)^[ \t]*(?:```|~~~)(?:[A-Za-z0-9_.+-]+)?[ \t]*(?:\r?\n|$)"
)
MARKDOWN_BLOCKQUOTE_PATTERN = re.compile(r"(?m)^[ \t]{0,3}>[ \t]?")
MARKDOWN_RULE_PATTERN = re.compile(r"(?m)^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*(?:\r?\n|$)")
MARKDOWN_IMAGE_PATTERN = re.compile(r"!\[([^\]\n]*)\]\(([^)\n]+)\)")
MARKDOWN_LINK_PATTERN = re.compile(r"\[([^\]\n]+)\]\(([^)\n]+)\)")
MARKDOWN_LIST_PATTERN = re.compile(
    r"^([ \t]*)((?:[-*+]|\d+[.)]))([ \t]+)", re.MULTILINE
)
PARENTHETICAL_LATIN_TERM_PATTERN = re.compile(
    r"[（(]\s*([A-Za-z][A-Za-z0-9 .+/_-]{1,60})\s*[）)]"
)
ACRONYM_PATTERN = re.compile(r"\b[A-Z][A-Z0-9+.-]{1,14}\b")


def map_temperature(percent: int) -> float:
    if not 0 <= percent <= 100:
        raise ValueError("溫度百分比必須在 0 到 100 之間")
    return round(percent * 2 / 100, 2)


def logic_penalty_scale(logic_humanization: int) -> tuple[float, float, float]:
    """Scale token-level diversity parameters based on logic_humanization.

    Higher logic_humanization → bolder token choices:
    - frequency_penalty multiplier  1.0 → 1.40  (penalise repeated tokens)
    - presence_penalty multiplier   1.0 → 1.50  (penalise already-used tokens)
    - top_p reduction               0.0 → 0.10  (narrower nucleus = sharper contrast)

    All values stay within DeepSeek API safe ranges.
    """
    factor = logic_humanization / 100.0  # 0.0 … 1.0
    return (
        round(1.0 + factor * 0.40, 2),   # f_pen multiplier
        round(1.0 + factor * 0.50, 2),   # p_pen multiplier
        round(factor * 0.10, 2),          # top_p reduction
    )


def find_missing_numbers(source: str, rewritten: str) -> list[str]:
    target_numbers = {
        _canonical_number(item) for item in NUMBER_PATTERN.findall(rewritten)
    }
    return sorted(
        item
        for item in set(NUMBER_PATTERN.findall(source))
        if _canonical_number(item) not in target_numbers
    )


def _canonical_number(value: str) -> str:
    return value.replace(",", "").replace("，", "").lstrip("+")


def _without_identifiers(text: str) -> str:
    cleaned = text
    for pattern in (URL_PATTERN, DOI_PATTERN, ISBN_PATTERN):
        cleaned = pattern.sub(" ", cleaned)
    return cleaned


def find_added_numbers(allowed_text: str, rewritten: str) -> list[str]:
    allowed = {
        _canonical_number(item)
        for item in NUMBER_PATTERN.findall(_without_identifiers(allowed_text))
    }
    return sorted(
        {
            item
            for item in NUMBER_PATTERN.findall(_without_identifiers(rewritten))
            if _canonical_number(item) not in allowed
        }
    )


def _identifiers(text: str) -> set[str]:
    values: set[str] = set()
    for pattern in (URL_PATTERN, DOI_PATTERN, ISBN_PATTERN):
        values.update(item.rstrip(".,;:，。；：") for item in pattern.findall(text))
    return values


def find_added_identifiers(allowed_text: str, rewritten: str) -> list[str]:
    allowed = {item.casefold() for item in _identifiers(allowed_text)}
    return sorted(
        item for item in _identifiers(rewritten) if item.casefold() not in allowed
    )


def find_missing_identifiers(source: str, rewritten: str) -> list[str]:
    rewritten_identifiers = {item.casefold() for item in _identifiers(rewritten)}
    return sorted(
        item
        for item in _identifiers(source)
        if item.casefold() not in rewritten_identifiers
    )


def sanitize_plain_text(text: str) -> tuple[str, bool]:
    """Remove presentation-only Markdown without flattening paragraphs or lists."""
    original = text
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = MARKDOWN_FENCE_PATTERN.sub("", cleaned)
    cleaned = MARKDOWN_HEADING_PATTERN.sub("", cleaned)
    cleaned = MARKDOWN_BLOCKQUOTE_PATTERN.sub("", cleaned)
    cleaned = MARKDOWN_RULE_PATTERN.sub("", cleaned)
    cleaned = MARKDOWN_IMAGE_PATTERN.sub(lambda match: f"{match.group(1)}（{match.group(2)}）", cleaned)
    cleaned = MARKDOWN_LINK_PATTERN.sub(lambda match: f"{match.group(1)}（{match.group(2)}）", cleaned)
    cleaned = re.sub(r"\*\*([^*\n]+?)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"__([^_\n]+?)__", r"\1", cleaned)
    cleaned = re.sub(r"~~([^~\n]+?)~~", r"\1", cleaned)
    cleaned = re.sub(r"(?<!`)`([^`\n]+?)`(?!`)", r"\1", cleaned)
    cleaned = re.sub(r"[ \t]+$", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned, cleaned != original.strip()


def normalize_list_format(source: str, rewritten: str) -> tuple[str, bool, bool]:
    """Remove invented lists and normalise retained list markers."""
    source_markers = [
        (match.group(1), match.group(2), match.group(3))
        for match in MARKDOWN_LIST_PATTERN.finditer(source)
    ]
    rewritten_lines = rewritten.splitlines()
    rewritten_items: list[tuple[int, re.Match[str]]] = []
    for index, line in enumerate(rewritten_lines):
        match = MARKDOWN_LIST_PATTERN.match(line)
        if match:
            rewritten_items.append((index, match))

    if not rewritten_items:
        # Converting an over-structured source list to prose is now allowed.
        return rewritten, False, False

    changed = False
    if not source_markers:
        for index, match in rewritten_items:
            rewritten_lines[index] = rewritten_lines[index][match.end():]
            changed = True
        return "\n".join(rewritten_lines), changed, False

    if len(source_markers) != len(rewritten_items):
        return rewritten, False, True

    for (index, match), (indent, marker, spacing) in zip(
        rewritten_items, source_markers
    ):
        expected_prefix = indent + marker + spacing
        if match.group(0) != expected_prefix:
            rewritten_lines[index] = expected_prefix + rewritten_lines[index][match.end():]
            changed = True
    return "\n".join(rewritten_lines), changed, False


def sentence_lengths(text: str) -> list[int]:
    return [
        len(re.sub(r"\s", "", match.group(0)))
        for match in SENTENCE_PATTERN.finditer(text)
        if match.group(0).strip()
    ]


def overlong_chinese_sentence_lengths(
    text: str, max_length: int = 36
) -> list[int]:
    """Return content-character counts for complete sentences over the limit."""
    violations: list[int] = []
    for match in FULL_SENTENCE_PATTERN.finditer(text):
        sentence = match.group(0).strip()
        if not sentence:
            continue
        length = sum(
            1
            for character in sentence
            if not character.isspace()
            and not unicodedata.category(character).startswith("P")
        )
        if length > max_length:
            violations.append(length)
    return violations


def split_overlong_sentences(text: str, max_chars: int = 36) -> str:
    """Deterministically split Chinese sentences that exceed *max_chars*.

    Splitting happens at natural boundaries (commas, semicolons) so that each
    resulting segment stays <= *max_chars* content characters.  Periods are
    inserted at split points to ensure grammatical completeness.  This is a
    safety net — the prompt already asks the LLM to respect the limit, but
    LLMs cannot count characters reliably.
    """
    # Split on sentence-ending punctuation while keeping the delimiter
    sentences = re.split(r"(?<=[。！？!?])", text)
    result: list[str] = []
    for sent in sentences:
        stripped = sent.strip()
        if not stripped:
            continue
        content_chars = sum(
            1
            for ch in stripped
            if not ch.isspace()
            and not unicodedata.category(ch).startswith("P")
        )
        if content_chars <= max_chars:
            result.append(sent)
            continue
        # Split at commas / semicolons — natural pause points
        parts = re.split(r"(?<=[，；、,;])", stripped)
        merged: list[str] = []
        current = ""
        for part in parts:
            part_content = sum(
                1
                for ch in part
                if not ch.isspace()
                and not unicodedata.category(ch).startswith("P")
            )
            current_content = sum(
                1
                for ch in current
                if not ch.isspace()
                and not unicodedata.category(ch).startswith("P")
            )
            if current_content + part_content <= max_chars:
                current += part
            else:
                if current.strip():
                    merged.append(current.rstrip())
                current = part
        if current.strip():
            merged.append(current.rstrip())
        # Ensure each part ends with a sentence terminator
        for i, part in enumerate(merged):
            if not part.rstrip().endswith(("。", "！", "？", "!", "?")):
                merged[i] = part.rstrip() + "。"
        result.extend(merged)
    return "".join(result)


def burstiness_score(text: str) -> float:
    """Measure the "burstiness" of sentence lengths — human writing typically > 0.25.

    Returns the proportion of adjacent sentence pairs whose length differs by at
    least 8 content characters.  Human-authored text usually shows frequent sharp
    jumps (short ↔ long), while model output tends to be uniformly medium-length.
    """
    lengths = sentence_lengths(text)
    if len(lengths) < 3:
        return 0.0
    jumps = [abs(lengths[i] - lengths[i - 1]) for i in range(1, len(lengths))]
    burst_pairs = sum(1 for jump in jumps if jump >= 8)
    return burst_pairs / len(jumps)


def _paragraphs(text: str) -> list[str]:
    blocks = [block.strip() for block in re.split(r"\n\s*\n+", text) if block.strip()]
    return blocks or ([text.strip()] if text.strip() else [])


# ── Genre detection (Rule #3 enforcement) ─────────────────────────────

_GENRE_FEATURES: dict[str, dict[str, list[str]]] = {
    "argumentative": {
        "zh": ["主張", "認為", "應該", "必須", "無疑", "根據", "數據顯示",
               "研究指出", "因此", "所以", "總之", "然而", "但是", "另一方面",
               "固然", "反之", "由此可見", "證明", "論證", "觀點"],
        "en": ["argue", "should", "must", "undoubtedly", "according to",
               "data shows", "research", "therefore", "thus", "however",
               "on the other hand", "conversely", "proves", "argument", "position"],
    },
    "news_report": {
        "zh": ["昨日", "今日", "週一", "週二", "週三", "週四", "週五", "週六", "週日",
               "據.*報導", "據.*表示", ".*指出", ".*透露", "報導", "記者",
               r"\d{4}年\d{1,2}月\d{1,2}日", "目前", "最新"],
        "en": ["reported", "according to", "said", "stated", "announced",
               "yesterday", "today", "Monday", "Tuesday", "Wednesday",
               "Thursday", "Friday", "reporter", "correspondent", "latest"],
    },
    "narrative": {
        "zh": ["然後", "之後", "接著", "後來", "從前", "那時", "記得",
               "我", "他", "她", "我們", "「", "」", "說", "問", "答道"],
        "en": ["then", "after", "later", "once", "remember",
               "I", "he", "she", "we", "said", "asked", "replied",
               '"', "'"],
    },
    "expository": {
        "zh": ["是指", "即", "稱為", "分為", "可分為", "包括", "由.*組成",
               "因為", "由於", "導致", "造成", "原因", "結果", "定義",
               "特性", "功能", "步驟", "首先", "其次", "最後"],
        "en": ["refers to", "is defined as", "consists of", "includes",
               "because", "due to", "causes", "results in", "defined",
               "characteristics", "functions", "steps", "first", "second", "finally"],
    },
    "review_critique": {
        "zh": ["評價", "推薦", "值得", "建議", "優點", "缺點", "相比",
               "較", "最", "出色", "不足", "令人", "感覺", "體驗"],
        "en": ["review", "recommend", "worth", "suggest", "advantage",
               "disadvantage", "compared", "better", "best", "outstanding",
               "flaw", "impressive", "feels", "experience"],
    },
}


def local_genre_signature(text: str, workspace_mode: str) -> dict[str, float]:
    """Return a feature vector representing the text's genre fingerprints.

    Each value is the density (matches per 100 chars) of genre-specific markers.
    """
    english = workspace_mode == "en"
    lang = "en" if english else "zh"
    normalized = text
    char_count = max(len(re.sub(r"\s", "", normalized)), 1)
    scores: dict[str, float] = {}
    for genre, patterns in _GENRE_FEATURES.items():
        pattern = "|".join(patterns[lang])
        count = len(re.findall(pattern, normalized, re.IGNORECASE))
        scores[genre] = round(count / char_count * 100, 2)
    return scores


def genre_consistency_score(
    source_sig: dict[str, float], rewritten_sig: dict[str, float]
) -> tuple[float, str, str]:
    """Compare genre signatures. Returns (similarity 0-1, source_genre, rewritten_genre)."""
    source_genre = max(source_sig, key=source_sig.get) if source_sig else "unknown"
    rewritten_genre = max(rewritten_sig, key=rewritten_sig.get) if rewritten_sig else "unknown"
    if source_genre == "unknown":
        return 1.0, source_genre, rewritten_genre
    source_val = source_sig.get(source_genre, 0)
    rewritten_val = rewritten_sig.get(source_genre, 0)
    if source_val == 0:
        return 1.0, source_genre, rewritten_genre
    similarity = min(1.0, rewritten_val / source_val)
    return similarity, source_genre, rewritten_genre


# ── Information retention (Rule #18 enforcement) ──────────────────────

_INFO_CARRIER_PATTERNS: dict[str, re.Pattern[str]] = {
    "example": re.compile(
        r"例如|比如|譬如|像是|舉例|例如說|比方說|for example|for instance|such as|e\.g\.",
        re.IGNORECASE,
    ),
    "question": re.compile(r"[？?](?=\s|$|」|”|\")"),
    "quotation": re.compile(r"「[^」]*」|『[^』]*』|\"[^\"]{4,}\"|\"[^\"]{4,}\""),
    "proper_noun_approx": re.compile(
        r"(?:[A-Z][a-z]{2,}(?:\s[A-Z][a-z]{2,}){1,4})|"
        r"(?:(?<!\w)[A-Z][a-z]+(?:\s(?:van|de|dos|da|von|al|el)\s)?[A-Z][a-z]+)",
    ),
    "transition_marker": re.compile(
        r"首先|其次|再者|最後|第一|第二|第三|另一方面|換句話說|具體來說|"
        r"firstly|secondly|finally|on the other hand|in other words|specifically",
        re.IGNORECASE,
    ),
}


def information_retention_ratio(
    source: str, rewritten: str, output_language: str
) -> float | None:
    """Estimate information-unit retention (0–100). Returns None for cross-language.

    Compares paragraph count, example/question/quotation counts, and proper-noun
    density between source and rewritten text.
    """
    if not source_matches_output_language(source, output_language):
        return None
    if not source_matches_output_language(rewritten, output_language):
        return None

    source_paras = _paragraphs(source)
    rewritten_paras = _paragraphs(rewritten)
    para_ratio = min(len(rewritten_paras) / max(len(source_paras), 1), 1.0)

    ratios: list[float] = [para_ratio]
    for key, pattern in _INFO_CARRIER_PATTERNS.items():
        source_count = len(pattern.findall(source))
        rewritten_count = len(pattern.findall(rewritten))
        if source_count > 0:
            ratios.append(min(1.0, rewritten_count / source_count))
        elif rewritten_count == 0:
            ratios.append(1.0)

    if not ratios:
        return None
    return round(mean(ratios) * 100, 1)


# ── Grammar swapping evidence (Rule #7 enforcement) ───────────────────

_ENGLISH_SYNTAX_IN_CHINESE = re.compile(
    r"(?:被.{1,20}(?:所|給|讓|叫|為))|"           # excessive 被-constructions
    r"(?:的.{2,20}的.{2,20}的)|"                   # 的-chain ≥ 3
    r"(?:一個|一種|一項|一名).{6,40}(?:的|之)|"     # long pre-nominal with 的
    r"(?:們(?:的|之|所))"                            # plural marker where unnatural
)

_CHINESE_SYNTAX_IN_ENGLISH = re.compile(
    r"(?:^|\n|[.!?] )\w+(?: \w+){0,3}, (?:it|this|that|they|he|she)\b",  # topic-comment
    re.IGNORECASE,
)


def grammar_swapping_evidence(
    text: str, output_language: str
) -> tuple[bool, int]:
    """Detect whether non-native syntax patterns are present in the output.

    Returns (has_evidence, estimated_count).  Only meaningful when the user has
    set grammar_swapping > 0.
    """
    if output_language.startswith("zh-"):
        count = len(_ENGLISH_SYNTAX_IN_CHINESE.findall(text))
    else:
        count = len(_CHINESE_SYNTAX_IN_ENGLISH.findall(text))
    return count > 0, count


# ── Logic humanisation verification (Rule #11 enforcement) ────────────

_ZH_FORMAL_CONNECTOR = re.compile(
    r"因此|此外|首先|其次|再者|而且|進一步而言|綜上所述|"
    r"換言之|總而言之|更重要的是|不僅如此|另一方面|"
    r"由此可見|顯而易見|毋庸置疑|毫無疑問|值得注意的是"
)

_EN_FORMAL_CONNECTOR = re.compile(
    r"\b(?:therefore|thus|hence|moreover|furthermore|in addition|"
    r"firstly|secondly|thirdly|finally|in conclusion|to sum up|"
    r"it is worth noting|undoubtedly|without a doubt|needless to say|"
    r"importantly|significantly|consequently|as a result)\b",
    re.IGNORECASE,
)


def connector_density(text: str, english: bool) -> float:
    """Formal connectors per paragraph."""
    pattern = _EN_FORMAL_CONNECTOR if english else _ZH_FORMAL_CONNECTOR
    para_count = max(len(_paragraphs(text)), 1)
    return len(pattern.findall(text)) / para_count


def logic_humanization_effect(
    source: str,
    rewritten: str,
    output_language: str,
    logic_humanization: int,
) -> tuple[bool, float, float]:
    """Verify logic_humanization actually reduced connector density.

    Returns (reduced, source_density, rewritten_density).
    Always returns (True, ...) when logic_humanization == 0 (not applicable).
    """
    if logic_humanization == 0:
        return True, 0.0, 0.0
    english = output_language.startswith("en-")
    src_density = connector_density(source, english)
    rw_density = connector_density(rewritten, english)
    # Allow tolerance: if source already has low connectors, don't penalise
    reduced = rw_density <= src_density or src_density < 0.3
    return reduced, round(src_density, 2), round(rw_density, 2)


# ── Paragraph summary ending detection (Rule 19a) ─────────────────────

def paragraph_summary_ending_count(text: str, english: bool) -> int:
    """Count paragraphs that end with a formulaic summary sentence."""
    count = 0
    for para in _paragraphs(text):
        last_sentence = para.strip().split("。")[-1].strip() if "。" in para else ""
        if not last_sentence:
            last_sentence = para.strip().split(".")[-1].strip() if "." in para else ""
        if PARAGRAPH_SUMMARY_PATTERN.search(last_sentence or para.strip()):
            count += 1
    return count


# ── Aphoristic / golden-sentence ending detection (Rule 19e) ──────────

_APHORISTIC_ENDING_ZH = re.compile(
    r"(?:這就?是|這就?意味著|歸根結柢|歸根到底|說到底|到頭來|終究|"
    r"人生.{0,8}(?:道理|啟示|智慧|真諦)|真正的.{0,8}(?:意義|價值|力量)|"
    r"永遠.{0,6}(?:記住|不忘|銘記)|最終.{0,6}(?:勝利|成功|答案)|"
    r"只要.{0,12}(?:就|便|一定|必定)|"
    r"但願|願.{0,6}(?:我們|大家|你我))"
)

_APHORISTIC_ENDING_EN = re.compile(
    r"(?i)(?:this is (?:why|the reason|what matters)|"
    r"at the end of the day|when all is said and done|"
    r"the (?:true|real) (?:meaning|value|power|lesson).{0,20}$|"
    r"(?:always|never) (?:forget|remember)|"
    r"in the (?:final|last) analysis|"
    r"if (?:we|you|one) .{0,20} (?:can|will|must|should)|"
    r"let us|may we|here's to)"
)


def aphoristic_ending_score(text: str, english: bool) -> float:
    """Return 0.0 (clean) to 1.0 (heavy golden-sentence ending) for the final paragraph."""
    paragraphs = _paragraphs(text)
    if not paragraphs:
        return 0.0
    final_para = paragraphs[-1]
    pattern = _APHORISTIC_ENDING_EN if english else _APHORISTIC_ENDING_ZH
    matches = len(pattern.findall(final_para))
    # Also check if final sentence is a rhetorical question ending the piece
    final_sentences = SENTENCE_PATTERN.findall(final_para)
    if final_sentences:
        last = final_sentences[-1].strip()
        if re.search(r"[？?]$", last) and re.search(r"(?:難道|豈非|何嘗|why|how could)", last):
            matches += 0.5  # rhetorical question as ending is still formulaic
    return min(1.0, matches * 0.5)


# ── Colloquial particle density check (Rule 20a/20b) ──────────────────

_ZH_COLLOQUIAL_PARTICLES = re.compile(
    r"其實|倒是|也許|恐怕|似乎|大概|難免|畢竟|總算|偏偏|反倒|"
    r"乾脆|不妨|好在|起碼|起先|原先|照理說|老實說|說真的|"
    r"話說回來|基本上|某種程度上|就目前所見|不一定是"
)

_EN_COLLOQUIAL_PARTICLES = re.compile(
    r"(?i)\b(?:actually|rather|perhaps|maybe|probably|hardly|"
    r"after all|at least|simply|just so|luckily|truth be told|"
    r"honestly|frankly|come to think of it|to some extent|"
    r"as far as I can tell|not necessarily)\b"
)


def colloquial_particle_density(text: str, english: bool) -> float:
    """Colloquial particles per paragraph."""
    pattern = _EN_COLLOQUIAL_PARTICLES if english else _ZH_COLLOQUIAL_PARTICLES
    para_count = max(len(_paragraphs(text)), 1)
    return len(pattern.findall(text)) / para_count


# ── Sentence structure variety check (Rule 22) ────────────────────────

_SUBJECT_START_ZH = re.compile(r"^[ 　]*[一-鿿]{1,3}(?:的|之|所)?[一-鿿]")
_SUBJECT_START_EN = re.compile(r"^[ 　]*(?:The|A|An|It|This|That|These|Those|I|We|You|He|She|They)\b")


def sentence_structure_variety_ok(text: str, english: bool) -> tuple[bool, int, float]:
    """Check that no 3+ consecutive sentences share the same opening pattern.

    Returns (ok, max_consecutive_same, subject_start_ratio).
    """
    sentences = [
        match.group(0).strip()
        for match in SENTENCE_PATTERN.finditer(text)
        if match.group(0).strip()
    ]
    if len(sentences) < 3:
        return True, 0, 0.0

    pattern = _SUBJECT_START_EN if english else _SUBJECT_START_ZH
    subject_starts = [bool(pattern.match(s)) for s in sentences]
    subject_ratio = sum(subject_starts) / len(subject_starts)

    max_run = 0
    current_run = 0
    for is_subj in subject_starts:
        if is_subj:
            current_run += 1
            max_run = max(max_run, current_run)
        else:
            current_run = 0
    # Also check for consecutive non-subject starts (adverb runs)
    current_non_subj = 0
    for is_subj in subject_starts:
        if not is_subj:
            current_non_subj += 1
            max_run = max(max_run, current_non_subj)
        else:
            current_non_subj = 0

    return max_run < 3, max_run, subject_ratio


# ── Perplexity disruption (Layer 1) ───────────────────────────────────

# High-frequency words that AI models over-use; presence signals low perplexity.
_COMMON_WORDS_ZH: frozenset[str] = frozenset({
    "的", "了", "是", "在", "和", "與", "對", "為", "以", "從",
    "可以", "能夠", "應該", "需要", "必須", "可能", "會",
    "一個", "一種", "這個", "那個", "這些", "那些",
    "重要", "關鍵", "顯著", "明顯", "主要", "基本",
    "因此", "此外", "而且", "所以", "但是", "然而",
    "發展", "影響", "研究", "分析", "方法", "結果", "過程",
    "進行", "使用", "透過", "利用", "根據",
    "促進", "提升", "改善", "增強", "加強",
})

_COMMON_WORDS_EN: frozenset[str] = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "been",
    "can", "could", "should", "would", "will", "may", "might",
    "this", "that", "these", "those", "it", "they",
    "important", "crucial", "significant", "key", "essential", "vital",
    "therefore", "furthermore", "moreover", "however", "thus", "hence",
    "development", "impact", "research", "analysis", "method",
    "result", "approach", "process", "system", "data",
    "use", "using", "through", "based", "according",
    "enhance", "improve", "increase", "strengthen", "promote",
})


def _sentence_ai_score(
    sentence: str, mean_length: float, english: bool
) -> float:
    """Estimate how AI-like a sentence is (0 = human-like, 1 = very AI-like).

    Uses four proxy signals because true perplexity requires model logprobs:
    1. Length proximity to the text mean (30 % weight)
    2. Common-word density (25 % weight)
    3. Absence of colloquial particles / interjections (25 % weight)
    4. Standard subject-initial word order (20 % weight)
    """
    score = 0.0
    sent_len = len(re.sub(r"\s", "", sentence))

    # 1. Length proximity — uniformly medium = AI hallmark
    if mean_length > 0 and sent_len > 0:
        deviation = abs(sent_len - mean_length) / max(mean_length, 1)
        score += (1.0 - min(deviation, 1.0)) * 0.30

    # 2. Common-word density
    common = _COMMON_WORDS_EN if english else _COMMON_WORDS_ZH
    if english:
        words = re.findall(r"[A-Za-z]+", sentence)
    else:
        words = re.findall(r"[一-鿿]+", sentence)
    if words:
        common_ratio = sum(1 for w in words if w.casefold() in common) / len(words)
        score += min(common_ratio * 1.5, 1.0) * 0.25

    # 3. Absence of colloquial particles / interjections
    particle_pattern = _EN_COLLOQUIAL_PARTICLES if english else _ZH_COLLOQUIAL_PARTICLES
    if not particle_pattern.search(sentence):
        score += 0.25

    # 4. Standard subject-initial word order
    if english:
        standard = bool(re.match(
            r"^(?:The|A|An|It|This|That|These|Those|I|We|You|He|She|They)\b",
            sentence.strip(),
        ))
    else:
        standard = bool(re.match(
            r"^[ 　]*[一-鿿]{1,3}(?:的|之|所)?[一-鿿]", sentence.strip()
        ))
    if standard:
        score += 0.20

    return min(score, 1.0)


def select_low_perplexity_sentences(
    text: str, english: bool, target_ratio: float = 0.25
) -> list[dict[str, Any]]:
    """Return the most AI-like sentences (top ~25 %) with their indexes and scores.

    Returns at least 2 and at most 5 sentences, each as
    {sentence_index, sentence, ai_score}.
    """
    sentences = [
        match.group(0).strip()
        for match in SENTENCE_PATTERN.finditer(text)
        if match.group(0).strip()
    ]
    if len(sentences) < 4:
        return []  # Too short to disrupt meaningfully

    lengths = [len(re.sub(r"\s", "", s)) for s in sentences]
    mean_len = mean(lengths) if lengths else 0.0

    scored = [
        (i, s, _sentence_ai_score(s, mean_len, english))
        for i, s in enumerate(sentences)
    ]
    # Sort by AI score descending
    scored.sort(key=lambda x: x[2], reverse=True)

    target_count = max(2, min(5, round(len(sentences) * target_ratio)))
    return [
        {"sentence_index": i, "sentence": s, "ai_score": round(score, 2)}
        for i, s, score in scored[:target_count]
    ]


def _distribution_signature(text: str) -> list[float]:
    lengths = sentence_lengths(text)
    paragraphs = _paragraphs(text)
    paragraph_lengths = [len(re.sub(r"\s", "", item)) for item in paragraphs]
    paragraph_sentence_counts = [len(sentence_lengths(item)) for item in paragraphs]
    if not lengths:
        return [0.0] * 7
    return [
        mean(lengths),
        median(lengths),
        pstdev(lengths) if len(lengths) > 1 else 0.0,
        sum(length <= 8 for length in lengths) / len(lengths),
        mean(paragraph_lengths) if paragraph_lengths else 0.0,
        mean(paragraph_sentence_counts) if paragraph_sentence_counts else 0.0,
        pstdev(paragraph_lengths) if len(paragraph_lengths) > 1 else 0.0,
    ]


def distribution_difference(reference: str, rewritten: str) -> int:
    reference_signature = _distribution_signature(reference)
    rewritten_signature = _distribution_signature(rewritten)
    differences = [
        abs(left - right) / max(abs(left), abs(right), 1.0)
        for left, right in zip(reference_signature, rewritten_signature)
    ]
    return round(min(1.0, mean(differences)) * 100)


def repeated_pattern_warnings(text: str, english: bool = False) -> list[str]:
    sentences = [
        re.sub(r"[\s。！？!?；;，,、]", "", match.group(0))
        for match in SENTENCE_PATTERN.finditer(text)
    ]
    sentences = [item for item in sentences if len(item) >= 4]
    warnings: list[str] = []
    repeated_sentences = [item for item, count in Counter(sentences).items() if count > 1]
    if repeated_sentences:
        warnings.append(
            f"Found {len(repeated_sentences)} exactly repeated sentence pattern(s)."
            if english
            else f"發現 {len(repeated_sentences)} 組完全重複句型。"
        )
    opening_counts = Counter(item[:4] for item in sentences if len(item) >= 8)
    repeated_openings = [opening for opening, count in opening_counts.items() if count >= 3]
    if repeated_openings:
        warnings.append((
            "Several sentences share the same opening: " + ", ".join(repeated_openings[:5])
            if english
            else "多個句子重複使用相同開頭：" + "、".join(repeated_openings[:5])
        ))
    return warnings


def _looks_like_english_title_case(line: str) -> bool:
    words = re.findall(r"[A-Za-z][A-Za-z'’-]*", line)
    if not 2 <= len(words) <= 14 or re.search(r"[.!?]$", line.strip()):
        return False
    minor_words = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to"}
    major_words = [word for word in words if word.casefold() not in minor_words]
    return bool(major_words) and sum(word[:1].isupper() for word in major_words) / len(major_words) >= 0.8


def ai_pattern_warnings(text: str, english: bool = False) -> list[str]:
    warnings: list[str] = []
    for pattern, chinese_label, english_label in AI_PATTERN_GROUPS:
        count = len(pattern.findall(text))
        if count:
            label = english_label if english else chinese_label
            warnings.append(
                f"Found {count} instance(s) of {label}."
                if english
                else f"發現 {count} 處{label}。"
            )

    connector_count = len(FORMAL_CONNECTOR_PATTERN.findall(text))
    if connector_count >= 3:
        warnings.append(
            f"Found {connector_count} formal stock transitions."
            if english
            else f"發現 {connector_count} 處制式正式連接詞。"
        )

    paragraph_summary_count = sum(
        bool(PARAGRAPH_SUMMARY_PATTERN.search(paragraph.strip()))
        for paragraph in _paragraphs(text)
    )
    if paragraph_summary_count >= 2:
        warnings.append(
            f"Found {paragraph_summary_count} formulaic paragraph conclusions."
            if english
            else f"發現 {paragraph_summary_count} 個制式段落結尾。"
        )

    list_line_count = len(MARKDOWN_LIST_PATTERN.findall(text))
    nonempty_line_count = sum(bool(line.strip()) for line in text.splitlines())
    if list_line_count >= 4 and list_line_count / max(nonempty_line_count, 1) >= 0.4:
        warnings.append(
            "The article relies heavily on bullet or numbered lists."
            if english
            else "文章過度依賴項目符號或編號列表。"
        )

    em_dash_count = text.count("—")
    if em_dash_count >= 2:
        warnings.append(
            f"Found {em_dash_count} em dashes."
            if english
            else f"發現 {em_dash_count} 個長破折號。"
        )

    quote_mismatch = (
        text.count("“") != text.count("”")
        or text.count("‘") != text.count("’")
        or text.count('"') % 2 != 0
    )
    if quote_mismatch:
        warnings.append(
            "Quotation marks appear to be unbalanced."
            if english
            else "引號或撇號可能未成對。"
        )

    short_lines = [line.strip() for line in text.splitlines() if 0 < len(line.strip()) <= 100]
    if any(EMOJI_PATTERN.search(line) for line in short_lines):
        warnings.append(
            "A heading or short standalone line contains emoji."
            if english
            else "標題或短獨立行含有表情符號。"
        )
    if english and any(_looks_like_english_title_case(line) for line in short_lines):
        warnings.append("A heading may use unnecessary Title Case.")
    return warnings


def template_sentence_count(text: str) -> int:
    return sum(
        bool(TEMPLATE_PATTERN.search(match.group(0)))
        for match in SENTENCE_PATTERN.finditer(text)
    )


def _evaluation_score(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return max(0, min(100, round(value)))


def local_quality_estimates(
    source: str,
    author_context: str,
    style_reference: str,
    rewritten: str,
    output_language: str,
    pass_rate: int,
) -> dict[str, int]:
    """Produce deterministic quality estimates without another model call."""
    allowed_fact_text = source + "\n" + author_context
    missing_count = (
        len(find_missing_numbers(source, rewritten))
        + len(find_missing_identifiers(source, rewritten))
        + len(find_missing_required_terms(source, rewritten))
    )
    added_count = (
        len(find_added_numbers(allowed_fact_text, rewritten))
        + len(find_added_identifiers(allowed_fact_text, rewritten))
    )
    fact_score = max(0, 100 - missing_count * 20 - added_count * 15)

    retention = length_retention_rate(source, rewritten, output_language)
    retention_score = 85
    if retention is not None:
        retention_score = max(0, round(100 - abs(100 - retention)))
    information_score = max(
        0,
        min(100, round(pass_rate * 0.65 + retention_score * 0.35)),
    )
    style_score = max(
        0,
        100 - distribution_difference(style_reference, rewritten),
    )
    return {
        "fact_preservation_rate": fact_score,
        "style_similarity": style_score,
        "information_completeness": information_score,
    }


def standard_evaluation_is_uncertain(
    local_scores: dict[str, int],
    retention_rate: float | None,
    output_language: str,
    source: str,
) -> bool:
    """Use model evaluation only where local checks cannot give high confidence."""
    return (
        not source_matches_output_language(source, output_language)
        or local_scores["fact_preservation_rate"] < 95
        or local_scores["information_completeness"] < 80
        or local_scores["style_similarity"] < 40
        or (
            retention_rate is not None
            and not 85 <= retention_rate <= 115
        )
    )


def reference_language_ratio(text: str, workspace_mode: str) -> float:
    cjk_count = len(CJK_PATTERN.findall(text))
    latin_count = len(LATIN_PATTERN.findall(text))
    relevant_count = cjk_count + latin_count
    if relevant_count == 0:
        return 0.0
    target_count = cjk_count if workspace_mode == "zh" else latin_count
    return target_count / relevant_count


def source_matches_output_language(text: str, output_language: str) -> bool:
    workspace_mode = "en" if output_language.startswith("en-") else "zh"
    return reference_language_ratio(text, workspace_mode) >= 0.7


def length_retention_rate(
    source: str, rewritten: str, output_language: str
) -> float | None:
    if not source_matches_output_language(source, output_language):
        return None
    if output_language.startswith("en-"):
        source_units = len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:['’-][A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*", source))
        rewritten_units = len(re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9]+(?:['’-][A-Za-zÀ-ÖØ-öø-ÿ0-9]+)*", rewritten))
    else:
        source_units = sum(
            not character.isspace()
            and not unicodedata.category(character).startswith("P")
            for character in source
        )
        rewritten_units = sum(
            not character.isspace()
            and not unicodedata.category(character).startswith("P")
            for character in rewritten
        )
    if source_units == 0:
        return None
    return round(rewritten_units / source_units * 100, 1)


def _leading_title(text: str) -> str | None:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").lstrip()
    match = re.match(r"([^\n]{1,120})\n[ \t]*\n", normalized)
    if not match:
        return None
    first_line = match.group(1).strip()
    if not first_line or re.search(r"[。.][”’\"']?$", first_line):
        return None
    return first_line


def find_missing_required_terms(source: str, rewritten: str) -> list[str]:
    """Find exact Latin technical labels that must survive translation or rewriting."""
    required = {
        *PARENTHETICAL_LATIN_TERM_PATTERN.findall(source),
        *ACRONYM_PATTERN.findall(source),
    }
    rewritten_casefold = rewritten.casefold()
    return sorted(term for term in required if term.casefold() not in rewritten_casefold)


def hard_rule_issues(
    source: str,
    author_context: str,
    rewritten: str,
    output_language: str,
) -> list[str]:
    """Return deterministic violations that require repair before evaluation."""
    return [
        check["issue"]
        for check in hard_rule_checks(source, author_context, rewritten, output_language)
        if not check["passed"] and check["issue"]
    ]


def hard_rule_checks(
    source: str,
    author_context: str,
    rewritten: str,
    output_language: str,
) -> list[dict[str, Any]]:
    """Return one result per applicable rule category.

    Language and source-data integrity categories are mandatory in every mode.
    The remaining categories form the fast-mode percentage denominator.
    """
    checks: list[dict[str, Any]] = []
    english = output_language.startswith("en-")

    def add(
        key: str,
        passed: bool,
        issue: str,
        *,
        mandatory: bool = False,
    ) -> None:
        checks.append(
            {
                "key": key,
                "passed": passed,
                "mandatory": mandatory,
                "issue": None if passed else issue,
            }
        )

    retention = length_retention_rate(source, rewritten, output_language)
    if retention is not None:
        add(
            "length_retention",
            85 <= retention <= 115,
            f"同語言篇幅保留率為 {retention}%，必須介於 85%–115%",
        )

    add(
        "output_language",
        source_matches_output_language(rewritten, output_language),
        "輸出文字未以指定語言為主",
        mandatory=True,
    )

    if not english:
        overlong = overlong_chinese_sentence_lengths(rewritten)
        add(
            "sentence_length",
            not overlong,
            (
                f"有 {len(overlong)} 個中文句子超過 36 字，最長 {max(overlong)} 字"
                if overlong
                else ""
            ),
        )

    missing_numbers = find_missing_numbers(source, rewritten)
    if NUMBER_PATTERN.search(_without_identifiers(source)):
        add(
            "preserve_numbers",
            not missing_numbers,
            "遺漏原文數字：" + "、".join(missing_numbers[:8]),
            mandatory=True,
        )
    allowed_text = source + "\n" + author_context
    added_numbers = find_added_numbers(allowed_text, rewritten)
    add(
        "no_added_numbers",
        not added_numbers,
        "新增未提供數字：" + "、".join(added_numbers[:8]),
        mandatory=True,
    )

    missing_identifiers = find_missing_identifiers(source, rewritten)
    if _identifiers(source):
        add(
            "preserve_identifiers",
            not missing_identifiers,
            "遺漏原文識別碼：" + "、".join(missing_identifiers[:5]),
            mandatory=True,
        )
    added_identifiers = find_added_identifiers(allowed_text, rewritten)
    add(
        "no_added_identifiers",
        not added_identifiers,
        "新增未提供識別碼：" + "、".join(added_identifiers[:5]),
        mandatory=True,
    )

    missing_terms = find_missing_required_terms(source, rewritten)
    required_terms = find_missing_required_terms(source, "")
    if required_terms:
        add(
            "preserve_terms",
            not missing_terms,
            "遺漏外文術語或縮寫：" + "、".join(missing_terms[:8]),
            mandatory=True,
        )

    if _leading_title(source):
        add(
            "preserve_title",
            bool(_leading_title(rewritten)),
            "原文有獨立標題，但重寫文未保留獨立標題",
        )

    _, _, list_issue = normalize_list_format(source, rewritten)
    if MARKDOWN_LIST_PATTERN.search(source):
        add(
            "list_structure",
            not list_issue,
            "必要列表的項目數量或結構未保留",
        )

    pattern_issues = ai_pattern_warnings(rewritten, english=english)
    template_count = template_sentence_count(rewritten)
    anti_template_issue = (
        "反模板規則：" + "；".join(pattern_issues)
        if pattern_issues
        else f"發現 {template_count} 個空泛或模板化句子"
    )
    add(
        "anti_template",
        not pattern_issues and template_count == 0,
        anti_template_issue,
    )

    burstiness = burstiness_score(rewritten)
    add(
        "burstiness",
        burstiness >= 0.25,
        (
            f"句子長度過於均勻（爆發度 {burstiness:.0%}，需 ≥ 25%），"
            f"缺乏人類寫作常見的長短句交錯節奏"
            if not english
            else f"Sentence lengths are too uniform (burstiness {burstiness:.0%}, need ≥ 25%); "
            f"missing the short/long alternation typical of human writing"
        ),
    )

    # ── Genre consistency (Rule #3) ────────────────────────────────────
    source_genre_sig = local_genre_signature(source, "en" if english else "zh")
    rewritten_genre_sig = local_genre_signature(rewritten, "en" if english else "zh")
    genre_sim, src_genre, rw_genre = genre_consistency_score(
        source_genre_sig, rewritten_genre_sig
    )
    add(
        "genre_consistency",
        genre_sim >= 0.5,
        (
            f"原文體裁「{src_genre}」與重寫文體裁「{rw_genre}」相似度僅 {genre_sim:.0%}"
            f"（需 ≥ 50%），體裁可能已被改變"
            if not english
            else f"Source genre '{src_genre}' vs rewritten '{rw_genre}' similarity {genre_sim:.0%}"
            f" (need ≥ 50%); the genre may have changed"
        ),
    )

    # ── Information retention (Rule #18) ───────────────────────────────
    info_retention = information_retention_ratio(source, rewritten, output_language)
    if info_retention is not None:
        add(
            "information_retention",
            info_retention >= 60,
            (
                f"資訊單元保留率僅 {info_retention}%（需 ≥ 60%），"
                f"重寫文可能遺漏了原文的例子、引用、提問或段落結構"
                if not english
                else f"Information retention is only {info_retention}% (need ≥ 60%); "
                f"the rewrite may have dropped examples, quotations, questions or paragraph structure"
            ),
        )

    # ── Paragraph summary endings (Rule 19a) ──────────────────────────
    summary_ending_count = paragraph_summary_ending_count(rewritten, english)
    add(
        "paragraph_summary_endings",
        summary_ending_count == 0,
        (
            f"發現 {summary_ending_count} 個段落以制式總結句收尾"
            f"（如「這表明」「這凸顯」），應改為具體資訊或直接刪除"
            if not english
            else f"Found {summary_ending_count} paragraph(s) ending with a formulaic summary "
            f"(e.g. 'This highlights', 'This demonstrates'); replace with concrete detail or remove"
        ),
    )

    # ── Aphoristic ending (Rule 19e) ──────────────────────────────────
    aph_score = aphoristic_ending_score(rewritten, english)
    add(
        "aphoristic_ending",
        aph_score < 0.5,
        (
            f"文章結尾有明顯的金句／格言感（評分 {aph_score:.0%}），"
            f"應改為具體細節、開放提問或低調觀察來收束"
            if not english
            else f"The ending reads like a golden sentence / aphorism (score {aph_score:.0%}); "
            f"end with a concrete detail, an open question, or an understated observation instead"
        ),
    )

    # ── Colloquial particle presence (Rule 20a/20b) ───────────────────
    particle_density = colloquial_particle_density(rewritten, english)
    add(
        "colloquial_particles",
        particle_density >= 0.3,
        (
            f"口語虛詞密度僅 {particle_density:.1f}/段（需 ≥ 0.3/段），"
            f"文字可能過於生硬，缺少「其實、倒是、也許」等主觀態度詞"
            if not english
            else f"Colloquial particle density is only {particle_density:.1f}/para (need ≥ 0.3/para); "
            f"the text may read too stiffly without subjective attitude markers like 'actually, rather, perhaps'"
        ),
    )

    # ── Sentence structure variety (Rule 22) ──────────────────────────
    structure_ok, max_run, subj_ratio = sentence_structure_variety_ok(
        rewritten, english
    )
    add(
        "sentence_structure_variety",
        structure_ok,
        (
            f"連續 {max_run} 句使用相同句型開頭（主語起首比例 {subj_ratio:.0%}），"
            f"需 ≥ 30% 句子不以主語開頭，且不得連續 3 句相同結構"
            if not english
            else f"{max_run} consecutive sentences share the same opening structure "
            f"(subject-start ratio {subj_ratio:.0%}); "
            f"need ≥ 30% non-subject openings and no 3+ consecutive same-structure sentences"
        ),
    )

    return checks


def hard_rule_acceptance(
    source: str,
    author_context: str,
    rewritten: str,
    output_language: str,
    processing_mode: str,
) -> tuple[bool, int, list[str]]:
    checks = hard_rule_checks(source, author_context, rewritten, output_language)
    passed = sum(bool(check["passed"]) for check in checks)
    pass_rate = round(passed / max(len(checks), 1) * 100)
    issues = [
        str(check["issue"])
        for check in checks
        if not check["passed"] and check["issue"]
    ]
    mandatory_passed = all(
        check["passed"] for check in checks if check["mandatory"]
    )
    threshold = 50 if processing_mode in (
        "fast_reproduce", "brute_force", "test_mode_2",
    ) else 70
    accepted = mandatory_passed and pass_rate >= threshold
    return accepted, pass_rate, issues


def _mapped_paragraph_index(
    source_index: int,
    source_count: int,
    rewritten_count: int,
) -> int:
    if rewritten_count <= 1 or source_count <= 1:
        return 0
    return min(
        rewritten_count - 1,
        round(source_index * (rewritten_count - 1) / (source_count - 1)),
    )


def paragraph_repair_targets(
    source: str,
    author_context: str,
    rewritten: str,
    output_language: str,
) -> list[dict[str, Any]]:
    """Locate only paragraphs implicated by deterministic rule failures."""
    source_paragraphs = _paragraphs(source)
    rewritten_paragraphs = _paragraphs(rewritten)
    if not rewritten_paragraphs:
        return []
    target_indexes: set[int] = set()

    def add_source_matches(values: list[str]) -> None:
        for value in values:
            canonical = _canonical_number(value)
            for source_index, paragraph in enumerate(source_paragraphs):
                number_match = any(
                    _canonical_number(item) == canonical
                    for item in NUMBER_PATTERN.findall(paragraph)
                )
                if value.casefold() in paragraph.casefold() or number_match:
                    target_indexes.add(
                        _mapped_paragraph_index(
                            source_index,
                            len(source_paragraphs),
                            len(rewritten_paragraphs),
                        )
                    )
                    break

    if not source_matches_output_language(rewritten, output_language):
        target_indexes.update(
            index
            for index, paragraph in enumerate(rewritten_paragraphs)
            if not source_matches_output_language(paragraph, output_language)
        )
    if output_language.startswith("zh-"):
        target_indexes.update(
            index
            for index, paragraph in enumerate(rewritten_paragraphs)
            if overlong_chinese_sentence_lengths(paragraph)
        )

    allowed_text = source + "\n" + author_context
    added_values = find_added_numbers(allowed_text, rewritten) + find_added_identifiers(
        allowed_text, rewritten
    )
    for index, paragraph in enumerate(rewritten_paragraphs):
        paragraph_numbers = {
            _canonical_number(item) for item in NUMBER_PATTERN.findall(paragraph)
        }
        if any(
            value.casefold() in paragraph.casefold()
            or _canonical_number(value) in paragraph_numbers
            for value in added_values
        ):
            target_indexes.add(index)
        if ai_pattern_warnings(
            paragraph, english=output_language.startswith("en-")
        ) or template_sentence_count(paragraph):
            target_indexes.add(index)

    add_source_matches(find_missing_numbers(source, rewritten))
    add_source_matches(find_missing_identifiers(source, rewritten))
    add_source_matches(find_missing_required_terms(source, rewritten))

    if _leading_title(source) and not _leading_title(rewritten):
        target_indexes.add(0)

    _, _, list_issue = normalize_list_format(source, rewritten)
    if list_issue:
        list_indexes = {
            index
            for index, paragraph in enumerate(rewritten_paragraphs)
            if MARKDOWN_LIST_PATTERN.search(paragraph)
        }
        target_indexes.update(list_indexes or {0})

    retention = length_retention_rate(source, rewritten, output_language)
    if retention is not None and not 85 <= retention <= 115:
        for index, paragraph in enumerate(rewritten_paragraphs):
            source_index = _mapped_paragraph_index(
                index,
                len(rewritten_paragraphs),
                len(source_paragraphs),
            )
            paragraph_retention = length_retention_rate(
                source_paragraphs[source_index], paragraph, output_language
            )
            if paragraph_retention is None or not 85 <= paragraph_retention <= 115:
                target_indexes.add(index)

    if not target_indexes and hard_rule_issues(
        source, author_context, rewritten, output_language
    ):
        target_indexes.add(0)

    targets: list[dict[str, Any]] = []
    _global_missing_terms = find_missing_required_terms(source, rewritten)
    for index in sorted(target_indexes):
        source_index = _mapped_paragraph_index(
            index,
            len(rewritten_paragraphs),
            len(source_paragraphs),
        )
        _src_para = source_paragraphs[source_index]
        _src_lower = _src_para.casefold()
        _para_missing_terms = [
            t for t in _global_missing_terms if t.casefold() in _src_lower
        ]
        targets.append(
            {
                "paragraph_index": index,
                "source_paragraph": _src_para,
                "previous_paragraph": rewritten_paragraphs[index],
                "previous_context": rewritten_paragraphs[index - 1] if index else "",
                "next_context": (
                    rewritten_paragraphs[index + 1]
                    if index + 1 < len(rewritten_paragraphs)
                    else ""
                ),
                "missing_terms": _para_missing_terms,
                "global_missing_terms": _global_missing_terms,
            }
        )
    return targets


def validate_request(request: RewriteRequest, max_input_chars: int) -> None:
    english = request.workspace_mode == "en"
    if not request.article_to_rewrite:
        raise ValueError("The article to rewrite cannot be empty." if english else "待重寫文章不能為空。")
    if not request.style_reference_text:
        raise ValueError("The style reference cannot be empty." if english else "風格參考文字不能為空。")
    if len(request.article_to_rewrite) > max_input_chars:
        raise ValueError(
            f"The article cannot exceed {max_input_chars:,} characters."
            if english
            else f"待重寫文章不能超過 {max_input_chars:,} 個字元。"
        )
    if len(request.style_reference_text) > max_input_chars:
        raise ValueError(
            f"The style reference cannot exceed {max_input_chars:,} characters."
            if english
            else f"風格參考文字不能超過 {max_input_chars:,} 個字元。"
        )
    if len(request.author_context) > max_input_chars:
        raise ValueError(
            f"The author context cannot exceed {max_input_chars:,} characters."
            if english
            else f"作者背景不能超過 {max_input_chars:,} 個字元。"
        )
    allowed_languages = {
        "zh": {"zh-Hant", "zh-Hans"},
        "en": {"en-GB", "en-US"},
    }
    if request.output_language not in allowed_languages[request.workspace_mode]:
        raise ValueError(
            "The English version only supports British or American English."
            if english
            else "中文版只支援繁體中文或簡體中文輸出。"
        )
    if reference_language_ratio(request.style_reference_text, request.workspace_mode) < 0.7:
        raise ValueError(
            "The English version requires an English style reference (at least 70% English letters)."
            if english
            else "中文版需要中文風格參考文字（中文字符至少佔 70%）。"
        )
    if not request.ownership_confirmed:
        raise ValueError(
            "Please confirm that you own or are authorised to use the style reference."
            if english
            else "請確認參考文字由你創作或已取得使用授權。"
        )


def _prepare_rewrite_result(
    source: str, result: dict[str, Any], english: bool
) -> tuple[str, list[str], bool, bool]:
    article = result.get("rewritten_article")
    report = result.get("style_consistency_report")
    if not isinstance(article, str) or not article.strip():
        raise DeepSeekError(
            "The model result does not contain a valid rewritten article."
            if english
            else "模型結果缺少有效的重寫文章。"
        )
    article, formatting_cleaned = sanitize_plain_text(article)
    article, list_format_cleaned, list_format_issue = normalize_list_format(
        source, article
    )
    if not article:
        raise DeepSeekError(
            "The rewritten article contained no usable plain text."
            if english
            else "模型結果不包含可用的純文字內容。"
        )
    if not isinstance(report, list) or not all(isinstance(item, str) for item in report):
        raise DeepSeekError(
            "The model result does not contain a valid style consistency report."
            if english
            else "模型結果缺少有效的風格一致性簡報。"
        )
    return (
        article,
        report,
        formatting_cleaned or list_format_cleaned,
        list_format_issue,
    )


def _prepare_paragraph_repair_result(
    source: str,
    previous_rewrite: str,
    result: dict[str, Any],
    target_indexes: set[int],
    english: bool,
) -> tuple[str, list[str], bool, bool]:
    """Merge model-supplied paragraph patches while preserving all other text."""
    patches = result.get("paragraph_patches")
    report = result.get("style_consistency_report")
    if not isinstance(patches, list) or not patches:
        raise DeepSeekError(
            "The repair result did not contain paragraph patches."
            if english
            else "修復結果缺少段落補丁。"
        )
    if not isinstance(report, list) or not all(isinstance(item, str) for item in report):
        raise DeepSeekError(
            "The repair result did not contain a valid style consistency report."
            if english
            else "修復結果缺少有效的風格一致性簡報。"
        )

    paragraphs = _paragraphs(previous_rewrite)
    seen: set[int] = set()
    formatting_cleaned = False
    for patch in patches:
        if not isinstance(patch, dict):
            raise DeepSeekError(
                "A paragraph patch has an invalid structure."
                if english
                else "段落補丁結構無效。"
            )
        index = patch.get("paragraph_index")
        paragraph = patch.get("rewritten_paragraph")
        if (
            isinstance(index, bool)
            or not isinstance(index, int)
            or index not in target_indexes
            or index in seen
            or not isinstance(paragraph, str)
            or not paragraph.strip()
        ):
            raise DeepSeekError(
                "A paragraph patch attempted to change an unapproved or invalid paragraph."
                if english
                else "段落補丁嘗試修改未核准或無效的段落。"
            )
        cleaned, changed = sanitize_plain_text(paragraph)
        paras = _paragraphs(cleaned)
        if len(paras) == 0:
            raise DeepSeekError(
                "Each repair patch must contain exactly one paragraph."
                if english
                else "每個修復補丁必須只包含一個段落。"
            )
        if len(paras) > 1:
            # Model returned multiple paragraphs — keep only the first.
            # The hard-rule re-check after repair will catch any issues.
            cleaned = paras[0]
            changed = True
        paragraphs[index] = cleaned
        seen.add(index)
        formatting_cleaned = formatting_cleaned or changed

    merged = "\n\n".join(paragraphs)
    prepared = _prepare_rewrite_result(
        source,
        {
            "rewritten_article": merged,
            "style_consistency_report": report,
        },
        english,
    )
    return (
        prepared[0],
        prepared[1],
        formatting_cleaned or prepared[2],
        prepared[3],
    )


def _rule_candidate_rank(
    source: str,
    author_context: str,
    article: str,
    output_language: str,
) -> tuple[int, int, int, int, float, float]:
    allowed_text = source + "\n" + author_context
    introduced = len(find_added_numbers(allowed_text, article)) + len(
        find_added_identifiers(allowed_text, article)
    )
    missing = (
        len(find_missing_numbers(source, article))
        + len(find_missing_identifiers(source, article))
        + len(find_missing_required_terms(source, article))
    )
    all_checks = hard_rule_checks(source, author_context, article, output_language)
    # 硬限制（句長、句型變化）— 權重最高，必須優先消滅
    _hard_keys = {"sentence_length", "sentence_structure_variety"}
    hard_violations = sum(
        1 for check in all_checks if check["key"] in _hard_keys and not check["passed"]
    )
    # 軟警告（模板句、虛詞密度、金句感等）— 權重較低
    soft_violations = (
        sum(1 for check in all_checks if not check["passed"]) - hard_violations
    )
    retention = length_retention_rate(source, article, output_language) or 0.0
    if 85 <= retention <= 115:
        tier = 3
    elif 80 <= retention <= 130:
        tier = 2
    elif 65 <= retention <= 150:
        tier = 1
    else:
        tier = 0
    return (
        -hard_violations,   # 第一優先：硬限制違規數越少越好
        -soft_violations,   # 第二優先：軟警告數越少越好
        -introduced,
        -missing,
        tier,
        -abs(100 - retention),
        retention,
    )


def _quick_fact_check(
    source: str,
    author_context: str,
    rewritten: str,
    output_language: str = "zh-Hant",
    *,
    processing_mode: str | None = None,
    humanizer_final: bool = False,
) -> bool:
    """Lightweight gate for the humanization pass — only checks mandatory facts.

    Returns True when the polished article preserves all critical identifiers
    and has no hallucinated numbers/URLs/DOIs/ISBNs.  This is intentionally
    looser than hard_rule_acceptance() — the humanization pass should be a
    light touch, not a structural rewrite.

    Stealth modes (brute_force, test_mode_2) relax the
    length-retention window to 75 %–130 % and skip term-preservation checks:
    the priority is cross-model fingerprint disruption, not perfect fidelity.

    When *humanizer_final* is True the number-addition check is skipped and
    the length window is widened to 60 %–150 %.  The Humanizer-zh terminal
    pass is designed to inject concrete details and personal perspective;
    new numbers (dates, quantities, ages) are intentional creative choices,
    not hallucinations.  Only hallucinated identifiers (URLs, DOIs, ISBNs)
    are still gated — those should never appear.
    """
    is_stealth = processing_mode in (
        "brute_force", "test_mode_2",
    )
    allowed_text = source + "\n" + author_context
    # ── Hallucination checks ──────────────────────────────────────
    # Numbers: skipped for Humanizer final — adding concrete numeric
    # details (dates, ages, quantities) is an intentional part of the
    # "lively writing" goal, not hallucination.
    if not humanizer_final and find_added_numbers(allowed_text, rewritten):
        return False
    # Identifiers (URLs, DOIs, ISBNs): always checked — these should
    # never be hallucinated, even in Humanizer final pass.
    if find_added_identifiers(allowed_text, rewritten):
        return False
    # ── Preservation checks — only flag when the source actually has them
    if _identifiers(source) and find_missing_identifiers(source, rewritten):
        return False
    # Stealth modes & Humanizer final: skip term-preservation (minor term
    # drift is acceptable when the goal is breaking AI fingerprint patterns
    # or injecting personal voice).
    if not is_stealth and not humanizer_final and find_missing_required_terms(source, rewritten):
        return False
    # ── Length retention ──────────────────────────────────────────
    retention = length_retention_rate(source, rewritten, output_language)
    if retention is not None:
        if humanizer_final:
            lo, hi = 60, 150  # Humanizer may expand with personal detail
        elif is_stealth:
            lo, hi = 75, 130
        else:
            lo, hi = 85, 115
        if not lo <= retention <= hi:
            return False
    return True


# ── Sentence-level problem detection for Humanizer polish ──────────
# After the first Humanizer final pass, some sentences may still carry
# AI patterns or banned vocabulary.  This function identifies them so a
# second, targeted Humanizer pass can rewrite only those sentences.

# Patterns that are detectable with regex/string-matching (a subset of
# the 24 AI patterns — the rest require semantic judgement).

_HUMANIZER_FILLER_PHRASES_ZH = [
    "值得注意的是", "值得關注的是", "不可否認的是",
    "眾所周知", "不可否認", "值得留意的是", "值得一提的是",
    "引人注目的是", "必須指出的是", "需要強調的是",
]
_HUMANIZER_FILLER_PHRASES_EN = [
    "it is worth noting", "it cannot be denied", "as is well known",
    "it should be noted", "needless to say", "it goes without saying",
    "it is important to note", "it must be emphasized",
]

_HUMANIZER_NEGATION_PATTERNS_ZH = [
    re.compile(r"不是.{1,30}而是"),
    re.compile(r"不僅.{1,20}更是"),
    re.compile(r"與其說.{1,30}不如說"),
    re.compile(r"不僅僅.{1,20}更是"),
]
_HUMANIZER_NEGATION_PATTERNS_EN = [
    re.compile(r"not\s.{1,40}\sbut\s", re.IGNORECASE),
    re.compile(r"not\smerely.{1,30}it\sis", re.IGNORECASE),
    re.compile(r"it\sis\snot\sjust.{1,30}it\sis", re.IGNORECASE),
]

_HUMANIZER_SCOPE_PATTERNS_ZH = [
    re.compile(r"從.{1,40}到.{1,40}"),
    re.compile(r"無論是.{1,25}還是"),
    re.compile(r"涵蓋了.{1,25}各方面"),
]
_HUMANIZER_SCOPE_PATTERNS_EN = [
    re.compile(r"from\s.{1,40}\sto\s", re.IGNORECASE),
    re.compile(r"whether.{1,25}or", re.IGNORECASE),
    re.compile(r"spanning\s.{1,30}across", re.IGNORECASE),
]

_HUMANIZER_VAGUE_PHRASES_ZH = [
    "研究表明", "專家指出", "普遍認為", "據悉", "據稱",
    "數據顯示", "調查顯示", "報告顯示", "資料顯示",
    "學界普遍", "業界普遍",
]
_HUMANIZER_VAGUE_PHRASES_EN = [
    "studies show", "experts suggest", "it is widely believed",
    "research indicates", "data suggests", "according to research",
    "many experts agree",
]

_HUMANIZER_PROMO_WORDS_ZH = [
    "革命性", "顛覆性", "前所未有", "重新定義", "里程碑",
    "開創性", "突破性", "劃時代",
]
_HUMANIZER_PROMO_WORDS_EN = [
    "revolutionary", "groundbreaking", "unprecedented",
    "redefining", "milestone", "game-changing", "paradigm-shifting",
]

_HUMANIZER_POSITIVE_ENDING_ZH = [
    "具有重要意義", "指明了方向", "任重道遠", "具有深遠意義",
    "不可或缺", "不可替代", "為我們指引", "未來可期",
]
_HUMANIZER_POSITIVE_ENDING_EN = [
    "paves the way", "holds great significance",
    "has important implications", "will undoubtedly",
    "serves as a testament",
]

_HUMANIZER_QUALIFIERS_ZH = ["可能", "或許", "在一定程度上", "取決於", "相對", "較為", "某種程度上"]
_HUMANIZER_QUALIFIERS_EN = ["perhaps", "to some extent", "it depends", "arguably", "relatively", "somewhat"]


def _detect_problematic_sentences(
    article: str,
    output_language: str,
) -> tuple[list[int], int]:
    """Return indices of sentences that still contain AI patterns or banned words.

    Returns (flagged_indices, total_sentences).  An empty flagged list means
    the article is clean enough to skip the second polish pass.
    """
    is_chinese = output_language.startswith("zh-")

    # ── Sentence splitting ─────────────────────────────────────────
    if is_chinese:
        parts = re.split(r"(?<=[。！？；])", article)
    else:
        parts = re.split(r"(?<=[.!?;])\s+", article)
    sentences = [p.strip() for p in parts if p.strip()]
    total = len(sentences)
    if total == 0:
        return [], 0

    # ── Load language-specific checks ──────────────────────────────
    banned_words: list[str] = HUMANIZER_BANNED_WORDS_ZH if is_chinese else HUMANIZER_BANNED_WORDS_EN
    filler_phrases = _HUMANIZER_FILLER_PHRASES_ZH if is_chinese else _HUMANIZER_FILLER_PHRASES_EN
    negation_patterns = _HUMANIZER_NEGATION_PATTERNS_ZH if is_chinese else _HUMANIZER_NEGATION_PATTERNS_EN
    scope_patterns = _HUMANIZER_SCOPE_PATTERNS_ZH if is_chinese else _HUMANIZER_SCOPE_PATTERNS_EN
    vague_phrases = _HUMANIZER_VAGUE_PHRASES_ZH if is_chinese else _HUMANIZER_VAGUE_PHRASES_EN
    promo_words = _HUMANIZER_PROMO_WORDS_ZH if is_chinese else _HUMANIZER_PROMO_WORDS_EN
    positive_ending = _HUMANIZER_POSITIVE_ENDING_ZH if is_chinese else _HUMANIZER_POSITIVE_ENDING_EN
    qualifiers = _HUMANIZER_QUALIFIERS_ZH if is_chinese else _HUMANIZER_QUALIFIERS_EN

    flagged: list[int] = []

    for i, sent in enumerate(sentences):
        sent_lower = sent.lower()
        problems = 0

        # 1. Banned words
        if any(word in sent for word in banned_words):
            problems += 1

        # 2. Filler phrases (pattern 22)
        if any(phrase.lower() in sent_lower for phrase in filler_phrases):
            problems += 1

        # 3. Negative parallelism (pattern 9)
        if any(pat.search(sent) for pat in negation_patterns):
            problems += 1

        # 4. False scope (pattern 12)
        if any(pat.search(sent) for pat in scope_patterns):
            problems += 1

        # 5. Vague attribution (pattern 5)
        if any(phrase in sent for phrase in vague_phrases):
            problems += 1

        # 6. Promotional language (pattern 4)
        if any(word in sent for word in promo_words):
            problems += 1

        # 7. Abstract noun stacking (化/性/度 ≥3) — zh only
        if is_chinese:
            if len(re.findall(r"[化性度]", sent)) >= 3:
                problems += 1

        # 8. Over-qualification density — ≥3 qualifiers in one sentence
        qual_count = sum(1 for q in qualifiers if q in sent)
        if qual_count >= 3:
            problems += 1

        # 9. Positive conclusion — only check last 2 sentences
        if i >= total - 2:
            if any(phrase in sent for phrase in positive_ending):
                problems += 1

        # 10. Sentence length
        if len(sent) > 60:
            problems += 1

        if problems > 0:
            flagged.append(i)

    return flagged, total


def _paragraph_light_check(
    paragraph: str, source: str, author_context: str
) -> bool:
    """Per-paragraph lightweight gate: no hallucinated numbers or identifiers.

    Unlike _quick_fact_check this only checks insertion (hallucination),
    not preservation or length — a single paragraph can't preserve all
    source facts alone.
    """
    allowed = source + "\n" + author_context
    if find_added_numbers(allowed, paragraph):
        return False
    if find_added_identifiers(allowed, paragraph):
        return False
    return bool(paragraph.strip())


def _degraded_humanization_merge(
    original: str,
    polished: str,
    source: str,
    author_context: str,
) -> tuple[str, int]:
    """Merge polished paragraphs that pass light check; keep originals for failures.

    When the full-article _quick_fact_check rejects a humanization draft,
    this function attempts a paragraph-by-paragraph salvage: each paragraph
    that passes a lightweight halllucination gate is kept from the polished
    version; paragraphs that fail revert to the original.

    Returns (merged_article, kept_paragraph_count).
    """
    original_paras = [p for p in original.split("\n") if p.strip() or p == ""]
    polished_paras = [p for p in polished.split("\n") if p.strip() or p == ""]
    # Align by paragraph count — if the polished version has a different
    # number of paragraphs we fall back to the original for safety.
    if len(polished_paras) != len(original_paras) or len(original_paras) == 0:
        return original, 0

    merged: list[str] = []
    kept = 0
    for i, (orig_p, pol_p) in enumerate(zip(original_paras, polished_paras)):
        # Empty / newline-only paragraphs pass through unchanged
        if not orig_p.strip() and not pol_p.strip():
            merged.append(pol_p)
            continue
        if not pol_p.strip():
            merged.append(orig_p)
            continue
        if _paragraph_light_check(pol_p, source, author_context):
            merged.append(pol_p)
            kept += 1
        else:
            merged.append(orig_p)

    return "\n".join(merged), kept


# ── Content deduplication (P2: AI repetition detection) ─────────────────
# AI models with long contexts sometimes repeat the same golden sentence,
# case citation, or key example verbatim — a human author never writes
# the same thing twice in the same article.  This local pass detects
# near-duplicate sentences and removes the later occurrences.


def _sentence_ngram_signature(text: str, n: int = 3) -> frozenset[str]:
    """Character n-gram set for Jaccard similarity of two sentences."""
    cleaned = text.strip()
    if len(cleaned) < n:
        return frozenset([cleaned])
    return frozenset(cleaned[i : i + n] for i in range(len(cleaned) - n + 1))


def _simple_split_sentences(article: str) -> list[tuple[int, int, str]]:
    """Split article into sentences; returns (start, end, sentence) tuples.

    Handles Chinese full stops (。！？) and English sentence boundaries
    (period, exclamation, question mark followed by space/capital).
    """
    boundaries: list[int] = [0]
    i = 0
    while i < len(article):
        ch = article[i]
        if ch in "\n":
            # Paragraph break is a hard sentence boundary
            boundaries.append(i)
            ni = i + 1
            if ni < len(article) and article[ni] == "\n":
                ni += 1
            if ni < len(article):
                boundaries.append(ni)
            i = ni
            continue
        if ch in "。！？\n":
            boundaries.append(i + 1)
        elif ch in ".!?":
            # English sentence boundary — need space/capital/eol after
            after = article[i + 1 : i + 3] if i + 2 < len(article) else article[i + 1 :]
            if not after or after[0] in " \n" or (after[0].isascii() and after[0].isupper()):
                boundaries.append(i + 1)
        i += 1
    # Always include end
    if not boundaries or boundaries[-1] < len(article):
        boundaries.append(len(article))
    # Build sentencestuple list
    result: list[tuple[int, int, str]] = []
    for j in range(len(boundaries) - 1):
        start = boundaries[j]
        end = boundaries[j + 1]
        sent = article[start:end].strip()
        if sent:
            result.append((start, end, sent))
    return result


def _detect_repeated_content(
    article: str, english: bool = False
) -> list[dict[str, Any]]:
    """Find near-duplicate sentences within the same article.

    Returns a list of dicts:
        {"first": (start, end, text), "second": (start, end, text), "similarity": float}

    Only considers sentences with at least 15 characters (Chinese) / 40 chars (English).
    Two sentences are flagged when character 3-gram Jaccard ≥ 0.72.
    """
    min_len = 40 if english else 15
    sentences = _simple_split_sentences(article)
    # Only compare sentences long enough to carry meaning
    candidates = [
        (s, e, t, _sentence_ngram_signature(t))
        for (s, e, t) in sentences
        if len(t) >= min_len
    ]
    duplicates: list[dict[str, Any]] = []
    # O(n²) comparison, but n is small (tens of sentences, not thousands)
    for i in range(len(candidates)):
        si, ei, ti, sig_i = candidates[i]
        for j in range(i + 1, len(candidates)):
            sj, ej, tj, sig_j = candidates[j]
            sim = len(sig_i & sig_j) / max(len(sig_i | sig_j), 1)
            if sim >= 0.72:
                duplicates.append({
                    "first": (si, ei, ti),
                    "second": (sj, ej, tj),
                    "similarity": round(sim, 3),
                })
    return duplicates


def _deduplicate_article(article: str, duplicates: list[dict[str, Any]]) -> str:
    """Remove later occurrences of duplicated sentences from the article.

    For each duplicate pair we remove the *second* occurrence.  When the
    removed sentence is inside a paragraph we splice its surrounding context
    back together.  When it spans one or more full paragraphs we drop them.
    """
    if not duplicates:
        return article
    # Collect removal spans (start, end) — work backwards to preserve indices
    spans = sorted(
        [(d["second"][0], d["second"][1]) for d in duplicates],
        key=lambda x: x[0],
        reverse=True,
    )
    chars = list(article)
    for start, end in spans:
        if start > len(chars) or end > len(chars):
            continue
        # Expand to paragraph boundaries so we don't leave orphaned newlines
        # Walk left to a paragraph boundary
        left = start
        while left > 0 and chars[left - 1] != "\n":
            left -= 1
        if left > 0 and chars[left - 1] == "\n":
            left -= 1  # eat one leading newline
        # Walk right to a paragraph boundary
        right = end
        while right < len(chars) and chars[right] != "\n":
            right += 1
        # Drop the span
        del chars[left:right]
    return "".join(chars)


# ── Human imperfection injection (P0: anti-cleanliness) ─────────────
# AI detectors flag text that is "too clean" — no typos, no self-correction,
# no half-abandoned thoughts.  Real human writing always has some noise.
# These functions inject controlled imperfections that readers barely notice
# but that break the statistical "cleanliness" signature detectors rely on.

# Common native-speaker typos that don't change meaning in context
_ZH_TYPO_MAP: list[tuple[str, str]] = [
    ("的", "得"),   # most common native error
    ("在", "再"),   # second most common
    ("做", "作"),   # very common in casual writing
]
_EN_TYPO_MAP: list[tuple[str, str]] = [
    (" its ", " it's "),
    (" their ", " there "),
    (" to ", " too "),
]
# Words where a doubled letter can be dropped
_EN_DOUBLE_LETTER_WORDS: list[str] = [
    "occurring", "occurred", "planned", "planning",
    "referred", "referring", "committed",
]

_ZH_SELF_CORRECTION_PATTERNS: list[str] = [
    "\n\n不對，我想錯了——",
    "\n\n等等，前面那段的前提其實有問題——",
    "\n\n說真的，寫到這裡我自己也不太確定了。",
    "\n\n老實講，上面那個結論可能下得太快了——",
]
_EN_SELF_CORRECTION_PATTERNS: list[str] = [
    "\n\nActually, wait — that's not quite right —",
    "\n\nHang on, the assumption I just made is wrong —",
    "\n\nHonestly, I'm not even sure about this myself.",
    "\n\nI might be wrong about this, but —",
]

_ZH_TRAILING_THOUGHTS: list[str] = [
    "這個方向值得繼續挖，但——算了，先回到正題。",
    "也許還有另一種解釋……不過那不是現在的重點。",
    "這裡面還有一個問題——但今天先不展開了。",
]
_EN_TRAILING_THOUGHTS: list[str] = [
    "I was going to explore this further, but — anyway, back to the point.",
    "Maybe there's another explanation… but that's not the point right now.",
    "There's more to say here — but I'll save that for another time.",
]

_SELF_CORRECTION_PATTERN = re.compile(
    r"不對[,，]|我想錯了|等等[,，].{0,20}有問題|說真的[,，].{0,20}不(?:太|確)定|"
    r"(?:actually|hang on|honestly)[\s,].{0,30}(?:wrong|not sure|not quite right)",
    re.IGNORECASE,
)
_TRAILING_THOUGHT_PATTERN = re.compile(
    r"——算了|——但[^—]{0,20}(?:先|不)|……不過|……但是|"
    r"— (?:anyway|but)[^—]{0,30}(?:point|now)|… but",
    re.IGNORECASE,
)
_TYPO_PATTERN_ZH = re.compile(r"得(?!了|到|知|罪|以|過|益|分|意|救|獎)")
_TYPO_PATTERN_EN = re.compile(
    r"\bit's\b|\bthere\b|\btoo\b", re.IGNORECASE
)


def _count_imperfections(text: str, chinese: bool) -> int:
    """Count existing human-like imperfections in the text."""
    count = 0
    if _SELF_CORRECTION_PATTERN.search(text):
        count += 1
    if _TRAILING_THOUGHT_PATTERN.search(text):
        count += 1
    if chinese:
        if _TYPO_PATTERN_ZH.search(text):
            count += 1
    else:
        if _TYPO_PATTERN_EN.search(text):
            count += 1
    return count


def _inject_typo(text: str, chinese: bool) -> str | None:
    """Inject one native-speaker-level typo. Returns None if no safe position."""
    paragraphs = _paragraphs(text)
    if not paragraphs:
        return None

    if chinese:
        # Find a 的 that's safe to replace with 得
        for i, para in enumerate(paragraphs):
            # Find 的 preceded and followed by CJK chars (not at word boundaries)
            for match in re.finditer(r"[一-鿿]的[一-鿿]", para):
                if i == 0 and match.start() < 20:
                    continue  # too close to title / first sentence
                pos = match.start() + 1
                paragraphs[i] = para[:pos] + "得" + para[pos + 1:]
                return "\n\n".join(paragraphs)
    else:
        # Find "its" (possessive) to replace with "it's"
        for i, para in enumerate(paragraphs):
            match = re.search(r"\bits\b", para, re.IGNORECASE)
            if match:
                original = para[match.start():match.end()]
                replacement = "it's" if original[0].islower() else "It's"
                paragraphs[i] = para[:match.start()] + replacement + para[match.end():]
                return "\n\n".join(paragraphs)

    return None


def _inject_self_correction(text: str, chinese: bool) -> str | None:
    """Insert a self-correction moment between two paragraphs."""
    paragraphs = _paragraphs(text)
    if len(paragraphs) < 3:
        return None
    # Pick a paragraph boundary in the middle third of the article
    start = len(paragraphs) // 3
    end = 2 * len(paragraphs) // 3
    insert_at = max(start, min(end - 1, len(paragraphs) // 2))
    if insert_at >= len(paragraphs) - 1:
        insert_at = len(paragraphs) - 2

    patterns = _ZH_SELF_CORRECTION_PATTERNS if chinese else _EN_SELF_CORRECTION_PATTERNS
    correction = patterns[random.randint(0, len(patterns) - 1)]

    # Insert self-correction as a standalone short paragraph
    paragraphs.insert(insert_at + 1, correction.lstrip("\n"))
    return "\n\n".join(paragraphs)


def _inject_trailing_thought(text: str, chinese: bool) -> str | None:
    """Append a half-abandoned thought to a paragraph in the latter half."""
    paragraphs = _paragraphs(text)
    if len(paragraphs) < 2:
        return None
    # Target a paragraph in the latter half
    target = len(paragraphs) * 3 // 4
    if target >= len(paragraphs):
        target = len(paragraphs) - 1

    thoughts = _ZH_TRAILING_THOUGHTS if chinese else _EN_TRAILING_THOUGHTS
    thought = thoughts[random.randint(0, len(thoughts) - 1)]

    # Append to the target paragraph
    paragraphs[target] = paragraphs[target].rstrip() + " " + thought
    return "\n\n".join(paragraphs)


def inject_human_imperfections(
    text: str, output_language: str, logic_humanization: int
) -> tuple[str, list[str]]:
    """Inject controlled human-like imperfections to defeat AI cleanliness detection.

    Only activates when logic_humanization >= 40.  Returns (modified_text, changes).
    Each imperfection type is injected at most once; existing imperfections are
    counted first so we don't over-do it.
    """
    if logic_humanization < 40 or not text.strip():
        return text, []

    chinese = output_language.startswith("zh-")
    existing = _count_imperfections(text, chinese)
    target = 2 if logic_humanization >= 70 else 1
    needed = max(0, target - existing)
    if needed <= 0:
        return text, []

    changes: list[str] = []
    article = text

    # Try self-correction first (highest detection impact)
    if needed > 0 and not (_SELF_CORRECTION_PATTERN.search(article)):
        result = _inject_self_correction(article, chinese)
        if result is not None:
            article = result
            changes.append(
                "插入自我糾正（寫到一半發現前提有問題並轉向）"
                if chinese
                else "Inserted self-correction (mid-thought reversal)"
            )
            needed -= 1

    # Then a trailing thought
    if needed > 0 and not (_TRAILING_THOUGHT_PATTERN.search(article)):
        result = _inject_trailing_thought(article, chinese)
        if result is not None:
            article = result
            changes.append(
                "插入寫一半放棄的句子（中斷思路後回到正題）"
                if chinese
                else "Inserted half-abandoned thought"
            )
            needed -= 1

    # Finally a typo (subtle, 1 per article max)
    if needed > 0:
        typo_check = _TYPO_PATTERN_ZH if chinese else _TYPO_PATTERN_EN
        if not typo_check.search(article):
            result = _inject_typo(article, chinese)
            if result is not None:
                article = result
                changes.append(
                    "注入一個母語者常見錯字（的→得 或 在→再）"
                    if chinese
                    else "Injected one native-speaker typo"
                )

    return article, changes


def _select_client(
    provider: Provider,
    primary: DeepSeekClient,
    zhipu: Any,
    siliconflow: Any,
    volcengine: Any = None,
) -> Any:
    """Route to the provider's client based on the policy setting.

    Returns the provider-specific client when available, falling back
    to the DeepSeek primary for backward compatibility.
    """
    secondary: Any = None
    if provider == "zhipu":
        secondary = zhipu
    elif provider == "siliconflow":
        secondary = siliconflow
    elif provider == "volcengine":
        secondary = volcengine
    # "deepseek" or missing client → primary
    if secondary is not None:
        return secondary
    return primary


def _model_for(
    client: Any,
    fallback: str | None,
    zhipu: Any,
    siliconflow: Any = None,
    volcengine: Any = None,
) -> str | None:
    """Return *fallback* for the DeepSeek primary, ``None`` for a secondary
    provider (so it uses its own default model)."""
    if zhipu is not None and client is zhipu:
        return None
    if siliconflow is not None and client is siliconflow:
        return None
    if volcengine is not None and client is volcengine:
        return None
    return fallback


async def _run_translation_chain(
    article: str,
    output_language: str,
    deepseek_client: Any,
    zhipu_client: Any,
    siliconflow_client: Any,
    volcengine_client: Any = None,
    operation_logs: list[dict[str, Any]] | None = None,
    workspace_mode: str = "zh",
) -> tuple[str, dict[str, Any]]:
    """Brute Force 3-hop translation chain with dynamic language routing.

    Chinese output (zh-Hant / zh-Hans):  ZH → EN → JA → ZH
    English output (en-GB / en-US):     EN → JA → ZH → EN

    Each hop uses a different model family to maximise structural disruption.
    Hops 1 & 2 use high temperature (1.2) for creative variation; Hop 3 uses
    low temperature (0.3) for accuracy in the final output.

    Returns ``(translated_text, chain_status)`` where *chain_status* is a
    dict with keys ``pipeline_status``, ``completed_hops``,
    ``fallback_reason``, and ``required_providers``.
    """
    english = workspace_mode == "en"
    is_english_output = output_language.startswith("en-")
    started = __import__("time").perf_counter()

    # ── Determine translation route ────────────────────────────────────
    if is_english_output:
        # English flow: EN → JA → ZH → EN
        _hop1_label = "Brute Force hop 1 (EN→JA)" if english else "暴力模式第1跳（英→日）"
        _hop2_label = "Brute Force hop 2 (JA→ZH)" if english else "暴力模式第2跳（日→中）"
        _hop3_label = "Brute Force hop 3 (ZH→EN)" if english else "暴力模式第3跳（中→英）"
        _hop1_fn = build_translate_en_ja_messages
        _hop2_fn = lambda txt: build_translate_ja_zh_messages(txt, output_language)
        _hop3_fn = build_translate_zh_en_final_messages
        _hop2_provider = zhipu_client
        _hop2_missing_msg = (
            "Brute Force requires GLM (Zhipu) for the JA→ZH translation hop."
            if english
            else "暴力模式需要 GLM（智譜）完成日→中翻譯跳。"
        )
        _hop3_provider = volcengine_client or siliconflow_client
        _hop3_missing_msg = (
            "Brute Force requires Volcengine (Doubao) for the ZH→EN translation hop."
            if english
            else "暴力模式需要豆包（火山引擎）完成中→英翻譯跳。"
        )
    else:
        # Chinese flow: ZH → EN → JA → ZH
        _hop1_label = "Brute Force hop 1 (ZH→EN)" if english else "暴力模式第1跳（中→英）"
        _hop2_label = "Brute Force hop 2 (EN→JA)" if english else "暴力模式第2跳（英→日）"
        _hop3_label = "Brute Force hop 3 (JA→ZH)" if english else "暴力模式第3跳（日→中）"
        _hop1_fn = build_translate_zh_en_messages
        _hop2_fn = build_translate_en_ja_messages
        _hop3_fn = lambda txt: build_translate_ja_zh_messages(txt, output_language)
        _hop2_provider = zhipu_client
        _hop2_missing_msg = (
            "Brute Force requires GLM (Zhipu) for the EN→JA translation hop."
            if english
            else "暴力模式需要 GLM（智譜）完成英→日翻譯跳。"
        )
        _hop3_provider = volcengine_client or siliconflow_client
        _hop3_missing_msg = (
            "Brute Force requires Volcengine (Doubao) for the JA→ZH translation hop."
            if english
            else "暴力模式需要豆包（火山引擎）完成日→中翻譯跳。"
        )

    chain_status: dict[str, Any] = {
        "pipeline_status": "completed",
        "completed_hops": 0,
        "fallback_reason": None,
        "required_providers": ["deepseek", "zhipu", "volcengine"],
    }

    # ── Hop 1: DeepSeek, temp 1.2 ─────────────────────────────────────
    _hop1_started = __import__("time").perf_counter()
    try:
        hop1_result = await deepseek_client.complete_json(
            _hop1_fn(article),
            temperature=1.2,
            stage=_hop1_label,
            operation_logs=operation_logs,
            workspace_mode=workspace_mode,
        )
        hop1_text = hop1_result.get("translated_text") or hop1_result.get("text") or ""
        if not hop1_text:
            raise ValueError("empty translation")
        chain_status["completed_hops"] = 1
    except (ValueError, Exception) as exc:
        chain_status["pipeline_status"] = "partial"
        chain_status["fallback_reason"] = (
            f"Hop 1 failed: {exc}" if english else f"第1跳失敗：{exc}"
        )
        append_operation_log(
            operation_logs,
            stage=_hop1_label,
            api_status="ERROR",
            duration_ms=round((__import__("time").perf_counter() - _hop1_started) * 1000),
            level="error",
            message=str(exc),
        )
        raise
    append_operation_log(
        operation_logs,
        stage=_hop1_label,
        api_status="HTTP 200",
        duration_ms=round((__import__("time").perf_counter() - _hop1_started) * 1000),
        message=(
            f"Translated {len(article)} → {len(hop1_text)} chars."
            if english
            else f"已翻譯 {len(article)} → {len(hop1_text)} 字。"
        ),
    )
    if operation_logs:
        operation_logs[-1]["intermediate_article"] = hop1_text
        operation_logs[-1]["intermediate_article_preview"] = hop1_text[:120]

    # ── Hop 2: GLM (Zhipu), temp 1.2 ──────────────────────────────────
    if _hop2_provider is None:
        chain_status["pipeline_status"] = "partial"
        chain_status["fallback_reason"] = _hop2_missing_msg
        raise DeepSeekError(_hop2_missing_msg, api_status="MISSING CLIENT")
    _hop2_started = __import__("time").perf_counter()
    try:
        hop2_result = await _hop2_provider.complete_json(
            _hop2_fn(hop1_text),
            temperature=1.0,  # GLM ceiling; DeepSeek hop 1 uses 1.2
            stage=_hop2_label,
            operation_logs=operation_logs,
            workspace_mode=workspace_mode,
        )
        hop2_text = hop2_result.get("translated_text") or hop2_result.get("text") or ""
        if not hop2_text:
            raise ValueError("empty translation")
        chain_status["completed_hops"] = 2
    except (ValueError, Exception) as exc:
        chain_status["pipeline_status"] = "partial"
        chain_status["fallback_reason"] = (
            f"Hop 2 failed: {exc}" if english else f"第2跳失敗：{exc}"
        )
        append_operation_log(
            operation_logs,
            stage=_hop2_label,
            api_status="ERROR",
            duration_ms=round((__import__("time").perf_counter() - _hop2_started) * 1000),
            level="error",
            message=str(exc),
        )
        raise
    append_operation_log(
        operation_logs,
        stage=_hop2_label,
        api_status="HTTP 200",
        duration_ms=round((__import__("time").perf_counter() - _hop2_started) * 1000),
        message=(
            f"Translated {len(hop1_text)} → {len(hop2_text)} chars."
            if english
            else f"已翻譯 {len(hop1_text)} → {len(hop2_text)} 字。"
        ),
    )
    if operation_logs:
        operation_logs[-1]["intermediate_article"] = hop2_text
        operation_logs[-1]["intermediate_article_preview"] = hop2_text[:120]

    # ── Hop 3: Qwen / SiliconFlow, temp 0.3 ───────────────────────────
    if _hop3_provider is None:
        chain_status["pipeline_status"] = "partial"
        chain_status["fallback_reason"] = _hop3_missing_msg
        raise DeepSeekError(_hop3_missing_msg, api_status="MISSING CLIENT")
    _hop3_started = __import__("time").perf_counter()
    try:
        hop3_result = await _hop3_provider.complete_json(
            _hop3_fn(hop2_text),
            temperature=0.3,
            stage=_hop3_label,
            operation_logs=operation_logs,
            workspace_mode=workspace_mode,
        )
        hop3_text = hop3_result.get("translated_text") or hop3_result.get("text") or ""
        if not hop3_text:
            raise ValueError("empty translation")
        chain_status["completed_hops"] = 3
    except (ValueError, Exception) as exc:
        chain_status["pipeline_status"] = "partial"
        chain_status["fallback_reason"] = (
            f"Hop 3 failed: {exc}" if english else f"第3跳失敗：{exc}"
        )
        append_operation_log(
            operation_logs,
            stage=_hop3_label,
            api_status="ERROR",
            duration_ms=round((__import__("time").perf_counter() - _hop3_started) * 1000),
            level="error",
            message=str(exc),
        )
        raise
    append_operation_log(
        operation_logs,
        stage=_hop3_label,
        api_status="HTTP 200",
        duration_ms=round((__import__("time").perf_counter() - _hop3_started) * 1000),
        message=(
            f"Finalised {len(hop2_text)} → {len(hop3_text)} chars."
            if english
            else f"已定稿 {len(hop2_text)} → {len(hop3_text)} 字。"
        ),
    )
    if operation_logs:
        operation_logs[-1]["intermediate_article"] = hop3_text
        operation_logs[-1]["intermediate_article_preview"] = hop3_text[:120]

    _total_ms = round((__import__("time").perf_counter() - started) * 1000)
    append_operation_log(
        operation_logs,
        stage="Brute Force complete" if english else "暴力模式完成",
        api_status="HTTP 200",
        duration_ms=_total_ms,
        message=(
            f"3-hop chain: {len(article)} → {len(hop1_text)} → "
            f"{len(hop2_text)} → {len(hop3_text)} chars in {_total_ms} ms."
            if english
            else f"3 跳鏈：{len(article)} → {len(hop1_text)} → "
            f"{len(hop2_text)} → {len(hop3_text)} 字，共 {_total_ms} ms。"
        ),
    )

    return hop3_text.strip(), chain_status


async def run_rewrite(
    request: RewriteRequest,
    client: DeepSeekClient,
    operation_logs: list[dict[str, Any]] | None = None,
    *,
    zhipu_client: Any = None,
    siliconflow_client: Any = None,
    volcengine_client: Any = None,
    cached_style_profile: dict[str, Any] | None = None,
    on_style_profile_ready: Callable[[dict[str, Any]], int] | None = None,
    on_rewrite_delta: Callable[[str], None] | None = None,
) -> tuple[
    dict[str, Any],
    str,
    list[str],
    list[str],
    list[dict[str, Any]],
    dict[str, Any],
]:
    logs = operation_logs if operation_logs is not None else []
    mode_policy = policy_for(request.processing_mode)

    # ── Provider pre-flight check ──────────────────────────────────────
    # Fail BEFORE any API call if required providers are unconfigured.
    _settings = getattr(client, "settings", None)
    if _settings is not None:
        validate_providers(request.processing_mode, _settings)

    # ── Pre-process: strip residual AI chat responses from user input ──
    # Users sometimes paste articles that contain AI meta-responses
    # (apologies, corrections, "You are correct that…"). Remove them
    # before processing and notify the user in the final response.
    removed_meta_snippets: list[str] = []
    cleaned_article, removed_meta_snippets = strip_ai_meta_responses(
        request.article_to_rewrite, request.workspace_mode
    )
    if removed_meta_snippets:
        request.article_to_rewrite = cleaned_article
        append_operation_log(
            logs,
            stage=(
                "AI meta-response stripped"
                if request.workspace_mode == "en"
                else "已移除 AI 回應殘留"
            ),
            api_status="LOCAL",
            duration_ms=0,
            level="warning",
            message=(
                f"Removed {len(removed_meta_snippets)} AI meta-response snippet(s) "
                f"from the input article before processing."
                if request.workspace_mode == "en"
                else f"已從輸入文章中移除 {len(removed_meta_snippets)} 處 AI 回應殘留，"
                f"再進行處理。"
            ),
        )

    # Reproduction policies select models explicitly. Stealth policies preserve
    # the existing primary/light model split and default thinking behaviour.
    client_settings = getattr(client, "settings", None)
    _light_model = getattr(client_settings, "light_model", None)
    if not isinstance(_light_model, str) or not _light_model.strip():
        _light_model = None
    _style_model: str | None = (
        _light_model if mode_policy.style_model == "light" else None
    )
    _rewrite_model: str | None = (
        _light_model if mode_policy.rewrite_model == "light" else None
    )
    _rewrite_token_budget = output_token_budget(
        len(request.article_to_rewrite),
        request.output_language,
    )
    _is_stealth = mode_policy.name in ("test_mode_1", "test_mode_2")
    effective_error_injection = (
        0 if (mode_policy.reproduction and not _is_stealth) else request.error_injection
    )
    effective_grammar_swapping = (
        0 if (mode_policy.reproduction and not _is_stealth) else request.grammar_swapping
    )

    def reproduction_call_options(max_tokens: int) -> dict[str, Any]:
        if not mode_policy.reproduction:
            return {}
        return {
            "thinking": mode_policy.thinking_enabled,
            "max_tokens": max_tokens,
        }

    if cached_style_profile is not None:
        style_profile = cached_style_profile
        append_operation_log(
            logs,
            stage="Style profile cache" if request.workspace_mode == "en" else "風格檔案快取",
            api_status="CACHE HIT",
            duration_ms=0,
            message=(
                "Reused the style profile from an exact matching reference."
                if request.workspace_mode == "en"
                else "已重用完全相同參考文字的風格檔案。"
            ),
        )
    else:
        # Check built-in exemplar profiles before making an API call.
        exemplar_profile = get_exemplar_profile(request.style_reference_text)
        if exemplar_profile is not None:
            style_profile = exemplar_profile
            append_operation_log(
                logs,
                stage=(
                    "Exemplar profile"
                    if request.workspace_mode == "en"
                    else "風格模範預存檔"
                ),
                api_status="CACHE HIT",
                duration_ms=0,
                message=(
                    "Used the pre-computed style profile for this exemplar writer."
                    if request.workspace_mode == "en"
                    else "已使用此作家風格模範的預先分析結果，跳過風格分析。"
                ),
            )
        else:
            style_profile = await client.complete_json(
                build_style_messages(
                    request.style_reference_text, request.workspace_mode
                ),
                temperature=0.2,
                model=_style_model,
                stage="Style analysis" if request.workspace_mode == "en" else "風格分析",
                operation_logs=logs,
                workspace_mode=request.workspace_mode,
                **reproduction_call_options(8_192),
            )
            if on_style_profile_ready is not None:
                on_style_profile_ready(style_profile)

    # ── Token diversity scaling (logic_humanization → bolder choices) ──
    lh_f_mult, lh_p_mult, lh_tp_cut = logic_penalty_scale(request.logic_humanization)

    # ── Mode flags ─────────────────────────────────────────────────────
    turbo = mode_policy.name == "turbo"
    fast_mode = request.processing_mode == "fast_reproduce"
    is_stealth = request.processing_mode in ("test_mode_2",)
    is_brute_force = request.processing_mode == "brute_force"
    is_test_mode_1 = request.processing_mode == "test_mode_1"
    is_test_mode_2 = request.processing_mode == "test_mode_2"
    is_either_test_mode = is_test_mode_1 or is_test_mode_2

    _rewrite_temp = map_temperature(request.temperature)

    # ── Article Rewrite ──────────────────────────────────────────────
    # test_mode_1 and test_mode_2 use the standard rewrite here;
    # Humanizer-zh runs as the FINAL pass after the pipeline (see below).
    rewrite_result = await client.complete_json(
        build_rewrite_messages(
            request.article_to_rewrite,
            style_profile,
            author_context=request.author_context,
            output_language=request.output_language,
            error_injection=effective_error_injection,
            grammar_swapping=effective_grammar_swapping,
            logic_humanization=request.logic_humanization,
            noun_humanization=request.noun_humanization,
            max_output_chars=int(len(request.article_to_rewrite) * 1.15),
        ),
        temperature=_rewrite_temp,
        model=_rewrite_model,
        frequency_penalty=round(0.40 * lh_f_mult, 2),
        presence_penalty=round(0.30 * lh_p_mult, 2),
        top_p=round(0.88 - lh_tp_cut, 2),
        stage="Article rewrite" if request.workspace_mode == "en" else "文章重寫",
        operation_logs=logs,
        workspace_mode=request.workspace_mode,
        stream=mode_policy.reproduction,
        on_delta=on_rewrite_delta,
        **reproduction_call_options(_rewrite_token_budget),
    )
    warnings: list[str] = []
    if removed_meta_snippets:
        snippets_preview = "、".join(
            f"「{s}」" for s in removed_meta_snippets[:5]
        )
        warnings.append(
            f"Removed {len(removed_meta_snippets)} AI chat response snippet(s) "
            f"from your input before processing: {snippets_preview}"
            if request.workspace_mode == "en"
            else f"已從你的輸入中移除 {len(removed_meta_snippets)} 處 AI 聊天回應殘留，"
            f"再進行處理：{snippets_preview}"
        )
    english_output = request.workspace_mode == "en"
    # Normalise humanizer-style "report" key → "style_consistency_report"
    if "report" in rewrite_result and "style_consistency_report" not in rewrite_result:
        rewrite_result["style_consistency_report"] = rewrite_result.pop("report")
    article, report, formatting_cleaned, list_format_issue = _prepare_rewrite_result(
        request.article_to_rewrite, rewrite_result, english_output
    )

    # ── 中途稿：初始改寫輸出
    if logs:
        logs[-1]["intermediate_article"] = article
        logs[-1]["intermediate_article_preview"] = article[:120]

    # ── Brute Force: 3-hop translation chain ────────────────────────────
    # After the fast-reproduce draft, run a 3-hop translation chain to
    # structurally disrupt AI token fingerprints via cross-language /
    # cross-model variation.
    #
    # Route depends on output language:
    #   Chinese output:  ZH → EN → JA → ZH
    #   English output:  EN → JA → ZH → EN
    #
    # Skip all standard post-processing (evaluation, evasion, humanization, etc.)
    if is_brute_force:
        is_english_out = request.output_language.startswith("en-")
        chain_desc_zh = (
            "暴力模式 3 跳翻譯鏈：英→日→中→英"
            if is_english_out
            else "暴力模式 3 跳翻譯鏈：中→英→日→中"
        )
        chain_desc_en = (
            "Brute Force 3-hop translation chain: EN→JA→ZH→EN"
            if is_english_out
            else "Brute Force 3-hop translation chain: ZH→EN→JA→ZH"
        )

        # Default chain status (used when the chain never starts or fails).
        chain_status: dict[str, Any] = {
            "pipeline_status": "failed",
            "completed_hops": 0,
            "fallback_reason": None,
            "required_providers": ["deepseek", "zhipu", "volcengine"],
        }
        try:
            article, chain_status = await _run_translation_chain(
                article=article,
                output_language=request.output_language,
                deepseek_client=client,
                zhipu_client=zhipu_client,
                siliconflow_client=siliconflow_client,
                volcengine_client=volcengine_client,
                operation_logs=logs,
                workspace_mode=request.workspace_mode,
            )
        except Exception as exc:
            chain_status.setdefault("pipeline_status", "partial")
            chain_status.setdefault("fallback_reason", str(exc))
            append_operation_log(
                logs,
                stage=(
                    "Brute Force failed"
                    if english_output
                    else "暴力模式失敗"
                ),
                api_status="ERROR",
                duration_ms=0,
                level="error",
                message=(
                    "Translation chain failed; returning the fast-reproduce draft instead."
                    if english_output
                    else "翻譯鏈失敗；退回快速復現初稿。"
                ),
            )

        chain_completed = chain_status.get("pipeline_status") == "completed"

        # Warn the user when the chain didn't fully complete.
        if not chain_completed:
            fallback_note = chain_status.get("fallback_reason") or ""
            warnings.append(
                f"Brute Force translation chain incomplete ({chain_status.get('completed_hops', 0)}/3 hops). "
                f"Showing the fast-reproduce draft — please review carefully. "
                f"Reason: {fallback_note}"
                if english_output
                else f"暴力模式翻譯鏈未完整完成（{chain_status.get('completed_hops', 0)}/3 跳）。"
                f"以下為快速復現初稿，請務必人工檢查。原因：{fallback_note}"
            )

        # Skip all post-processing — jump straight to the final return.
        eval_notes = (
            [
                (
                    "Brute Force mode: experimental multi-language back-translation. "
                    "May cause semantic drift; human review is required."
                    if english_output
                    else "暴力模式：實驗性多語言回譯，可能造成語意漂移，必須人工核對。"
                )
            ]
            if chain_completed
            else [
                (
                    "Brute Force mode: translation chain partially failed. "
                    "Returning fast-reproduce draft without cross-model disruption."
                    if english_output
                    else "暴力模式：翻譯鏈部分失敗，退回快速復現初稿，未完成跨模型破壞。"
                )
            ]
        )
        quality_metrics: dict[str, Any] = {
            "fact_preservation_rate": None,
            "style_similarity": None,
            "genre_consistency": None,
            "source_genre": None,
            "rewritten_genre": None,
            "length_retention_rate": None,
            "information_completeness": None,
            "summary_compression_warning": False,
            "sentence_paragraph_distribution_difference": 0,
            "repeated_sentence_pattern_warnings": [],
            "ai_pattern_warnings": [],
            "vague_assertion_template_sentence_count": 0,
            "human_edit_ratio": 0.0,
            "burstiness_score": 0.0,
            "detection_evasion_applied": chain_completed,
            "detection_evasion_changes": [
                chain_desc_en if english_output else chain_desc_zh
            ],
            "cross_model_humanized": chain_completed,
            "evaluation_method": "skipped",
            "evaluation_notes": eval_notes,
            "audit_findings": [],
            "pipeline_status": chain_status.get("pipeline_status"),
            "fallback_reason": chain_status.get("fallback_reason"),
            "completed_hops": chain_status.get("completed_hops", 0),
            "required_providers": chain_status.get("required_providers", []),
        }
        append_operation_log(
            logs,
            stage="Brute Force complete" if english_output else "暴力模式完成",
            api_status=(
                "HTTP 200"
                if chain_completed
                else "PARTIAL"
            ),
            duration_ms=0,
            level="info" if chain_completed else "warning",
            message=(
                "3-hop multi-language translation chain applied. "
                "Standard post-processing skipped."
                if english_output and chain_completed
                else (
                    "3-hop translation chain did not fully complete; "
                    "returning fast-reproduce draft."
                    if english_output
                    else (
                        "已套用 3 跳多語言翻譯鏈，略過標準後處理。"
                        if chain_completed
                        else "3 跳翻譯鏈未完整完成，退回快速復現初稿。"
                    )
                )
            ),
        )
        return style_profile, article.strip(), report, warnings, logs, quality_metrics

    # ── Content dedup check ──────────────────────────────────────────
    # AI-generated drafts sometimes repeat the same golden sentence,
    # case example, or key quotation verbatim — a human author never
    # writes the same thing twice in one article.  Detect and remove
    # near-duplicate sentences before the hard-rule gate.
    duplicates = _detect_repeated_content(article, english=english_output)
    if duplicates:
        dedup_count = len(duplicates)
        article = _deduplicate_article(article, duplicates)
        dup_preview = "、".join(
            [f"「{d['second'][2][:30]}…」" for d in duplicates[:3]]
        )
        append_operation_log(
            logs,
            stage="Dedup check" if english_output else "內容去重",
            api_status="LOCAL",
            duration_ms=0,
            level="warning" if dedup_count > 2 else "info",
            message=(
                f"Removed {dedup_count} near-duplicate sentence(s): {dup_preview}"
                if english_output
                else f"移除 {dedup_count} 組近重複句子：{dup_preview}"
            ),
        )

    initial_accepted, initial_pass_rate, initial_issues = hard_rule_acceptance(
        request.article_to_rewrite,
        request.author_context,
        article,
        request.output_language,
        request.processing_mode,
    )
    initial_retention = length_retention_rate(
        request.article_to_rewrite,
        article,
        request.output_language,
    )
    requires_structural_repair = (
        initial_retention is not None
        and not 85 <= initial_retention <= 115
    ) or bool(overlong_chinese_sentence_lengths(article))
    if initial_issues and mode_policy.repair == "never":
        warnings.append(
            (
                f"Turbo mode returned the draft with {len(initial_issues)} local warning(s); "
                "use Fast or Standard Reproduce for automatic repair."
                if english_output
                else f"極速模式保留初稿，偵測到 {len(initial_issues)} 項本機警告；"
                "如需自動修復，請改用快速或標準復現。"
            )
        )
        append_operation_log(
            logs,
            stage="Turbo validation" if english_output else "極速驗收",
            api_status="LOCAL WARNING",
            duration_ms=0,
            level="warning",
            message=warnings[-1],
        )
    elif (
        initial_issues
        and initial_accepted
        and request.processing_mode == "fast_reproduce"
    ):
        warnings.append(
            (
                f"Fast mode accepted the draft at a {initial_pass_rate}% hard-rule pass rate; "
                f"{len(initial_issues)} non-mandatory issue(s) remain."
                if english_output
                else f"快速模式以 {initial_pass_rate}% 硬規則通過率接受初稿；仍有 {len(initial_issues)} 項非強制問題。"
            )
        )
        append_operation_log(
            logs,
            stage="Fast validation" if english_output else "快速驗收",
            api_status="LOCAL PASS",
            duration_ms=0,
            level="warning",
            message=warnings[-1],
        )
    elif initial_issues and (
        not initial_accepted
        or requires_structural_repair
    ):
        initial_issue_detail = "；".join(initial_issues) if initial_issues else "（無具體項目）"
        append_operation_log(
            logs,
            stage="Initial validation" if english_output else "初稿驗收",
            api_status="LOCAL FAIL",
            duration_ms=0,
            level="warning",
            message=(
                f"Draft failed {len(initial_issues)} rule(s) at {initial_pass_rate}% pass rate: {initial_issue_detail}"
                if english_output
                else f"初稿未通過 {len(initial_issues)} 項規則（通過率 {initial_pass_rate}%）：{initial_issue_detail}"
            ),
        )

        original_candidate = (article, report, formatting_cleaned, list_format_issue)
        best_rank = _rule_candidate_rank(
            request.article_to_rewrite,
            request.author_context,
            original_candidate[0],
            request.output_language,
        )

        # ── Multi-pass repair loop ──────────────────────────────────
        _max_passes = 2 if mode_policy.repair == "critical" else 3
        _stalemate_limit = 2  # consecutive non-improving passes → stop
        _stalemate_count = 0
        current_issues = list(initial_issues)
        final_accepted = initial_accepted
        final_pass_rate = initial_pass_rate
        final_issues = list(initial_issues)
        _last_pass = 0

        for _pass in range(1, _max_passes + 1):
            _last_pass = _pass
            repair_targets = paragraph_repair_targets(
                request.article_to_rewrite,
                request.author_context,
                article,
                request.output_language,
            )
            if not repair_targets:
                append_operation_log(
                    logs,
                    stage="Repair pass" if english_output else "修復輪次",
                    api_status="SKIPPED",
                    duration_ms=0,
                    level="warning",
                    message=(
                        f"Pass {_pass}: no repair targets located; stopping repair loop."
                        if english_output
                        else f"第 {_pass} 輪：無法定位修復目標，停止修復迴圈。"
                    ),
                )
                break

            target_indexes = {
                int(target["paragraph_index"]) for target in repair_targets
            }
            pass_label = (
                f"Repair pass {_pass}/{_max_passes}"
                if english_output
                else f"段落修復 第 {_pass}/{_max_passes} 輪"
            )

            try:
                repair_client = _select_client(
                    mode_policy.evaluation_provider,
                    client,
                    zhipu_client,
                    siliconflow_client,
                    volcengine_client,
                )
                repair_result = await repair_client.complete_json(
                    build_rule_repair_messages(
                        request.article_to_rewrite,
                        repair_targets,
                        style_profile,
                        current_issues,
                        author_context=request.author_context,
                        output_language=request.output_language,
                        error_injection=effective_error_injection,
                        grammar_swapping=effective_grammar_swapping,
                        logic_humanization=request.logic_humanization,
                        noun_humanization=request.noun_humanization,
                    ),
                    temperature=map_temperature(request.temperature),
                    model=_model_for(
                        repair_client,
                        _rewrite_model,
                        zhipu_client,
                        siliconflow_client,
                        volcengine_client,
                    ),
                    stage=pass_label,
                    operation_logs=logs,
                    workspace_mode=request.workspace_mode,
                    **reproduction_call_options(_rewrite_token_budget),
                )
                repair_candidate = _prepare_paragraph_repair_result(
                    request.article_to_rewrite,
                    article,
                    repair_result,
                    target_indexes,
                    english_output,
                )
                repair_rank = _rule_candidate_rank(
                    request.article_to_rewrite,
                    request.author_context,
                    repair_candidate[0],
                    request.output_language,
                )

                if repair_rank > best_rank:
                    old_best = best_rank
                    article, report, formatting_cleaned, list_format_issue = repair_candidate
                    best_rank = repair_rank
                    _stalemate_count = 0
                    append_operation_log(
                        logs,
                        stage=pass_label,
                        api_status="LOCAL PASS",
                        duration_ms=0,
                        level="info",
                        message=(
                            f"Pass {_pass}: repair rank {repair_rank} > {old_best}; adopted."
                            if english_output
                            else f"第 {_pass} 輪：修復稿排名 {repair_rank} > {old_best}，已採用。"
                        ),
                    )
                else:
                    _stalemate_count += 1
                    append_operation_log(
                        logs,
                        stage=pass_label,
                        api_status="LOCAL WARNING",
                        duration_ms=0,
                        level="warning",
                        message=(
                            f"Pass {_pass}: repair rank {repair_rank} ≤ best; not adopted."
                            if english_output
                            else f"第 {_pass} 輪：修復稿排名 {repair_rank} ≤ 最佳，未採用。"
                        ),
                    )
            except DeepSeekError as exc:
                _stalemate_count += 1
                append_operation_log(
                    logs,
                    stage=pass_label,
                    api_status="API ERROR",
                    duration_ms=0,
                    level="error",
                    message=(
                        f"Pass {_pass}: repair API call failed ({exc})."
                        if english_output
                        else f"第 {_pass} 輪：修復 API 呼叫失敗（{exc}）。"
                    ),
                )

            # Re-evaluate after this pass
            final_accepted, final_pass_rate, final_issues = hard_rule_acceptance(
                request.article_to_rewrite,
                request.author_context,
                article,
                request.output_language,
                request.processing_mode,
            )

            if final_accepted and not final_issues:
                append_operation_log(
                    logs,
                    stage="Repair done" if english_output else "修復完成",
                    api_status="LOCAL PASS",
                    duration_ms=0,
                    level="info",
                    message=(
                        f"All {len(initial_issues)} initial issue(s) resolved after {_pass} repair pass(es)."
                        if english_output
                        else f"全部 {len(initial_issues)} 項初稿問題已在 {_pass} 輪修復後解決。"
                    ),
                )
                break

            if _stalemate_count >= _stalemate_limit:
                append_operation_log(
                    logs,
                    stage="Repair stalled" if english_output else "修復停滯",
                    api_status="LOCAL WARNING",
                    duration_ms=0,
                    level="warning",
                    message=(
                        f"No improvement for {_stalemate_count} consecutive passes;"
                        f" stopping repair loop."
                        if english_output
                        else f"連續 {_stalemate_count} 輪未見改善，停止修復迴圈。"
                    ),
                )
                break

            current_issues = final_issues

        # ── Deterministic sentence-length safety net ─────────────────
        # LLMs cannot count characters reliably; this guarantees every
        # Chinese sentence stays within the hard cap regardless of what
        # the model returned.
        if request.output_language.startswith("zh-"):
            article = split_overlong_sentences(article, max_chars=36)
            # Re-evaluate after deterministic split
            final_accepted, final_pass_rate, final_issues = hard_rule_acceptance(
                request.article_to_rewrite,
                request.author_context,
                article,
                request.output_language,
                request.processing_mode,
            )

        # ── Final acceptance gate ────────────────────────────────────
        if not final_accepted:
            issue_detail = "；".join(final_issues) if final_issues else "（無具體項目）"
            append_operation_log(
                logs,
                stage="Rule validation" if english_output else "規則驗收",
                api_status="LOCAL FAIL",
                duration_ms=0,
                level="error",
                message=(
                    f"The repaired draft still violates {len(final_issues)} hard rule(s)"
                    f" after {_last_pass} pass(es): {issue_detail}"
                    if english_output
                    else f"修復稿經 {_last_pass} 輪修復後仍違反 {len(final_issues)} 項硬規則：{issue_detail}"
                ),
            )
            raise DeepSeekError(
                "The repaired draft still failed hard-rule validation after multiple"
                " repair passes; no record was saved."
                if english_output
                else "修復稿經多輪修復後仍未通過硬規則驗收，結果未儲存。"
            )
        if final_issues:
            fast_mode = request.processing_mode == "fast_reproduce"
            warnings.append(
                (
                    f"{'Fast' if fast_mode else 'Standard'} mode accepted the paragraph"
                    f" repair after {_last_pass} pass(es) at a {final_pass_rate}%"
                    f" hard-rule pass rate; {len(final_issues)} non-mandatory issue(s)"
                    f" remain."
                    if english_output
                    else (
                        f"{'快速' if fast_mode else '標準'}模式經 {_last_pass} 輪修復後以"
                        f" {final_pass_rate}% 硬規則通過率接受段落修復稿；"
                        f"仍有 {len(final_issues)} 項非強制問題。"
                    )
                )
            )
            append_operation_log(
                logs,
                stage=(
                    ("Fast validation" if fast_mode else "Standard validation")
                    if english_output
                    else ("快速驗收" if fast_mode else "標準驗收")
                ),
                api_status="LOCAL PASS",
                duration_ms=0,
                level="warning",
                message=warnings[-1],
            )

    retention_rate = length_retention_rate(
        request.article_to_rewrite, article, request.output_language
    )

    if retention_rate is not None and retention_rate < 80:
        warnings.append(
            f"The rewrite retains only {retention_rate}% of the source length and may still be over-compressed."
            if english_output
            else f"重寫結果僅保留原文 {retention_rate}% 的篇幅，可能仍有過度濃縮。"
        )
    elif retention_rate is not None and retention_rate > 130:
        warnings.append(
            f"The rewrite is {retention_rate}% of the source length and may contain unnecessary expansion."
            if english_output
            else f"重寫結果為原文篇幅的 {retention_rate}%，可能有不必要的擴寫。"
        )

    if list_format_issue:
        warnings.append(
            "The rewritten article may not preserve the source list structure."
            if request.workspace_mode == "en"
            else "重寫結果可能未完整保留原文列表結構。"
        )
    missing_numbers = find_missing_numbers(request.article_to_rewrite, article)
    if missing_numbers:
        warnings.append(
            "The rewritten article may omit these numbers: " + ", ".join(missing_numbers)
            if request.workspace_mode == "en"
            else "重寫結果可能遺漏數字：" + "、".join(missing_numbers)
        )
    repeated_warnings = repeated_pattern_warnings(
        article, english=request.workspace_mode == "en"
    )
    pattern_warnings = ai_pattern_warnings(article, english=english_output)
    allowed_fact_text = request.article_to_rewrite + "\n" + request.author_context
    added_numbers = find_added_numbers(allowed_fact_text, article)
    if added_numbers:
        pattern_warnings.append(
            "The rewrite introduced number(s) not supplied by the source or author context: "
            + ", ".join(added_numbers[:8])
            if english_output
            else "重寫結果新增了原文與作者背景未提供的數字："
            + "、".join(added_numbers[:8])
        )
    added_identifiers = find_added_identifiers(allowed_fact_text, article)
    if added_identifiers:
        pattern_warnings.append(
            "The rewrite introduced URL/DOI/ISBN identifier(s) not supplied by the source or author context: "
            + ", ".join(added_identifiers[:5])
            if english_output
            else "重寫結果新增了原文與作者背景未提供的網址／DOI／ISBN："
            + "、".join(added_identifiers[:5])
        )
    if pattern_warnings:
        warnings.append(
            f"The anti-template check found {len(pattern_warnings)} issue(s); review the quality card."
            if english_output
            else f"反模板檢查發現 {len(pattern_warnings)} 項問題，請查看品質卡片。"
        )
    overlong_sentence_lengths = (
        overlong_chinese_sentence_lengths(article)
        if request.workspace_mode == "zh"
        else []
    )
    overlong_sentence_note = None
    if overlong_sentence_lengths:
        overlong_sentence_note = (
            f"有 {len(overlong_sentence_lengths)} 個句子超過 36 字，"
            f"最長 {max(overlong_sentence_lengths)} 字，需要重寫。"
        )
        warnings.append(
            f"品質評估發現 {len(overlong_sentence_lengths)} 個句子超過 36 字，"
            f"最長 {max(overlong_sentence_lengths)} 字；相關句子需要重寫，程式未自動截斷。"
        )
    compression_note = None
    if retention_rate is not None and retention_rate < 80:
        compression_note = (
            f"The length-retention rate is only {retention_rate}%; the result may be summarised or over-compressed."
            if english_output
            else f"篇幅保留率只有 {retention_rate}%，結果可能被摘要化或過度濃縮。"
        )
    local_evaluation_notes = [
        note for note in (overlong_sentence_note, compression_note) if note
    ]

    # ── Grammar swapping verification (Rule #7) ────────────────────────
    if effective_grammar_swapping > 0:
        has_swap, swap_count = grammar_swapping_evidence(
            article, request.output_language
        )
        if not has_swap:
            swap_note = (
                f"語法調換設為 {effective_grammar_swapping}%，但未在輸出中偵測到非母語語序特徵。"
                f"模型可能未遵從此參數。"
                if not english_output
                else f"Grammar swapping is set to {effective_grammar_swapping}%, "
                f"but no non-native syntax was detected in the output. "
                f"The model may not have followed this parameter."
            )
            warnings.append(swap_note)
            local_evaluation_notes.append(swap_note)

    # ── Logic humanisation verification (Rule #11) ─────────────────────
    if request.logic_humanization > 0:
        lh_reduced, lh_src_density, lh_rw_density = logic_humanization_effect(
            request.article_to_rewrite,
            article,
            request.output_language,
            request.logic_humanization,
        )
        if not lh_reduced:
            lh_note = (
                f"邏輯擬人設為 {request.logic_humanization}%，但重寫文連接詞密度 "
                f"（{lh_rw_density}/段）未低於原文（{lh_src_density}/段）。"
                f"模型可能未遵從此參數。"
                if not english_output
                else f"Logic humanisation is set to {request.logic_humanization}%, "
                f"but connector density ({lh_rw_density}/para) is not lower than "
                f"the source ({lh_src_density}/para). "
                f"The model may not have followed this parameter."
            )
            warnings.append(lh_note)
            local_evaluation_notes.append(lh_note)

    initial_burstiness = burstiness_score(article)
    _final_accepted, final_pass_rate, _final_issues = hard_rule_acceptance(
        request.article_to_rewrite,
        request.author_context,
        article,
        request.output_language,
        request.processing_mode,
    )
    local_scores = local_quality_estimates(
        request.article_to_rewrite,
        request.author_context,
        request.style_reference_text,
        article,
        request.output_language,
        final_pass_rate,
    )
    if mode_policy.reproduction:
        local_evaluation_notes.insert(
            0,
            (
                "Quality percentages are deterministic local estimates; no extra model call was required."
                if english_output
                else "品質百分比為確定性本機估算，未因此增加模型呼叫。"
            ),
        )
    quality_metrics: dict[str, Any] = {
        "fact_preservation_rate": (
            local_scores["fact_preservation_rate"]
            if mode_policy.reproduction
            else None
        ),
        "style_similarity": (
            local_scores["style_similarity"]
            if mode_policy.reproduction
            else None
        ),
        "genre_consistency": None,
        "information_completeness": (
            local_scores["information_completeness"]
            if mode_policy.reproduction
            else None
        ),
        "source_genre": None,
        "rewritten_genre": None,
        "length_retention_rate": retention_rate,
        "summary_compression_warning": compression_note is not None,
        "sentence_paragraph_distribution_difference": distribution_difference(
            request.style_reference_text, article
        ),
        "repeated_sentence_pattern_warnings": repeated_warnings,
        "ai_pattern_warnings": pattern_warnings,
        "vague_assertion_template_sentence_count": template_sentence_count(article),
        "human_edit_ratio": 0.0,
        "burstiness_score": round(initial_burstiness, 2),
        "detection_evasion_applied": False,
        "detection_evasion_changes": [],
        "cross_model_humanized": False,
        "evaluation_method": (
            "local" if mode_policy.reproduction else "skipped"
        ),
        "evaluation_notes": local_evaluation_notes,
        "audit_findings": [],
    }

    if turbo:
        # ── Turbo mode: 2 API calls total (style + rewrite), skip evaluation & evasion ──
        append_operation_log(
            logs,
            stage="Turbo complete" if english_output else "極速完成",
            api_status="LOCAL",
            duration_ms=0,
            level="info",
            message=(
                "Turbo mode: evaluation and detection evasion skipped to minimise latency."
                if english_output
                else "極速模式：已跳過品質評估與偵測規避以最小化延遲。"
            ),
        )

    else:
        # ── Quality Evaluation (reproduce + stealth modes) ──────────────────
        # Stealth modes: detection evasion based on quality signals.
        # Reproduce modes (fast_reproduce, standard_reproduce): no evasion.
        _should_evade = is_stealth and (
            initial_burstiness < 0.25
            or template_sentence_count(article) > 0
            or bool(ai_pattern_warnings(article, english=english_output))
        )
        _should_evaluate = (
            mode_policy.evaluation == "always"
            or (
                mode_policy.evaluation == "uncertain"
                and standard_evaluation_is_uncertain(
                    local_scores,
                    retention_rate,
                    request.output_language,
                    request.article_to_rewrite,
                )
            )
        )

        async def _call_evaluation() -> dict[str, Any] | None:
            try:
                eval_client = _select_client(
                    mode_policy.evaluation_provider, client, zhipu_client, siliconflow_client, volcengine_client
                )
                return await eval_client.complete_json(
                    build_evaluation_messages(
                        request.article_to_rewrite,
                        article,
                        style_profile,
                        request.output_language,
                        request.author_context,
                    ),
                    temperature=0.1,
                    model=_model_for(eval_client, _light_model, zhipu_client, siliconflow_client, volcengine_client),
                    stage=(
                        "Quality evaluation"
                        if english_output
                        else "品質評估"
                    ),
                    operation_logs=logs,
                    workspace_mode=request.workspace_mode,
                    **reproduction_call_options(4_096),
                )
            except DeepSeekError:
                return None

        async def _call_evasion() -> dict[str, Any] | None:
            try:
                hum_client = _select_client(
                    mode_policy.evasion_provider, client, zhipu_client, siliconflow_client, volcengine_client
                )
                return await hum_client.complete_json(
                    build_detection_evasion_messages(
                        rewritten_article=article,
                        original_article=request.article_to_rewrite,
                        style_profile=style_profile,
                        output_language=request.output_language,
                        author_context=request.author_context,
                    ),
                    temperature=map_temperature(request.temperature),
                    model=_model_for(hum_client, _light_model, zhipu_client, siliconflow_client, volcengine_client),
                    frequency_penalty=round(0.30 * lh_f_mult, 2),
                    presence_penalty=round(0.20 * lh_p_mult, 2),
                    top_p=round(0.85 - lh_tp_cut, 2),
                    stage=(
                        "Detection evasion"
                        if english_output
                        else "偵測規避"
                    ),
                    operation_logs=logs,
                    workspace_mode=request.workspace_mode,
                )
            except DeepSeekError:
                return None

        if _should_evade:
            # Standard mode: run evaluation and evasion in parallel
            evaluation, evasion_result = await asyncio.gather(
                _call_evaluation(), _call_evasion()
            )
        elif _should_evaluate:
            evaluation = await _call_evaluation()
            evasion_result = None
        else:
            evaluation = None
            evasion_result = None
            append_operation_log(
                logs,
                stage=(
                    "Local quality evaluation"
                    if english_output
                    else "本機品質評估"
                ),
                api_status="LOCAL PASS",
                duration_ms=0,
                message=(
                    "Local checks were conclusive, so no additional evaluation model call was made."
                    if english_output
                    else "本機檢查結果明確，已跳過額外的品質評估模型呼叫。"
                ),
            )

        # ── Process evaluation result ───────────────────────────────────
        if evaluation is not None:
            quality_metrics["evaluation_method"] = (
                "mixed" if mode_policy.reproduction else "model"
            )
            for metric_key in (
                "fact_preservation_rate",
                "style_similarity",
                "genre_consistency",
                "information_completeness",
            ):
                score = _evaluation_score(evaluation.get(metric_key))
                if score is not None:
                    quality_metrics[metric_key] = score
            for genre_key in ("source_genre", "rewritten_genre"):
                genre_value = evaluation.get(genre_key)
                if isinstance(genre_value, str) and genre_value.strip():
                    quality_metrics[genre_key] = genre_value.strip()
            rewritten_genre = quality_metrics["rewritten_genre"] or ""
            if re.search(
                r"摘要|概要|簡介|summary|abstract|synopsis|condensed",
                rewritten_genre,
                re.IGNORECASE,
            ):
                quality_metrics["summary_compression_warning"] = True
                if not compression_note:
                    compression_note = (
                        "The quality evaluation identified the rewrite as a summary or condensed form."
                        if english_output
                        else "品質評估將重寫結果辨識為摘要或濃縮形式。"
                    )
                    local_evaluation_notes.append(compression_note)
                    warnings.append(compression_note)
            notes = evaluation.get("evaluation_notes")
            if isinstance(notes, list):
                quality_metrics["evaluation_notes"] = [
                    *local_evaluation_notes,
                    *(item for item in notes if isinstance(item, str)),
                ][:8]
            if any(
                quality_metrics[key] is None
                for key in (
                    "fact_preservation_rate",
                    "style_similarity",
                    "genre_consistency",
                    "information_completeness",
                )
            ):
                warnings.append(
                    "The quality evaluation did not return valid percentage scores."
                    if request.workspace_mode == "en"
                    else "品質評估未傳回有效百分比分數。"
                )
            else:
                if quality_metrics["information_completeness"] < 80:
                    warnings.append(
                        "The rewritten article may omit source information, examples or reasoning."
                        if english_output
                        else "重寫結果可能遺漏原文資訊、例子或論證過程。"
                    )
                if quality_metrics["genre_consistency"] < 80:
                    warnings.append(
                        "The rewritten article may not preserve the source genre."
                        if english_output
                        else "重寫結果可能未完整保留原文體裁。"
                    )
        elif _should_evaluate:
            warnings.append(
                "The quality evaluation failed; the rewritten article was retained."
                if request.workspace_mode == "en"
                else "品質評估呼叫失敗；重寫文章仍已保留。"
            )

        # ── Process evasion result (standard mode only) ──────────────────
        if evasion_result is not None:
            evasion_article = evasion_result.get("evaded_article")
            if isinstance(evasion_article, str) and evasion_article.strip():
                evasion_article, evasion_cleaned = sanitize_plain_text(
                    evasion_article
                )
                evasion_accepted, evasion_pass_rate, evasion_issues = (
                    hard_rule_acceptance(
                        request.article_to_rewrite,
                        request.author_context,
                        evasion_article,
                        request.output_language,
                        request.processing_mode,
                    )
                )
                evasion_burstiness = burstiness_score(evasion_article)
                # Accept evasion if burstiness stays in human range (≥20%)
                # and hasn't degraded by more than 40% from the original.
                # A strict "≥ original" gate was rejecting valid evasions
                # when the original was already very bursty (e.g. 51%).
                burstiness_degraded = (
                    evasion_burstiness < 0.20
                    or evasion_burstiness < initial_burstiness * 0.60
                )
                if evasion_accepted and not burstiness_degraded:
                    article = evasion_article
                    quality_metrics["burstiness_score"] = round(evasion_burstiness, 2)
                    quality_metrics["detection_evasion_applied"] = True
                    if isinstance(evasion_result.get("changes_summary"), list):
                        quality_metrics["detection_evasion_changes"] = [
                            str(item)
                            for item in evasion_result["changes_summary"]
                            if isinstance(item, str)
                        ][:12]
                    if isinstance(evasion_result.get("style_consistency_report"), list):
                        quality_metrics["evaluation_notes"] = (
                            quality_metrics.get("evaluation_notes", []) or []
                        ) + [
                            "🛡 " + str(item)
                            for item in evasion_result["style_consistency_report"]
                            if isinstance(item, str)
                        ][:6]
                    if formatting_cleaned or evasion_cleaned:
                        formatting_cleaned = True
                else:
                    append_operation_log(
                        logs,
                        stage=(
                            "Detection evasion rejected"
                            if english_output
                            else "偵測規避被拒"
                        ),
                        api_status="LOCAL FAIL",
                        duration_ms=0,
                        level="warning",
                        message=(
                            f"Evasion draft burstiness {evasion_burstiness:.0%} vs original {initial_burstiness:.0%}, "
                            f"pass rate {evasion_pass_rate}%"
                            if english_output
                            else f"規避稿爆發度 {evasion_burstiness:.0%} vs 原始 {initial_burstiness:.0%}，"
                            f"通過率 {evasion_pass_rate}%"
                        ),
                    )
            else:
                append_operation_log(
                    logs,
                    stage=(
                        "Detection evasion skipped"
                        if english_output
                        else "偵測規避跳過"
                    ),
                    api_status="LOCAL",
                    duration_ms=0,
                    level="info",
                    message=(
                        "The model did not return a valid evaded article."
                        if english_output
                        else "模型未傳回有效的規避文章。"
                    ),
                )

    # ── Cross-Model Humanization (pass 1) ──────────────────────────────
    # Stealth modes route this through GLM (Zhipu) to overwrite v4-pro's
    # token-distribution fingerprint.  fast_reproduce runs it only when
    # AI markers remain.  standard_reproduce skips it.
    # (No longer the final pass — GLM paragraph injection + perplexity
    # disruption run after both humanization passes for stealth modes.)
    if mode_policy.allow_cross_model_humanization:
        _needs_humanization = is_stealth or (
            request.processing_mode == "fast_reproduce"
            and (
                burstiness_score(article) < 0.25
                or template_sentence_count(article) > 0
                or bool(ai_pattern_warnings(article, english=english_output))
            )
        )
        if _needs_humanization:
            try:
                hum_client = _select_client(
                    mode_policy.humanization_provider, client, zhipu_client, siliconflow_client, volcengine_client
                )
                humanization_result = await hum_client.complete_json(
                    build_humanization_messages(
                        article=article,
                        original_article=request.article_to_rewrite,
                        output_language=request.output_language,
                        author_context=request.author_context,
                    ),
                    temperature=0.75,
                    model=_model_for(hum_client, _light_model, zhipu_client, siliconflow_client, volcengine_client),
                    frequency_penalty=round(0.35 * lh_f_mult, 2),
                    presence_penalty=round(0.25 * lh_p_mult, 2),
                    top_p=round(0.90 - lh_tp_cut, 2),
                    stage=(
                        "Cross-model humanization"
                        if english_output
                        else "跨模型人味編輯"
                    ),
                    operation_logs=logs,
                    workspace_mode=request.workspace_mode,
                )
                polished = humanization_result.get("polished_article")
                if isinstance(polished, str) and polished.strip():
                    polished_clean, _ = sanitize_plain_text(polished)
                    # Safety net: strip any AI chat responses the light model
                    # may have generated inside the polished article (e.g.
                    # "Ah, my apologies…", "You are correct that…").
                    polished_clean, stripped_chat = strip_ai_meta_responses(
                        polished_clean, request.workspace_mode
                    )
                    if stripped_chat:
                        append_operation_log(
                            logs,
                            stage=(
                                "Humanization chat stripped"
                                if english_output
                                else "人味編輯聊天殘留移除"
                            ),
                            api_status="LOCAL",
                            duration_ms=0,
                            level="warning",
                            message=(
                                f"Stripped {len(stripped_chat)} AI chat snippet(s) "
                                f"from the humanization output."
                                if english_output
                                else f"已從人味編輯輸出中移除 {len(stripped_chat)} 處 AI 聊天殘留。"
                            ),
                        )
                    if _quick_fact_check(
                        request.article_to_rewrite,
                        request.author_context,
                        polished_clean,
                        request.output_language,
                        processing_mode=request.processing_mode,
                    ):
                        article = polished_clean
                        quality_metrics["cross_model_humanized"] = True
                        if logs:
                            logs[-1]["intermediate_article"] = article
                            logs[-1]["intermediate_article_preview"] = article[:120]
                        if isinstance(humanization_result.get("changes_summary"), list):
                            quality_metrics["evaluation_notes"] = (
                                quality_metrics.get("evaluation_notes", []) or []
                            ) + [
                                "✏️ " + str(item)
                                for item in humanization_result["changes_summary"]
                                if isinstance(item, str)
                            ][:6]
                    else:
                        # Degraded merge: keep paragraphs that pass the light
                        # hallucination gate; revert the rest to the original.
                        degraded, kept_count = _degraded_humanization_merge(
                            article, polished_clean,
                            request.article_to_rewrite, request.author_context,
                        )
                        total = max(len([p for p in article.split("\n") if p.strip()]), 1)
                        if kept_count > 0:
                            article = degraded
                            quality_metrics["cross_model_humanized"] = True
                            append_operation_log(
                                logs,
                                stage=(
                                    "Humanization partial"
                                    if english_output
                                    else "人味編輯部分套用"
                                ),
                                api_status="LOCAL",
                                duration_ms=0,
                                level="warning",
                                message=(
                                    f"Fact-check failed overall but {kept_count}/{total} "
                                    f"paragraphs passed the per-paragraph gate and were kept."
                                    if english_output
                                    else f"全文事實檢查未過，但 {kept_count}/{total} "
                                    f"段通過逐段檢查並保留。"
                                ),
                            )
                        else:
                            append_operation_log(
                                logs,
                                stage=(
                                    "Humanization rejected"
                                    if english_output
                                    else "人味編輯被拒"
                                ),
                                api_status="LOCAL FAIL",
                                duration_ms=0,
                                level="warning",
                                message=(
                                    "The humanized draft failed the fact-check gate "
                                    "and 0 paragraphs passed the per-paragraph gate; "
                                    "the previous article was retained."
                                    if english_output
                                    else "人味編輯稿未通過全文及逐段事實檢查；保留前一步文章。"
                                ),
                            )
                else:
                    append_operation_log(
                        logs,
                        stage=(
                            "Humanization skipped"
                            if english_output
                            else "人味編輯跳過"
                        ),
                        api_status="LOCAL",
                        duration_ms=0,
                        level="info",
                        message=(
                            "The model did not return a valid polished article."
                            if english_output
                            else "模型未傳回有效的順稿文章。"
                        ),
                    )
            except DeepSeekError:
                append_operation_log(
                    logs,
                    stage=(
                        "Humanization failed"
                        if english_output
                        else "人味編輯失敗"
                    ),
                    api_status="ERROR",
                    duration_ms=0,
                    level="warning",
                    message=(
                        "Cross-model humanization call failed; article retained as-is."
                        if english_output
                        else "跨模型人味編輯呼叫失敗；文章保持原樣。"
                    ),
                )

    # ── Post-Humanization Detection Evasion Sweep ─────────────────────
    # Humanization smooths the text, which can re-introduce AI template
    # phrases ("值得注意的是", "此外", "總體而言") and monotonous
    # subject-initial sentence starts.  A quick low-temperature GLM sweep
    # catches these before the final perturbation stages.
    # Only stealth modes with GLM run this.
    if is_stealth and zhipu_client is not None:
        try:
            sweep_result = await zhipu_client.complete_json(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a text post-processor. Perform a LIGHTWEIGHT surface edit "
                            "targeting only TWO issues: "
                            "1) Replace or delete AI template filler phrases "
                            "(\"notably\", \"furthermore\", \"in conclusion\", \"overall\", "
                            "\"it is worth noting\", \"moreover\") — use natural alternatives "
                            "or remove them entirely if they add no meaning. "
                            "2) Vary sentence starts so at least 30% of sentences do NOT "
                            "begin with the subject. "
                            "Preserve ALL facts, names, numbers, paragraph breaks, and "
                            "overall style. Keep sentence count the same. "
                            "Output ONLY valid JSON: {\"swept_article\": \"<full edited text>\"}"
                            if english_output else
                            "你是文本後處理器。只針對兩個問題進行輕量表面編輯："
                            "1) 替換或刪除 AI 模板填充句"
                            "（「值得注意的是」「此外」「總體而言」「綜上所述」「與此同時」）——"
                            "改用自然轉折或直接刪除（若無實質意義）。"
                            "2) 變化句首，確保至少 30% 句子不以主語開頭。"
                            "保留所有事實、名稱、數字、段落結構和整體風格。句子總數不變。"
                            "只輸出有效 JSON：{\"swept_article\": \"<完整編輯後文本>\"}"
                        ),
                    },
                    {"role": "user", "content": article},
                ],
                temperature=0.30,
                stage=(
                    "Post-humanization sweep"
                    if english_output
                    else "人味編輯後規避掃描"
                ),
                operation_logs=logs,
                workspace_mode=request.workspace_mode,
            )
            swept = sweep_result.get("swept_article")
            if isinstance(swept, str) and swept.strip():
                length_ratio = len(swept) / max(len(article), 1) * 100
                if 85 <= length_ratio <= 115:
                    article = swept.strip()
                    quality_metrics["post_humanization_sweep"] = True
                else:
                    append_operation_log(
                        logs,
                        stage=(
                            "Post-humanization sweep rejected"
                            if english_output
                            else "人味後規避掃描被拒"
                        ),
                        api_status="LOCAL FAIL",
                        duration_ms=0,
                        level="warning",
                        message=(
                            f"Swept article length deviates too much "
                            f"({len(swept)} vs {len(article)} chars, "
                            f"{length_ratio:.0f}%)."
                            if english_output
                            else f"掃描後文章長度偏差過大"
                            f"（{len(swept)} vs {len(article)} 字，"
                            f"{length_ratio:.0f}%）。"
                        ),
                    )
        except DeepSeekError:
            append_operation_log(
                logs,
                stage=(
                    "Post-humanization sweep failed"
                    if english_output
                    else "人味後規避掃描失敗"
                ),
                api_status="ERROR",
                duration_ms=0,
                level="warning",
                message=(
                    "Post-humanization sweep call failed; article retained as-is."
                    if english_output
                    else "人味後規避掃描呼叫失敗；文章保持原樣。"
                ),
            )

    # ── GLM Paragraph Injection (跨 Provider 內容級指紋混合) ────────────
    # Randomly pick 1-2 paragraphs (~15-20% of content) and have GLM
    # rewrite them from scratch.  This mixes GLM's token-distribution
    # fingerprint into the DeepSeek-dominated output at the content level,
    # creating the kind of cross-paragraph style variance human writing
    # naturally exhibits.  Only stealth modes run this.
    if is_stealth and zhipu_client is not None:
        try:
            inject_paras = _paragraphs(article)
            if len(inject_paras) >= 3:
                inject_count = 1
                inject_candidates = [
                    i for i, p in enumerate(inject_paras)
                    if len(p) >= 60
                ]
                if len(inject_candidates) >= inject_count:
                    selected = random.sample(inject_candidates, inject_count)
                    for para_idx in selected:
                        para_text = inject_paras[para_idx]
                        try:
                            injection_result = await zhipu_client.complete_json(
                                [
                                    {
                                        "role": "system",
                                        "content": (
                                            "You are a paragraph-level rewriter. "
                                            "Rewrite the given paragraph in a noticeably different voice "
                                            "while preserving ALL factual content, names, numbers, "
                                            "and key terminology. Vary sentence structure, word choice, "
                                            "and rhythm. Output ONLY valid JSON: "
                                            '{"rewritten_paragraph": "<string>"}'
                                            if english_output else
                                            "你是段落級改寫器。用明顯不同的語氣改寫給定段落，"
                                            "同時保留所有事實內容、名稱、數字和關鍵術語。"
                                            "變化句子結構、用詞選擇和節奏。只輸出有效 JSON："
                                            '{"rewritten_paragraph": "<string>"}'
                                        ),
                                    },
                                    {"role": "user", "content": para_text},
                                ],
                                temperature=0.82,
                                stage=(
                                    "GLM paragraph injection"
                                    if english_output
                                    else "GLM 段落注入"
                                ),
                                operation_logs=logs,
                                workspace_mode=request.workspace_mode,
                            )
                        except DeepSeekError:
                            continue  # skip this paragraph, keep original
                        rewritten_para = injection_result.get("rewritten_paragraph")
                        if isinstance(rewritten_para, str) and rewritten_para.strip():
                            inject_paras[para_idx] = rewritten_para.strip()
                            quality_metrics["cross_provider_injected"] = True
                            quality_metrics["evaluation_notes"] = (
                                quality_metrics.get("evaluation_notes", []) or []
                            ) + [
                                "🔀 GLM " + (
                                    f"injected paragraph {para_idx + 1}"
                                    if english_output
                                    else f"已注入第 {para_idx + 1} 段"
                                )
                            ]
                    article = "\n\n".join(inject_paras)
                    if logs:
                        logs[-1]["intermediate_article"] = article
                        logs[-1]["intermediate_article_preview"] = article[:120]
        except DeepSeekError:
            append_operation_log(
                logs,
                stage=(
                    "GLM paragraph injection failed"
                    if english_output
                    else "GLM 段落注入失敗"
                ),
                api_status="ERROR",
                duration_ms=0,
                level="warning",
                message=(
                    "GLM paragraph injection call failed; article retained as-is."
                    if english_output
                    else "GLM 段落注入呼叫失敗；文章保持原樣。"
                ),
            )

    # ── Perplexity Disruption (GLM-powered, post-humanization) ─────────
    # Moved to run AFTER all humanization passes so the smoothing edits
    # don't undo the disruption.  Now routed through GLM (Zhipu) instead
    # of DeepSeek flash for deeper cross-provider fingerprint mixing.
    # Select the most AI-smooth sentences and rewrite them at high
    # temperature with uncommon word choices and non-standard word order.
    # Only stealth modes run this; strong stealth uses a wider net.
    if is_stealth:
        low_pp_sentences = select_low_perplexity_sentences(
            article, english_output,
            target_ratio=0.25,
        )
        if low_pp_sentences:
            disruption_temp = max(map_temperature(request.temperature), 0.80)
            try:
                disruption_client = _select_client(
                    mode_policy.disruption_provider, client, zhipu_client, siliconflow_client, volcengine_client
                )
                disruption_result = await disruption_client.complete_json(
                    build_perplexity_disruption_messages(
                        full_article=article,
                        marked_sentences=low_pp_sentences,
                        output_language=request.output_language,
                    ),
                    temperature=disruption_temp,
                    model=_model_for(disruption_client, _light_model, zhipu_client, siliconflow_client, volcengine_client),
                    frequency_penalty=round(0.50 * lh_f_mult, 2),
                    presence_penalty=round(0.40 * lh_p_mult, 2),
                    top_p=round(0.82 - lh_tp_cut, 2),
                    thinking=False,  # mechanical task — no reasoning needed
                    stage=(
                        "Perplexity disruption"
                        if english_output
                        else "困惑度破壞"
                    ),
                    operation_logs=logs,
                    workspace_mode=request.workspace_mode,
                )
                patches = disruption_result.get("sentence_patches")
                if isinstance(patches, list) and patches:
                    # Split into paragraphs first to preserve structure.
                    # SENTENCE_PATTERN skips \n, so a flat "".join() would
                    # lose paragraph breaks — process per paragraph instead.
                    paragraphs = _paragraphs(article)
                    para_sentences: list[list[str]] = []
                    flat_sentences: list[str] = []
                    # Map flat index → (paragraph_idx, local_idx)
                    index_map: list[tuple[int, int]] = []
                    for para_idx, para in enumerate(paragraphs):
                        local = [
                            match.group(0).strip()
                            for match in SENTENCE_PATTERN.finditer(para)
                            if match.group(0).strip()
                        ]
                        para_sentences.append(local)
                        for local_idx in range(len(local)):
                            index_map.append((para_idx, local_idx))
                        flat_sentences.extend(local)

                    changed = 0
                    for patch in patches:
                        idx = patch.get("sentence_index")
                        new_text = patch.get("rewritten_sentence")
                        if (
                            isinstance(idx, int)
                            and 0 <= idx < len(flat_sentences)
                            and isinstance(new_text, str)
                            and new_text.strip()
                        ):
                            para_idx, local_idx = index_map[idx]
                            para_sentences[para_idx][local_idx] = new_text.strip()
                            changed += 1
                    if changed:
                        article = "\n\n".join(
                            "".join(local) for local in para_sentences
                        )
                        if logs:
                            logs[-1]["intermediate_article"] = article
                            logs[-1]["intermediate_article_preview"] = article[:120]
                        if isinstance(disruption_result.get("change_log"), list):
                            quality_metrics["evaluation_notes"] = (
                                quality_metrics.get("evaluation_notes", []) or []
                            ) + [
                                "🔀 " + str(item)
                                for item in disruption_result["change_log"]
                                if isinstance(item, str)
                            ][:8]
                else:
                    append_operation_log(
                        logs,
                        stage=(
                            "Perplexity disruption skipped"
                            if english_output
                            else "困惑度破壞跳過"
                        ),
                        api_status="LOCAL",
                        duration_ms=0,
                        level="info",
                        message=(
                            "The model did not return valid sentence patches."
                            if english_output
                            else "模型未傳回有效的句子補丁。"
                        ),
                    )
            except DeepSeekError:
                append_operation_log(
                    logs,
                    stage=(
                        "Perplexity disruption failed"
                        if english_output
                        else "困惑度破壞失敗"
                    ),
                    api_status="ERROR",
                    duration_ms=0,
                    level="warning",
                    message=(
                        "Perplexity disruption call failed; article retained as-is."
                        if english_output
                        else "困惑度破壞呼叫失敗；文章保持原樣。"
                    ),
                )

    # ── Human Imperfection Injection (P0: anti-cleanliness) ───────────
    # After all model passes, inject controlled "dirt" (typos, self-correction,
    # half-abandoned thoughts) to defeat AI detectors that rely on text cleanliness.
    # For stealth modes, ALWAYS inject at least 1 imperfection regardless of the
    # logic_humanization slider position.  The slider still controls the ceiling:
    #   < 40 → 1 imperfection (stealth floor)
    #   40-69 → 1 imperfection
    #   ≥ 70 → 2 imperfections
    if (
        mode_policy.allow_imperfection_injection
        and is_stealth
        and not turbo
    ):
        effective_lh = max(request.logic_humanization, 40)
        imperfect_article, imperfection_changes = inject_human_imperfections(
            article, request.output_language, effective_lh
        )
        if imperfection_changes:
            article = imperfect_article
            quality_metrics["evaluation_notes"] = (
                quality_metrics.get("evaluation_notes", []) or []
            ) + ["🧹 " + item for item in imperfection_changes]
            append_operation_log(
                logs,
                stage=(
                    "Imperfection injection"
                    if english_output
                    else "人類雜訊注入"
                ),
                api_status="LOCAL",
                duration_ms=0,
                level="info",
                message=(
                    f"Injected {len(imperfection_changes)} human imperfection(s) to break AI cleanliness signature."
                    if english_output
                    else f"已注入 {len(imperfection_changes)} 處人類雜訊以破壞 AI 乾淨度指紋。"
                ),
                intermediate_article=article,
            )

    # ── Humanizer-zh Final Pass (test_mode_1 & test_mode_2) ───────────
    # test_mode_2 runs the full standard stealth pipeline first, then
    # applies Humanizer-zh as the TERMINAL model pass.
    # test_mode_1 skips the stealth pipeline entirely — style analysis
    # → standard rewrite → evaluation → Humanizer-zh final pass.
    # Both modes share this Humanizer-zh call; only test_mode_2
    # additionally runs the sentence-level polish pass below.
    if is_either_test_mode:
        try:
            humanizer_final = await client.complete_json(
                build_humanizer_rewrite_messages(
                    article,
                    style_profile,
                    author_context=request.author_context,
                    output_language=request.output_language,
                    max_output_chars=int(len(request.article_to_rewrite) * 1.15),
                ),
                temperature=_rewrite_temp,
                model=None,  # None → primary (v4-pro) — quality-critical
                stage=(
                    "Humanizer final pass"
                    if english_output
                    else "Humanizer 最終改寫"
                ),
                operation_logs=logs,
                workspace_mode=request.workspace_mode,
            )
            final_article = humanizer_final.get("rewritten_article")
            if isinstance(final_article, str) and final_article.strip():
                final_article_clean, _ = sanitize_plain_text(final_article)
                # Gate: fact-check the Humanizer output before accepting
                _humanizer_accepted = False
                _humanizer_accepted_result = humanizer_final  # first attempt result

                if _quick_fact_check(
                    request.article_to_rewrite,
                    request.author_context,
                    final_article_clean,
                    request.output_language,
                    processing_mode=request.processing_mode,
                    humanizer_final=True,
                ):
                    article = final_article_clean
                    _humanizer_accepted = True
                    if logs:
                        logs[-1]["intermediate_article"] = article
                        logs[-1]["intermediate_article_preview"] = article[:120]
                else:
                    # Diagnose *which* check failed so we can tune the gate.
                    _diag_parts: list[str] = []
                    _allowed = request.article_to_rewrite + "\n" + request.author_context
                    if find_added_identifiers(_allowed, final_article_clean):
                        _diag_parts.append("added-identifiers")
                    _missing_idents = _identifiers(request.article_to_rewrite) and find_missing_identifiers(request.article_to_rewrite, final_article_clean)
                    if _missing_idents:
                        _diag_parts.append("missing-identifiers")
                    _any_ident_issue = bool(find_added_identifiers(_allowed, final_article_clean) or _missing_idents)
                    _ret = length_retention_rate(request.article_to_rewrite, final_article_clean, request.output_language)
                    _length_failed = _ret is not None and not 60 <= _ret <= 150
                    if _length_failed:
                        _diag_parts.append(f"length={_ret}%")
                    _reason = " + ".join(_diag_parts) if _diag_parts else "unknown"

                    # ── Retry: length-only failure → tighter char cap ─────
                    if _length_failed and not _any_ident_issue:
                        _max_chars = max(
                            int(len(request.article_to_rewrite) * 1.4),
                            len(request.article_to_rewrite) + 300,
                        )
                        try:
                            _retry_result = await client.complete_json(
                                build_humanizer_rewrite_messages(
                                    article,
                                    style_profile,
                                    author_context=request.author_context,
                                    output_language=request.output_language,
                                    max_output_chars=_max_chars,
                                ),
                                temperature=_rewrite_temp,
                                model=None,
                                stage=(
                                    "Humanizer retry (length cap)"
                                    if english_output
                                    else "Humanizer 重試（長度限制）"
                                ),
                                operation_logs=logs,
                                workspace_mode=request.workspace_mode,
                            )
                            _retry_article = _retry_result.get("rewritten_article")
                            if isinstance(_retry_article, str) and _retry_article.strip():
                                _retry_clean, _ = sanitize_plain_text(_retry_article)
                                if _quick_fact_check(
                                    request.article_to_rewrite,
                                    request.author_context,
                                    _retry_clean,
                                    request.output_language,
                                    processing_mode=request.processing_mode,
                                    humanizer_final=True,
                                ):
                                    article = _retry_clean
                                    _humanizer_accepted = True
                                    _humanizer_accepted_result = _retry_result
                                    if logs:
                                        logs[-1]["intermediate_article"] = article
                                        logs[-1]["intermediate_article_preview"] = article[:120]
                        except DeepSeekError:
                            pass

                    if not _humanizer_accepted:
                        append_operation_log(
                            logs,
                            stage=(
                                "Humanizer final rejected"
                                if english_output
                                else "Humanizer 最終改寫被拒"
                            ),
                            api_status="LOCAL FAIL",
                            duration_ms=0,
                            level="warning",
                            message=(
                                f"Humanizer final pass failed the fact-check gate ({_reason}); "
                                "pre-Humanizer article retained."
                                if english_output
                                else f"Humanizer 最終改寫未通過事實檢查（{_reason}）；"
                                "保留改寫前文章。"
                            ),
                        )

                # ── Shared acceptance logic (first attempt or retry) ──────
                if _humanizer_accepted:
                    quality_metrics["humanizer_final_pass"] = True
                    if isinstance(_humanizer_accepted_result.get("style_consistency_report"), list):
                        quality_metrics["evaluation_notes"] = (
                            quality_metrics.get("evaluation_notes", []) or []
                        ) + [
                            "🎯 " + str(item)
                            for item in _humanizer_accepted_result["style_consistency_report"]
                            if isinstance(item, str)
                        ][:6]

                    # ── Humanizer Sentence-Level Polish (test_mode_2 only) ──
                    # After the full Humanizer pass, scan for residual AI
                    # patterns / banned words sentence by sentence.  If a
                    # small number of sentences still show issues, run a
                    # second, targeted Humanizer call that ONLY rewrites
                    # those sentences — everything else stays verbatim.
                    if is_test_mode_2:
                        _flagged, _total = _detect_problematic_sentences(
                            article, request.output_language,
                        )
                        _flag_pct = round(len(_flagged) / _total * 100) if _total else 0
                        if len(_flagged) >= 2 and _flag_pct <= 60:
                            try:
                                _polish_result = await client.complete_json(
                                    build_humanizer_sentence_polish_messages(
                                        article,
                                        _flagged,
                                        output_language=request.output_language,
                                    ),
                                    temperature=_rewrite_temp,
                                    model=None,
                                    stage=(
                                        "Humanizer sentence polish"
                                        if english_output
                                        else "Humanizer 句子精修"
                                    ),
                                    operation_logs=logs,
                                    workspace_mode=request.workspace_mode,
                                )
                                _polished = _polish_result.get("rewritten_article")
                                if isinstance(_polished, str) and _polished.strip():
                                    _polished_clean, _ = sanitize_plain_text(_polished)
                                    # Light fact-check on the polished article
                                    # (only identifier checks — number checks
                                    #  are too strict for targeted polish)
                                    _allowed = request.article_to_rewrite + "\n" + request.author_context
                                    if (
                                        not find_added_identifiers(_allowed, _polished_clean)
                                        and (
                                            not _identifiers(request.article_to_rewrite)
                                            or not find_missing_identifiers(
                                                request.article_to_rewrite, _polished_clean,
                                            )
                                        )
                                    ):
                                        article = _polished_clean
                                        quality_metrics["humanizer_sentence_polish"] = True
                                        if logs:
                                            logs[-1]["intermediate_article"] = article
                                            logs[-1]["intermediate_article_preview"] = article[:120]
                                        append_operation_log(
                                            logs,
                                            stage=(
                                                "Humanizer sentence polish"
                                                if english_output
                                                else "Humanizer 句子精修"
                                            ),
                                            api_status="LOCAL",
                                            duration_ms=0,
                                            level="info",
                                            message=(
                                                f"Polished {len(_flagged)}/{_total} flagged sentences "
                                                f"({_flag_pct}%)."
                                                if english_output
                                                else f"已精修 {len(_flagged)}/{_total} 句 "
                                                f"（佔比 {_flag_pct}%）。"
                                            ),
                                        )
                                    else:
                                        append_operation_log(
                                            logs,
                                            stage=(
                                                "Humanizer polish rejected"
                                                if english_output
                                                else "Humanizer 句子精修被拒"
                                            ),
                                            api_status="LOCAL FAIL",
                                            duration_ms=0,
                                            level="warning",
                                            message=(
                                                "Sentence polish failed identifier check; "
                                                "first Humanizer output retained."
                                                if english_output
                                                else "句子精修未通過識別碼檢查；"
                                                "保留第一次 Humanizer 輸出。"
                                            ),
                                        )
                                else:
                                    append_operation_log(
                                        logs,
                                        stage=(
                                            "Humanizer polish skipped"
                                            if english_output
                                            else "Humanizer 句子精修跳過"
                                        ),
                                        api_status="LOCAL",
                                        duration_ms=0,
                                        level="info",
                                        message=(
                                            "Sentence polish returned no valid article."
                                            if english_output
                                            else "句子精修未傳回有效文章。"
                                        ),
                                    )
                            except DeepSeekError:
                                append_operation_log(
                                    logs,
                                    stage=(
                                        "Humanizer polish failed"
                                        if english_output
                                        else "Humanizer 句子精修失敗"
                                    ),
                                    api_status="ERROR",
                                    duration_ms=0,
                                    level="warning",
                                    message=(
                                        "Sentence polish API call failed; "
                                        "first Humanizer output retained."
                                        if english_output
                                        else "句子精修 API 呼叫失敗；"
                                        "保留第一次 Humanizer 輸出。"
                                    ),
                                )
                        elif len(_flagged) >= 1:
                            # 1 flagged sentence — not worth an API call, just note it
                            append_operation_log(
                                logs,
                                stage=(
                                    "Humanizer polish skipped"
                                    if english_output
                                    else "Humanizer 句子精修跳過"
                                ),
                                api_status="LOCAL",
                                duration_ms=0,
                                level="info",
                                message=(
                                    f"Only {len(_flagged)}/{_total} sentence flagged "
                                    f"({_flag_pct}%); below threshold for polish pass."
                                    if english_output
                                    else f"僅 {len(_flagged)}/{_total} 句被標記"
                                    f"（{_flag_pct}%），未達精修門檻。"
                                ),
                            )
            else:
                append_operation_log(
                    logs,
                    stage=(
                        "Humanizer final skipped"
                        if english_output
                        else "Humanizer 最終改寫跳過"
                    ),
                    api_status="LOCAL",
                    duration_ms=0,
                    level="info",
                    message=(
                        "Humanizer did not return a valid rewritten article."
                        if english_output
                        else "Humanizer 未傳回有效的改寫文章。"
                    ),
                )
        except DeepSeekError:
            append_operation_log(
                logs,
                stage=(
                    "Humanizer final failed"
                    if english_output
                    else "Humanizer 最終改寫失敗"
                ),
                api_status="ERROR",
                duration_ms=0,
                level="warning",
                message=(
                    "Humanizer final pass API call failed; "
                    "pre-Humanizer article retained."
                    if english_output
                    else "Humanizer 最終改寫 API 呼叫失敗；"
                    "保留改寫前文章。"
                ),
            )

    if formatting_cleaned:
        append_operation_log(
            logs,
            stage="Plain-text cleanup" if request.workspace_mode == "en" else "純文字清理",
            api_status="LOCAL",
            duration_ms=0,
            message=(
                "Removed Markdown presentation markers from the rewritten article."
                if request.workspace_mode == "en"
                else "已移除重寫文章中的 Markdown 排版標記。"
            ),
        )
    append_operation_log(
        logs,
        stage="Output checks" if request.workspace_mode == "en" else "輸出檢查",
        api_status="LOCAL",
        duration_ms=0,
        level="warning" if warnings else "info",
        message=(
            ("; ".join(warnings) if warnings else "Local distribution and content checks completed with no warnings.")
            if request.workspace_mode == "en"
            else ("；".join(warnings) if warnings else "本機分布與內容檢查完成，未發現警告。")
        ),
    )

    return style_profile, article.strip(), report, warnings, logs, quality_metrics
