# Neurocommenter MVP

Neurocommenter — минимальный сервис для полуавтоматического комментинга в Telegram. Сервис собирает посты и обсуждения канала, строит профиль лучших комментариев, генерирует варианты ответов и помогает отправлять их с user-сессии с контролем темпа. База данных — SQLite, аналитика на scikit-learn, Telegram API через Telethon.

## Возможности и ограничения

- Работает с публичными каналами и их discussion-чатаcми.
- Требуется user-сессия Telegram (номер телефона, API ID/Hash).
- Генерация локальная: эвристики + TF-IDF, без прямого доступа к LLM.
- Cloudflare Worker используется как редирект с KV-логированием кликов.

## Быстрый старт

```bash
cd neurocommenter
poetry install
cp .env.example .env
```

Заполните `.env` (API_ID, API_HASH, TG_PHONE). Первый запуск Telethon попросит код подтверждения — он выводится в консоль, введите его вручную.

Создайте базу и загрузите данные:

```bash
poetry run python -m src.main fetch --channel <username> --limit 100
poetry run python -m src.main profile --channel <username>
poetry run python -m src.main watch --channel <username>
```

В отдельном окне можно запускать постинг по требованию:

```bash
poetry run python -m src.main post --channel <username>
```

### Остальные команды

- `poetry run python -m src.main dryrun --channel <username> --post-id <id>` — генерация вариантов для отдельного поста без отправки.
- `poetry run python -m src.main stats --hours 24` — краткая статистика по последним часам.
- `make run-watch` / `make run-post` — сокращённые обёртки (перед запуском экспортируйте `CHANNEL`).

## Конфигурация

Основные параметры лежат в `config.json`:

- `limits.posts` и `limits.top_comments_per_post` — сколько постов и топ-комментов собирать.
- `tempo.X/Y_seconds/Z_minutes` — темп отправки комментариев (серии, задержки, пауза между сериями).
- `kmeans_k` — число кластеров для тем.
- `emoji_whitelist`, `stopwords`, `forbidden_topics` — ограничения генерации.
- `watch_poll_seconds` — период опроса в режиме `watch`.

Измените файл под свой канал и перезапустите сервис. База данных по умолчанию `neurocommenter.sqlite3` в корне проекта.

## Тесты и линтинг

```bash
poetry run pytest
poetry run ruff check src tests
poetry run black --check src tests
poetry run mypy src
```

## Cloudflare Worker

Файл `workers/cf_redirect_worker.js` — готовый worker, который логирует переходы и делает 302 на `https://t.me/<channel>/<post>`. Для деплоя:

1. Создайте KV namespace (например, `neurocommenter-clicks`).
2. Привяжите его к переменной `CLICKS` в `wrangler.toml`.
3. Установите `CLOUDFLARE_ACCOUNT_ID` и `KV_NAMESPACE` в окружении.
4. Задеплойте worker: `wrangler publish workers/cf_redirect_worker.js`.

## Антиспам и правила

- Соблюдайте темп из `config.json`, не отправляйте серии без пауз.
- Включите случайные задержки (реализовано в команде `post`).
- Не вставляйте прямые ссылки — используйте мягкий намёк или редирект-URL.
- Регулярно обновляйте профиль канала, чтобы генерация оставалась релевантной.
- Уважайте правила Telegram и локальные законы, не собирайте персональные данные (Worker хэширует IP и не хранит открытые адреса).

## Юридические заметки

- Используйте Telethon в соответствии с [Terms of Service Telegram](https://core.telegram.org/api/terms).
- Не публикуйте персональные данные пользователей и не автоматизируйте агрессивный спам.
- Храните доступы (API ключи, сессии) только на доверенных устройствах.

## Где править конфиг и данные

- `.env` — токены и настройки Telethon.
- `config.json` — лимиты, стоп-слова, темп постинга.
- `neurocommenter.sqlite3` — база с постами, комментариями и очередью.
