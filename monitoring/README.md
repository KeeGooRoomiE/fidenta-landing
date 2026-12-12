# Мониторинг Fidenta

В Docker Compose работают четыре независимых сервиса. Они используют существующие `TELEGRAM_BOT_TOKEN` и `TELEGRAM_CHAT_ID` из `/etc/fidenta/cta.env`. Если CTA получает доступ к Telegram через HTTPS-прокси, тот же `HTTPS_PROXY` в этом файле используется для проверки Telegram и отправки алертов.

| Сервис | Что проверяет |
|---|---|
| `monitor-site` | Главная страница по HTTPS. Алерт после трёх ошибок подряд. |
| `monitor-ssl` | Срок и валидность сертификата, который отдаёт сайт. Напоминания за 21, 7 и 2 дня, отдельный алерт при сбое Certbot. |
| `monitor-telegram` | Доступность Bot API и настроенного чата. Алерт после трёх ошибок подряд. |
| `monitor-containers` | Состояние и рестарты контейнеров по данным локального сборщика Docker. Алерт после трёх плохих замеров или трёх рестартов за 5 минут. |

Проверки выполняются раз в минуту. Алерт о смене состояния сохраняется в SQLite на томе `fidenta_monitor-data`. Если Telegram недоступен, уведомления отправятся после восстановления связи. При отключении VPS мониторинг с этого VPS останавливается.

## Установка на VPS

Перед первым контейнерным деплоем создайте каталог для данных локального сборщика.

```bash
sudo install -d -m 0755 /var/lib/fidenta-monitor
```

После первого деплоя установите и включите systemd-таймер. Сборщик читает только поля состояния заданных контейнеров и пишет JSON для `monitor-containers`. Сам контейнер мониторинга читает JSON через bind mount.

```bash
sudo install -m 0644 /opt/fidenta/current/monitoring/fidenta-docker-snapshot.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start fidenta-docker-snapshot.service
sudo systemctl enable --now fidenta-docker-snapshot.timer
```

По умолчанию отслеживаются `fidenta-site-1` и `fidenta-cta-1`. При появлении CMS задайте список имён в `/etc/fidenta/monitor-containers.env`, например `FIDENTA_MONITORED_CONTAINERS="fidenta-site-1 fidenta-cta-1 cms-app"`.

Следующие обновления микросервисов устанавливает действующий workflow деплоя `main`. Системные файлы таймера нужно установить заново, если меняется их содержимое. Сборщик при каждом запуске берёт скрипт из текущего релиза.

## Тестовые сообщения

```bash
sudo docker exec fidenta-monitor-site-1 python monitor.py site --test
sudo docker exec fidenta-monitor-ssl-1 python monitor.py ssl --test
sudo docker exec fidenta-monitor-telegram-1 python monitor.py telegram --test
sudo docker exec fidenta-monitor-containers-1 python monitor.py containers --test
```
