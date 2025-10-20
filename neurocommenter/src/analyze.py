"""Text analytics utilities for channel profiling and generation."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
from emoji import distinct_emoji_list
from scipy.sparse import csr_matrix
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .util import load_config

URL_RE = re.compile(r"https?://\S+|t\.me/\S+", re.IGNORECASE)
WHITESPACE_RE = re.compile(r"\s+")
PRONOUNS_FIRST = {"я", "мы", "мой", "моя", "наш", "нам"}
PRONOUNS_SECOND = {"ты", "вы", "тебе", "вам", "твой", "ваш"}
PAST_TENSE_SUFFIXES = ("л", "ла", "ли", "ло")
NEGATIVE_WORDS = {"плохо", "ужас", "токс", "ненавижу", "больно"}
POSITIVE_WORDS = {"класс", "люблю", "нравится", "рад", "супер", "огонь"}


@dataclass
class CommentStats:
    text: str
    clean_text: str
    word_count: int
    char_count: int
    emoji_count: int
    emoji_density: float
    exclamations: int
    questions: int
    first_person: int
    second_person: int
    has_story: bool
    tone: str


def normalize_text(text: str) -> str:
    """Replace links with tokens and trim whitespace."""

    replaced = URL_RE.sub("<URL>", text)
    replaced = WHITESPACE_RE.sub(" ", replaced.strip())
    return replaced


def extract_emojis(text: str) -> list[str]:
    """Return a list of unique emojis preserving order."""

    return distinct_emoji_list(text)


def count_words(text: str) -> int:
    return len([token for token in text.split(" ") if token])


def detect_story(tokens: Sequence[str]) -> bool:
    if "я" not in tokens:
        return False
    return any(token.endswith(PAST_TENSE_SUFFIXES) for token in tokens)


def detect_tone(tokens: Sequence[str]) -> str:
    positive = sum(1 for token in tokens if token in POSITIVE_WORDS)
    negative = sum(1 for token in tokens if token in NEGATIVE_WORDS)
    if positive > negative:
        return "positive"
    if negative > positive:
        return "negative"
    return "neutral"


def analyse_comment(text: str) -> CommentStats:
    clean = normalize_text(text)
    tokens = clean.lower().split(" ") if clean else []
    emojis = extract_emojis(text)
    emoji_density = len(emojis) / max(len(tokens), 1)
    exclamations = text.count("!")
    questions = text.count("?")
    first_person = sum(1 for token in tokens if token in PRONOUNS_FIRST)
    second_person = sum(1 for token in tokens if token in PRONOUNS_SECOND)
    tone = detect_tone(tokens)
    has_story = detect_story(tokens)
    return CommentStats(
        text=text,
        clean_text=clean,
        word_count=count_words(clean),
        char_count=len(clean),
        emoji_count=len(emojis),
        emoji_density=emoji_density,
        exclamations=exclamations,
        questions=questions,
        first_person=first_person,
        second_person=second_person,
        has_story=has_story,
        tone=tone,
    )


def comments_to_dataframe(comments: Iterable[str]) -> pd.DataFrame:
    stats = [analyse_comment(text) for text in comments]
    data = pd.DataFrame([s.__dict__ for s in stats])
    if data.empty:
        return pd.DataFrame(
            columns=[
                "text",
                "clean_text",
                "word_count",
                "char_count",
                "emoji_count",
                "emoji_density",
                "exclamations",
                "questions",
                "first_person",
                "second_person",
                "has_story",
                "tone",
            ]
        )
    return data


def build_tfidf(texts: Sequence[str]) -> tuple[TfidfVectorizer, csr_matrix]:
    if not texts:
        raise ValueError("No texts provided for TF-IDF build")
    vectorizer = TfidfVectorizer(max_features=2048, ngram_range=(1, 2))
    matrix = vectorizer.fit_transform(texts)
    return vectorizer, matrix


def top_phrases(
    vectorizer: TfidfVectorizer, matrix: csr_matrix, top_k: int = 20
) -> list[str]:
    sums = np.asarray(matrix.sum(axis=0)).ravel()
    indices = np.argsort(sums)[::-1][:top_k]
    terms = np.array(vectorizer.get_feature_names_out())
    return terms[indices].tolist()


def cluster_texts(
    matrix: csr_matrix, k: int | None = None
) -> tuple[np.ndarray, KMeans]:
    config = load_config()
    k_value = k or config.get("kmeans_k", 8)
    if matrix.shape[0] < k_value:
        k_value = max(1, matrix.shape[0])
    if k_value == 1:
        labels = np.zeros(matrix.shape[0], dtype=int)
        dummy = KMeans(n_clusters=1, n_init="auto")
        dummy.fit(matrix.toarray())
        return labels, dummy
    model = KMeans(n_clusters=k_value, random_state=42, n_init="auto")
    labels = model.fit_predict(matrix.toarray())
    return labels, model


def similarity_to_clusters(
    vectorizer: TfidfVectorizer,
    matrix: csr_matrix,
    text: str,
    labels: np.ndarray,
) -> dict[int, float]:
    vector = vectorizer.transform([normalize_text(text)])
    sims = cosine_similarity(vector, matrix)[0]
    results: dict[int, list[float]] = {}
    for sim, label in zip(sims, labels, strict=False):
        results.setdefault(int(label), []).append(float(sim))
    return {label: float(np.mean(values)) for label, values in results.items()}


def emoji_frequency(comments: Iterable[str]) -> Counter[str]:
    counter: Counter[str] = Counter()
    for comment in comments:
        counter.update(extract_emojis(comment))
    return counter


def tone_distribution(df: pd.DataFrame) -> dict[str, float]:
    if df.empty:
        return {"positive": 0.0, "neutral": 0.0, "negative": 0.0}
    counts = df["tone"].value_counts(normalize=True)
    return {
        tone: float(counts.get(tone, 0.0))
        for tone in ["positive", "neutral", "negative"]
    }


__all__ = [
    "CommentStats",
    "normalize_text",
    "extract_emojis",
    "comments_to_dataframe",
    "build_tfidf",
    "top_phrases",
    "cluster_texts",
    "similarity_to_clusters",
    "emoji_frequency",
    "tone_distribution",
]
