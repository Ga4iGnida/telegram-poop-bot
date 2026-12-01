# Таня vs Бывшие — Telegram-бот + игра на Cloudflare Workers

Один Worker на бесплатном плане Cloudflare:

- **бот** (`grammY`, webhook) — реакции, авто-💩, стикеры, триггеры, цели, `/everyone`, запуск игры, рейтинги, админка;
- **игра** — статика `/game/` из Workers Static Assets;
- **API игры** — все эндпоинты, которые вызывает фронтенд;
- **D1** — база (SQLite) вместо PostgreSQL/SQLite-файла;
- **один домен** — `https://<worker>.workers.dev` (или свой), без Render/Netlify.

## Живой деплой

- Воркер: https://telegram-poop-bot.klaksivex.workers.dev
- Игра: https://telegram-poop-bot.klaksivex.workers.dev/game/
- Webhook: `https://telegram-poop-bot.klaksivex.workers.dev/telegram/webhook`

Legacy-версия на Python (`main.py`, `db/`, `routes/`, `game_data/`) осталась в репозитории как источник истины и для старых тестов. Для деплоя на Cloudflare она не используется.

---

## Быстрый старт локально

```powershell
npm install
copy .dev.vars.example .dev.vars
# впиши BOT_TOKEN, WEBHOOK_SECRET, ADMIN_ID, PUBLIC_URL=http://127.0.0.1:8787
npm run db:migrate:local
npm run dev
```

Проверка:

```powershell
curl http://127.0.0.1:8787/health
curl http://127.0.0.1:8787/api/game/config
```

Игра: `http://127.0.0.1:8787/game/`.

Тесты и типы:

```powershell
npm test
npm run typecheck
```

---

## Деплой на Cloudflare (free)

1. Войти в Cloudflare:

```powershell
.\node_modules\.bin\wrangler login
```

2. Создать D1:

```powershell
.\node_modules\.bin\wrangler d1 create telegram-poop-bot
```

Wrangler выведет `database_id`. Вставь его в `wrangler.jsonc` вместо
`REPLACE_WITH_D1_DATABASE_ID`.

3. Создать схему:

```powershell
npm run db:migrate:remote
```

4. Положить секреты (значения не коммитятся):

```powershell
.\node_modules\.bin\wrangler secret put BOT_TOKEN
.\node_modules\.bin\wrangler secret put WEBHOOK_SECRET
.\node_modules\.bin\wrangler secret put ADMIN_ID
.\node_modules\.bin\wrangler secret put ADMIN_USERNAME
```

`ADMIN_USERNAME` хранится только для отображения; права владельца теперь
проверяются **только по ID**.

5. Прописать реальный адрес в `wrangler.jsonc` → `vars.PUBLIC_URL`
   (например `https://telegram-poop-bot.<твой-поддомен>.workers.dev`).

6. Задеплоить:

```powershell
npm run deploy
```

7. Включить webhook и команды:

```powershell
npm run webhook:set
```

Скрипт берёт `BOT_TOKEN`, `PUBLIC_URL`, `WEBHOOK_SECRET` из переменных
окружения или `.dev.vars` и ставит webhook на `PUBLIC_URL/telegram/webhook`.

Проверка:

```powershell
npm run webhook:info
.\node_modules\.bin\wrangler tail
```

---

## Переменные

| Имя | Где | Зачем |
|---|---|---|
| `BOT_TOKEN` | secret | Telegram Bot API, подпись игровых токенов |
| `WEBHOOK_SECRET` | secret | заголовок `X-Telegram-Bot-Api-Secret-Token` |
| `ADMIN_ID` | secret | единственный владелец бота |
| `ADMIN_USERNAME` | secret | только отображение |
| `PUBLIC_URL` | `wrangler.jsonc` | ссылки на игру |
| `GAME_SHORT_NAME` | `wrangler.jsonc` | short name игры из BotFather |
| `BOT_USERNAME` | `wrangler.jsonc` | кэш username для API игры |

---

## Импорт старой базы из PostgreSQL

```powershell
$env:DATABASE_URL="postgresql://..."
python scripts/export_to_d1.py --out data.sql
.\node_modules\.bin\wrangler d1 execute DB --remote --file=data.sql
```

Экспортируются все таблицы, `INSERT OR REPLACE` можно запускать повторно.
После импорта проверь `settings.game_overrides`, `raid_events` и `admin_data`.

---

## Что перенесено

**Бот**

- `/start`, `/menu`, `/help`, `/game`, `/top`, `/rating`;
- цели: добавить/удалить/показать, авто-💩, стикеры, фразы-триггеры;
- бомбардировка реакциями `💩` и снятие реакций (5–100 сообщений);
- личные стикеры/фото/видео, привязка к цели;
- `/everyone` (админы группы + известные участники, без 100 `getChatMember`);
- inline-режим, кнопка HTML5-игры, лидерборды;
- админка: статистика, игроки, сброс/удаление, рейд, техработы, заморозка
  рейтинга, тестеры, анонс, сброс рейтинга, вайп прогресса.

**API игры** — 30 маршрутов, которые реально вызывает `static/game/js`:
конфиг, авторизация Telegram, сохранения, колода, рейтинги, рейд, соло-рейд,
магазин, мета, таланты, достижения, аватарки.

**Не перенесено (сознательно):**

- глубокий редактор баланса из старой админки (он правил Python-данные);
  оверрайды остались в `settings.game_overrides` и применяются на лету;
- массовая рассылка (нужна Cloudflare Queue, отдельная бесплатная квота);
- `/logs` и `/debug` (отдавали PII и зависели от файлового лога);
- автоудаление сообщений длиннее 30 секунд (лимит `scheduler.wait`).

---

## Лимиты бесплатного Cloudflare

| Лимит | Free | Что это значит |
|---|---|---|
| Запросы Worker | 100 000/день | хватает небольшому чату |
| CPU | 10 мс/запрос | конфиг игры кэшируется в изоляте; при регулярном превышении — Workers Paid ($5) |
| D1 запросы | 50/инвокацию | горячие пути покрыты тестом `query budget` |
| D1 чтение/запись | 5 млн строк/день, 100 тыс. записей/день | сообщения сохраняются только для целей |
| D1 размер | 500 МБ | более чем достаточно |
| Static Assets | 20 000 файлов, 25 МиБ/файл | у игры ~386 файлов |

`/api/game/config` собирает 420 КБ JSON один раз на изолят и дальше отдаёт
закэшированную строку. Лидерборды и мета читаются только при запросе.

---

## Безопасность: что исправлено

- **Админ только по ID.** Старая проверка по `@username` позволяла забрать
  права после переименования/освобождения ника.
- **Фарм урона в рейде.** Уменьшение `run_damage` больше не добавляет урон:
  дельта считается по `run_id` и водяному знаку `last_run_damage`.
- **Повторная сдача забега.** `game_run_receipts` не даёт дважды начислить
  награды за один `run_id`.
- **Техработы** проверяются и в мета/магазине, а не только в score/save.
- **Публичный конфиг** больше не отдаёт список тестеров (`maintenance_testers`).
- **`/api/game/profile/{uid}`** больше не создаёт записи в БД на чтении и
  отдаёт 404 для неизвестного игрока.
- **Аватарки** — лимит запросов и проверка, что игрок существует.
- **Токены** с датой из будущего отклоняются; query-токен по-прежнему
  поддерживается для совместимости, но API принимает и `Authorization: Bearer`.
- **`/logs` и `/debug`** не перенесены — меньше поверхности атаки.
- SQL — только параметризованный; HTML в ответах бота экранируется.

Остаётся клиентская доверенность: score, соло-рейд и `battle_won` приходят
с клиента. Полная защита — это серверный replay боя или подписанные чекпоинты;
в рамках бесплатного Worker это отдельный проект. Текущие меры закрывают
самые дешёвые эксплойты, но не делают рейтинг «античит-непробиваемым».

---

## Структура

```
src/
  index.ts          # fetch-роутер: webhook, /api, assets
  env.ts
  api/              # HTTP API игры
  bot/              # grammY: команды, реакции, админка, FSM в D1
  db/               # D1-запросы и бизнес-логика
  game/config.ts    # база из config.json + оверрайды
  game/data/config.json
  lib/              # токены, Telegram API, auth, лимиты
migrations/0001_init.sql
static/game/        # фронтенд игры (как есть)
scripts/            # dump_game_data.py, export_to_d1.py, webhook.mjs
tests/              # vitest + node:sqlite (D1-совместимый шим)
```

---

## Полезные команды

```powershell
npm run gen:data           # пересобрать src/game/data/config.json из Python game_data
npm run db:migrate:local   # локальная D1
npm run db:migrate:remote  # боевая D1
npm run dev                # wrangler dev
npm run deploy             # wrangler deploy
npm run webhook:set        # setWebhook + setMyCommands
npm run webhook:delete
npm run webhook:info
```

---

## Откат на Python

Старый бот никуда не делся. Если Cloudflare-версия не подходит:

```powershell
pip install -r requirements.txt
python main.py
```

Но тогда нужен PostgreSQL (`DATABASE_URL`) или локальный `history.db`, а
long polling не совместим с Workers. Это только аварийный вариант.
