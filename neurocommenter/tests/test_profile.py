from src.profile import summarise_comments


def test_profile_handles_mixed_texts():
    texts = [
        "Очень люблю, когда делятся кейсами!",
        "Только эмодзи 😊",
        "Длинный текст " + "слово " * 70,
    ]
    summary = summarise_comments(texts)
    assert summary["length"]["median"] > 0
    assert "emoji" in summary


def test_detect_antipatterns_spots_long_texts():
    df = summarise_comments(["слово " * 80])
    issues = df["anti_patterns"]
    assert any("слишком длин" in issue for issue in issues)
