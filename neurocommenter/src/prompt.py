"""Prompt assembly for the comment generator."""

from __future__ import annotations

import random
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .analyze import normalize_text

SYNONYMS = {
    "классно": "здорово",
    "класс": "здорово",
    "люблю": "обожаю",
    "спасибо": "благодарю",
    "важно": "значимо",
    "интересно": "любопытно",
}

INSTRUCTION_TEMPLATE = (
    "Ты — живой, эмпатичный собеседник. Держи тон теплым, избегай прямых продаж. "
    "Комментируй на 12–28 слов, максимум один эмодзи из разрешенного списка. "
    "Структура: вопрос или наблюдение → личный опыт → мягкая поддержка/намек. "
    "Избегай токсика, политоты, внутренней кухни. Ссылки только как деликатный намек."
)


def paraphrase_sample(text: str) -> str:
    """Crude paraphrasing to avoid reusing comments verbatim."""

    lowered = text.strip()
    for src, dst in SYNONYMS.items():
        lowered = re.sub(rf"\b{src}\b", dst, lowered, flags=re.IGNORECASE)
    lowered = normalize_text(lowered)
    lowered = lowered.rstrip(".?!")
    return f"Идея: {lowered.capitalize()}."


def build_system_prompt(profile: Mapping[str, Any]) -> str:
    emoji_whitelist = profile.get("emoji", {}).get("top", [])
    whitelist_display = (
        ", ".join(item["emoji"] for item in emoji_whitelist[:3])
        if emoji_whitelist
        else "🔥, 💡"
    )
    length = profile.get("length", {})
    target = f"Медианный размер: {int(length.get('median', 18))} слов."
    tone_mix = profile.get("tone_mix", {})
    tone_hint = (
        f"Тон: {tone_mix.get('positive', 0.0):.0%} позитив, "
        f"{tone_mix.get('neutral', 0.0):.0%} спокойный."
    )
    top_topics = profile.get("topics", {}).get("0", [])
    topic_hint = ", ".join(top_topics[:3]) if top_topics else "бизнес, развитие"
    return (
        f"{INSTRUCTION_TEMPLATE}\n"
        f"Фокус канала: {topic_hint}\n"
        f"Эмодзи белого списка: {whitelist_display}.\n"
        f"{target} {tone_hint}"
    )


def few_shot_examples(samples: Sequence[str], max_examples: int = 5) -> list[str]:
    cleaned = [sample for sample in samples if sample]
    random.shuffle(cleaned)
    subset = cleaned[:max_examples]
    return [paraphrase_sample(sample) for sample in subset]


def assemble_prompt(
    post_text: str,
    context_comments: Sequence[str],
    profile: Mapping[str, Any],
    samples: Sequence[str],
) -> str:
    system_prompt = build_system_prompt(profile)
    few_shots = few_shot_examples(samples)
    if few_shots:
        example_block = "\n".join(f"- {example}" for example in few_shots)
    else:
        example_block = "- Идея: короткая поддержка с наблюдением."
    context_block = "\n".join(
        f"> {normalize_text(comment)}" for comment in context_comments[:3]
    )
    return (
        f"{system_prompt}\n\n"
        f"Контекст новых постов:\n{context_block}\n\n"
        f"Лучшие подходы:\n{example_block}\n\n"
        f"Пост:\n{normalize_text(post_text)}"
    )


__all__ = [
    "assemble_prompt",
    "build_system_prompt",
    "few_shot_examples",
    "paraphrase_sample",
]
