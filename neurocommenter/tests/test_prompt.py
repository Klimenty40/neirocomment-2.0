from src.generate import validate_comment
from src.prompt import assemble_prompt, paraphrase_sample


def test_assemble_prompt_contains_sections():
    profile = {
        "emoji": {"top": [{"emoji": "🔥", "count": 5}]},
        "length": {"median": 18},
        "tone_mix": {"positive": 0.6, "neutral": 0.3},
        "topics": {"0": ["маркетинг", "рост"]},
        "samples": ["Пример комментария"],
    }
    prompt_text = assemble_prompt(
        "Новый пост о продуктах", ["Лучший комментарий"], profile, ["образец"]
    )
    assert "Пост:" in prompt_text
    assert "Лучшие подходы" in prompt_text
    assert "Идея:" in prompt_text


def test_paraphrase_adds_wrapper():
    result = paraphrase_sample("Это круто!")
    assert result.startswith("Идея:")
    assert result != "Это круто!"


def test_validate_comment_enforces_rules():
    config = {
        "emoji_whitelist": ["🔥"],
        "stopwords": ["подписывайся"],
        "forbidden_topics": ["токсичность"],
    }
    ok, _ = validate_comment(
        (
            "Как вам идея о гибких спринтах, прозрачных созвонах и командных "
            "ретроспективах каждую неделю?🔥"
        ),
        config,
    )
    assert ok
    bad, reasons = validate_comment("Подписывайся скорее!", config)
    assert not bad
    assert any("стоп" in reason for reason in reasons)
