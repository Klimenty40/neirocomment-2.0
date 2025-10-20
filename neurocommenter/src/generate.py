"""Generate comment variants and validate them before posting."""

from __future__ import annotations

import random
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from emoji import distinct_emoji_list

from .prompt import assemble_prompt
from .store import Outbox
from .util import load_config


@dataclass
class GeneratedComment:
    text: str
    score: float
    meta: dict[str, Any]


WORD_RE = re.compile(r"[\w-]+", re.UNICODE)


def count_words(text: str) -> int:
    return len(WORD_RE.findall(text))


def extract_keywords(text: str, limit: int = 5) -> list[str]:
    tokens = [token.lower() for token in WORD_RE.findall(text) if len(token) > 3]
    freq: dict[str, int] = {}
    for token in tokens:
        freq[token] = freq.get(token, 0) + 1
    sorted_tokens = sorted(freq.items(), key=lambda item: item[1], reverse=True)
    return [token for token, _ in sorted_tokens[:limit]]


def validate_comment(text: str, config: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    words = count_words(text)
    if words < 12 or words > 28:
        reasons.append("длина вне диапазона")
    whitelist = config.get("emoji_whitelist", [])
    emoji_used = distinct_emoji_list(text)
    if len(emoji_used) > 1:
        reasons.append("слишком много эмодзи")
    if any(emoji not in whitelist for emoji in emoji_used):
        reasons.append("эмодзи вне белого списка")
    lower_text = text.lower()
    for word in config.get("stopwords", []):
        if word in lower_text:
            reasons.append("стоп-слово")
            break
    for topic in config.get("forbidden_topics", []):
        if topic in lower_text:
            reasons.append("запрещённая тема")
            break
    if "http" in lower_text or "t.me" in lower_text:
        reasons.append("обнаружена ссылка")
    return (len(reasons) == 0, reasons)


def score_comment(text: str, profile: dict[str, Any]) -> float:
    median = profile.get("length", {}).get("median", 18) or 18
    words = count_words(text)
    diff = abs(words - float(median))
    score = max(0.0, 1.0 - diff / 20)
    if "?" in text:
        score += 0.05
    if words >= 14 and words <= 24:
        score += 0.05
    return round(min(score, 1.0), 3)


def synthesize_sentence(
    keyword: str, constructs: Sequence[str], emoji_pool: Sequence[str]
) -> str:
    construct = next((item for item in constructs if keyword in item.lower()), None)
    if not construct and constructs:
        construct = random.choice(constructs)
    emoji = random.choice(emoji_pool) if emoji_pool else ""
    observation_templates = [
        f"Как вам идея с {keyword}?",
        f"Почему бы не обсудить {keyword}?",
        f"Кому тоже откликается тема {keyword}?",
    ]
    experience_templates = [
        f"Мы не раз опирались на {keyword} и видели, как это спасает ситуацию.",
        f"В проектах {keyword} тоже выручал, особенно когда надо быстро реагировать.",
        f"У коллег {keyword} стал тем самым рычагом, о котором редко говорят.",
    ]
    closing_templates = [
        "Есть смысл обменяться заметками — вдруг кому пригодится.",
        "Если нужен чек-лист, могу наметить структуру без ссылок.",
        "Готов продолжить обсуждение, если есть свои находки.",
    ]
    observation = random.choice(observation_templates)
    experience = random.choice(experience_templates)
    closing = random.choice(closing_templates)
    support = construct or "интересный ход"
    sentence = f"{observation} {experience} {support.capitalize()}. {closing}".strip()
    if emoji:
        sentence = f"{sentence} {emoji}"
    return sentence


def generate_variants(
    post_text: str,
    profile: dict[str, Any],
    context_comments: Sequence[str],
    patterns: Sequence[str],
    desired: int = 3,
) -> list[GeneratedComment]:
    config = load_config()
    prompt = assemble_prompt(post_text, context_comments, profile, patterns)
    keywords = extract_keywords(post_text, limit=5) or ["тема"]
    emoji_pool = config.get("emoji_whitelist", [])
    constructs = list(profile.get("constructs", []))
    if patterns:
        constructs.extend(patterns)
    variants: list[GeneratedComment] = []
    attempts = 0
    while len(variants) < desired and attempts < desired * 3:
        keyword = keywords[attempts % len(keywords)]
        text = synthesize_sentence(keyword, constructs, emoji_pool)
        valid, reasons = validate_comment(text, config)
        attempts += 1
        if not valid:
            continue
        score = score_comment(text, profile)
        meta = {
            "prompt": prompt,
            "keyword": keyword,
            "reasons": reasons,
        }
        variants.append(GeneratedComment(text=text, score=score, meta=meta))
    return variants


def queue_variants(
    session,
    channel_id: int,
    post_id: int,
    variants: Iterable[GeneratedComment],
    status: str = "queued",
) -> list[Outbox]:
    queued: list[Outbox] = []
    for variant in variants:
        out = Outbox(
            channel_id=channel_id,
            post_id=post_id,
            generated_text=variant.text,
            status=status,
            link_used=None,
            meta_json=json_dumps(variant.meta),
        )
        session.add(out)
        queued.append(out)
    session.commit()
    return queued


def json_dumps(data: dict[str, Any]) -> str:
    import json

    return json.dumps(data, ensure_ascii=False)


__all__ = [
    "GeneratedComment",
    "generate_variants",
    "validate_comment",
    "queue_variants",
]
