# Ручной сценарий проверки

1. Подготовить окружение:
   - `poetry install`
   - `cp .env.example .env` и заполнить API_ID, API_HASH, TG_PHONE.
2. Запустить `poetry run python -m src.main fetch --channel <username> --limit 20` и убедиться, что посты и комментарии попали в базу (`neurocommenter.sqlite3`).
3. Выполнить `poetry run python -m src.main profile --channel <username>` и сохранить JSON профиля.
4. Запустить `poetry run python -m src.main dryrun --channel <username> --post-id <msg_id>` и убедиться, что выводятся 2–3 варианта комментариев.
5. Открыть другой терминал и запустить `poetry run python -m src.main watch --channel <username>` — после появления нового поста должны появиться строки о генерации и записи в outbox.
6. Выполнить `poetry run python -m src.main post --channel <username>` и убедиться, что комментарий отправился от user-сессии, статус в outbox изменился на `sent`.
7. Проверить Cloudflare Worker, выполнив HTTP-запрос `curl "https://<worker-domain>/tg?c=<channel>&p=<post>&v=<outbox>"` и убедиться, что происходит редирект на `https://t.me/<channel>/<post>` и в KV появляется запись.
