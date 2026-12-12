# CTA на VPS

Браузер отправляет JSON на `POST /api/cta`. Сервис проверяет поля и согласие, сохраняет заявку в SQLite и возвращает HTTP 202. Запись заявки и лимита по IP выполняется одной транзакцией. Отдельный поток читает сохранённые записи, отправляет уведомления в Telegram и сохраняет число попыток, время доставки и идентификатор сообщения. Если Telegram отклонил запрос или не ответил, заявка остаётся в очереди.

## Контейнеры

- `site` публикует Astro на `127.0.0.1:18081`.
- `cta` публикует Python API на `127.0.0.1:18080`. Том `fidenta_cta-data` хранит `/data/requests.sqlite3` между обновлениями.
- Nginx на VPS принимает публичный HTTPS и передаёт запросы контейнерам по образцу [host.nginx.conf.example](host.nginx.conf.example). Для API он проставляет `X-Real-IP` из адреса клиента, чтобы браузер не мог задавать IP для лимита.
- Статус API доступен на VPS командой `curl -fsS http://127.0.0.1:18080/healthz`.

## Настройки на VPS

В `/etc/fidenta/cta.env` задаются `TELEGRAM_CHAT_ID`, `TELEGRAM_BOT_TOKEN` и опциональный список `CTA_ALLOWED_ORIGINS` через пробел. Для сайта на том же HTTPS-хосте отдельное разрешение не требуется. Пока токен отсутствует, сервис возвращает HTTP 503 для заявок. После изменения файла пересоздайте контейнер с тегом текущего релиза.

```bash
release=$(sudo readlink /opt/fidenta/current)
sudo env FIDENTA_RELEASE_TAG="${release##*/}" docker compose --project-name fidenta \
  -f "$release/compose.yaml" up -d --no-deps --force-recreate --no-build cta
```

Для сборки канонических URL сайта можно задать `ASTRO_SITE_URL=https://домен` в `/etc/fidenta/site.env`. Для формы на GitHub Pages используется переменная репозитория `PUBLIC_CTA_ENDPOINT` с полным HTTPS-адресом API и соответствующее разрешение origin на VPS.

## GitHub Actions

[Workflow](../.github/workflows/deploy.yml) разворачивает каждый новый коммит из `main` и допускает ручной запуск с той же ветки. Он читает переменные `FIDENTA_VPS_HOST` и `FIDENTA_VPS_PORT`, секреты `FIDENTA_VPS_SSH_KEY` и `FIDENTA_VPS_KNOWN_HOSTS`. На сервере SSH-ключ пользователя `fidenta_deploy` ограничен запуском установленного скрипта [deploy.sh](deploy.sh).

Первый запуск и обновления используют один проект Compose `fidenta`. Скрипт собирает образы, проверяет состояние контейнеров и возвращает предыдущий релиз, если новые контейнеры не прошли проверку. Конфигурация и база хранятся отдельно от релизов. После изменения самого `deploy.sh` обновите его установленную копию `/usr/local/sbin/fidenta-deploy`.
