from src import analyze


def test_normalize_text_replaces_links():
    text = "Смотри https://t.me/test и пиши"
    assert "<URL>" in analyze.normalize_text(text)


def test_extract_emojis_unique():
    text = "Привет🔥🔥😉"
    emojis = analyze.extract_emojis(text)
    assert set(emojis) == {"🔥", "😉"}


def test_comments_to_dataframe_stats():
    comments = ["Это полезно!", "Только эмодзи 😊"]
    df = analyze.comments_to_dataframe(comments)
    assert df.shape[0] == 2
    assert "emoji_count" in df.columns
    assert df.loc[df["text"] == "Только эмодзи 😊", "emoji_count"].iloc[0] >= 1
