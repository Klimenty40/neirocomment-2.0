# Neurocommenter 2.0

Исходники и инструкции находятся в директории [`neurocommenter/`](neurocommenter/README.md).

## Быстрый старт

```bash
cd neurocommenter
poetry install
cp .env.example .env
```

Далее заполните переменные в `.env` и следуйте руководству внутри каталога проекта.

## Где править конфигурацию

- `neurocommenter/config.json` — лимиты, стоп-слова и темп постинга.
- `neurocommenter/.env` — ключи и доступы Telegram/OpenAI.
- `neurocommenter/neurocommenter.sqlite3` — локальная база данных (создаётся автоматически).

Подробности, тесты и инструкции по деплою Cloudflare Worker описаны в [документации проекта](neurocommenter/README.md).
