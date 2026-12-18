<p align="center"><img src="README-banner.svg" alt="Таня vs Бывшие — Telegram bot" width="100%"></p>

<p align="center">
  <a href="https://telegram-poop-bot.klaksivex.workers.dev"><img src="https://img.shields.io/badge/OPEN-Live_bot-229ED9?style=for-the-badge&logo=telegram&logoColor=white" alt="Live bot service"></a>
  <a href="https://telegram-poop-game.klaksivex.workers.dev/game/"><img src="https://img.shields.io/badge/PLAY-HTML5_game-c6a56b?style=for-the-badge&logo=html5&logoColor=181916" alt="Play game"></a>
  <a href="https://github.com/Ga4iGnida/telegram-poop-game"><img src="https://img.shields.io/badge/GAME_WORKER-Repository-24292f?style=for-the-badge&logo=github&logoColor=white" alt="Game worker repository"></a>
</p>

# Таня vs Бывшие — Telegram Bot

The Telegram entry point for the **Таня vs Бывшие** project. Built on Cloudflare Workers with grammY, webhook delivery and D1 persistence. The browser game runs in a separate Worker so bot and game deployments can be maintained independently.

## At a glance

- **Telegram integration:** webhook-based bot built with grammY.
- **Reliable update processing:** incoming updates are queued and processed by a Worker consumer.
- **Persistent data:** Cloudflare D1 stores bot-side data and the shared game database.
- **AI fallback:** optional OpenAI-compatible endpoint for chat and audio transcription when the primary AI route is unavailable.
- **Game integration:** the bot launches and communicates with the separate HTML5 game Worker.

## Architecture

```mermaid
flowchart LR
    TG[Telegram] --> BOT[Bot Worker / grammY]
    BOT --> Q[Update Queue]
    Q --> D1[(Cloudflare D1)]
    BOT <--> GAME[Game Worker]
    GAME <--> D1
    BOT -. optional AI fallback .-> AI[OpenAI-compatible endpoint]
```

## Local development

```powershell
npm install
copy .dev.vars.example .dev.vars
# BOT_TOKEN, WEBHOOK_SECRET, ADMIN_ID
# PUBLIC_URL=http://127.0.0.1:8787
# GAME_URL=http://127.0.0.1:8788
npm run db:migrate:local
npm run dev
```

Health check:

```powershell
curl http://127.0.0.1:8787/health
```

Run checks:

```powershell
npm test
npm run typecheck
```

## Related services

| Service | Repository / URL |
|---|---|
| Telegram bot | [Live Worker](https://telegram-poop-bot.klaksivex.workers.dev) · [Source](https://github.com/Ga4iGnida/telegram-poop-bot) |
| HTML5 game | [Play](https://telegram-poop-game.klaksivex.workers.dev/game/) · [Source](https://github.com/Ga4iGnida/telegram-poop-game) |

<details>
<summary><strong>Full deployment, configuration and operations guide</strong></summary>

# Таня vs Бывшие — Telegram-бот

Бот на Cloudflare Workers: `grammY`, webhook, D1. Игра вынесена в отдельный Worker и репозиторий, чтобы деплой одного не ломал другой:

- бот: https://github.com/Ga4iGnida/telegram-poop-bot
- игра: https://github.com/Ga4iGnida/telegram-poop-game
- общая D1: `telegram-poop-bot`

## Живой деплой

- Бот: https://telegram-poop-bot.klaksivex.workers.dev
- Игра: https://telegram-poop-game.klaksivex.workers.dev/game/
- Webhook: `https://telegram-poop-bot.klaksivex.workers.dev/telegram/webhook`

Legacy-версия на Python удалена из репозитория после переноса на Cloudflare; деплой идёт только из этого Worker'а.

---

## Быстрый старт локально

```powershell
npm install
copy .dev.vars.example .dev.vars
# BOT_TOKEN, WEBHOOK_SECRET, ADMIN_ID
# PUBLIC_URL=http://127.0.0.1:8787 (этот бот)
# GAME_URL=http://127.0.0.1:8788 (отдельный Worker игры)
npm run db:migrate:local
npm run dev
```

Проверка:

```powershell
curl http://127.0.0.1:8787/health
```

Игра запускается из отдельного репозитория на `http://127.0.0.1:8788/game/`.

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

3. Создать очередь обновлений и её DLQ (вебхук отвечает Telegram сразу, а обработка идёт в consumer):

```powershell
.\node_modules\.bin\wrangler queues create poop-bot-updates
.\node_modules\.bin\wrangler queues create poop-bot-updates-dlq
```

4. Создать схему:

```powershell
npm run db:migrate:remote
```

5. Положить секреты (значения не коммитятся):

```powershell
.\node_modules\.bin\wrangler secret put BOT_TOKEN
.\node_modules\.bin\wrangler secret put WEBHOOK_SECRET
.\node_modules\.bin\wrangler secret put ADMIN_ID
.\node_modules\.bin\wrangler secret put ADMIN_USERNAME
```

`ADMIN_USERNAME` хранится только для отображения; права владельца теперь
проверяются **только по ID**.

6. Прописать реальные адреса в `wrangler.jsonc` → `vars.PUBLIC_URL`
   (адрес этого бота, например `https://telegram-poop-bot.<твой-поддомен>.workers.dev`)
   и `vars.GAME_URL` (адрес Worker'а игры, например
   `https://telegram-poop-game.<твой-поддомен>.workers.dev`).

7. Задеплоить:

```powershell
npm run deploy
```

8. Включить webhook и команды:

```powershell
npm run webhook:set
```

Скрипт берёт `BOT_TOKEN`, `PUBLIC_URL`, `WEBHOOK_SECRET` из переменных
окружения или `.dev.vars` и ставит webhook на `PUBLIC_URL/telegram/webhook`.

9. Игра деплоится отдельно из репозитория `telegram-poop-game`:

```powershell
cd ..\telegram-poop-game
npm install
.\node_modules\.bin\wrangler secret put BOT_TOKEN
.\node_modules\.bin\wrangler secret put ADMIN_ID
.\node_modules\.bin\wrangler secret put ADMIN_USERNAME
npm run deploy
```

Оба Worker'а используют одну D1. Миграции применяй только из одного места,
чтобы не плодить конфликтующие файлы.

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
| `PUBLIC_URL` | `wrangler.jsonc` | адрес этого бота для webhook |
| `GAME_URL` | `wrangler.jsonc` | адрес отдельного Worker'а игры |
| `GAME_SHORT_NAME` | `wrangler.jsonc` | short name игры из BotFather |
| `BOT_USERNAME` | `wrangler.jsonc` | username бота (кэш) |
| `AI_FALLBACK_URL` | secret | OpenAI-совместимый резервный endpoint, обычно `https://.../v1` |
| `AI_FALLBACK_KEY` | secret | ключ FreeLLMAPI для резервного endpoint |
| `AI_FALLBACK_MODEL` | secret, optional | модель резерва для чата, по умолчанию `auto` |
| `AI_FALLBACK_TRANSCRIBE_MODEL` | secret, optional | модель резерва для голоса, по умолчанию `auto` |
| `AI_RELAY_SECRET` | secret | общий секрет с локальным прокси (`x-relay-secret`) |

---

## AI fallback: FreeLLMAPI через Tailscale Funnel

Когда Workers AI исчерпывает дневную квоту, бот пробует
OpenAI-совместимый `/v1/chat/completions`. Локальный FreeLLMAPI нельзя
подключить напрямую: Worker не видит `127.0.0.1`.

Схема:

```text
Worker -> https://<pc>.<tailnet>.ts.net/v1/chat/completions
       -> локальный прокси 127.0.0.1:31416
       -> FreeLLMAPI 127.0.0.1:31415
```

### 1. Локальный прокси

FreeLLMAPI оставь на `127.0.0.1:31415`. Прокси пускает только
`/v1/chat/completions`, `/v1/audio/transcriptions` и `/v1/models`, проверяет
секрет, поэтому dashboard наружу не попадает.

```powershell
$env:RELAY_SECRET = "<32+ случайных символов>"
$env:TARGET = "http://127.0.0.1:31415"
node scripts/freellmapi-proxy.mjs
```

Проверка локально:

```powershell
curl http://127.0.0.1:31416/                                  # 404
curl http://127.0.0.1:31416/v1/models `
  -H "x-relay-secret: <RELAY_SECRET>" `
  -H "Authorization: Bearer <FREELLMAPI_KEY>"
```

### 2. Tailscale Funnel

1. Установи Tailscale и войди в бесплатный личный аккаунт.
2. В admin console включи HTTPS certificates для tailnet.
3. Опубликуй только прокси. Используй TLS-terminated TCP, а не HTTP reverse
proxy: в HTTP-режиме Funnel ненадёжно пропускает POST с телом запроса, и
Cloudflare Worker получает timeout.

```powershell
tailscale funnel --bg --tls-terminated-tcp=443 tcp://127.0.0.1:31416
tailscale funnel status
```

Получишь стабильный `https://<machine>.<tailnet>.ts.net`. Проверь с телефона
по мобильному интернету, что `/v1/models` отвечает, а `/` отдаёт `404`.
Worker отправляет явный `Content-Length`: без него POST через Funnel зависает.

### 3. Секреты Worker'а

```powershell
.\node_modules\.bin\wrangler secret put AI_FALLBACK_URL
# https://<machine>.<tailnet>.ts.net/v1
.\node_modules\.bin\wrangler secret put AI_FALLBACK_KEY
# ключ FreeLLMAPI
.\node_modules\.bin\wrangler secret put AI_RELAY_SECRET
# тот же RELAY_SECRET, что у прокси
# опционально:
.\node_modules\.bin\wrangler secret put AI_FALLBACK_MODEL
# auto
```

После `npm run deploy` бот сначала идёт в Workers AI, а при `429`/ошибке —
в FreeLLMAPI. Текст идёт в `/v1/chat/completions`, голосовые и видеокружки —
в `/v1/audio/transcriptions`. Если оба недоступны, раз в 10 минут
отправляется уведомление.

### 4. Автозапуск как служба Windows

Прокси должен работать постоянно. На этой машине он установлен как служба
`FreeLLMAPIProxy` (Automatic, LocalSystem), а не через папку Startup:

```powershell
Get-Service FreeLLMAPIProxy
sc.exe qc FreeLLMAPIProxy
Get-Content C:\ProgramData\FreeLLMAPIProxy\service.log -Tail 30
Get-Content C:\ProgramData\FreeLLMAPIProxy\proxy.log -Tail 30
```

Служба запускает `C:\ProgramData\FreeLLMAPIProxy\start-proxy.ps1`; скрипт
поднимает Node-прокси и перезапускает его при падении. Для остановки/удаления:

```powershell
Stop-Service FreeLLMAPIProxy
sc.exe delete FreeLLMAPIProxy
```

FreeLLMAPI — GUI-приложение, оно по-прежнему запускается из папки Startup
(`FreeLLMAPI.vbs`). Служба поднимается при загрузке, но FreeLLMAPI станет
доступен только после входа пользователя в Windows.

Важно:

- ПК должен быть включён; при выключенном FreeLLMAPI fallback не работает.
- Tailscale Funnel публичный: защита — `AI_RELAY_SECRET` + ключ FreeLLMAPI.
  Не публикуй порт `31415` напрямую.
- FreeLLMAPI всё равно отправляет промпты в выбранные тобой бесплатные
  LLM-провайдеры. Для чувствительных данных используй локальный Ollama или
  не отправляй их в AI.
- ngrok/localhost.run завершают TLS у себя и видят трафик в открытом виде;
  для приватных чатов их лучше не использовать.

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
- ИИ в чатах и личке: `/ai on|off`, `/style текст`, `/memory` (владелец), `/settings` — то же кнопками и переключатель языка ru/en, `/stats` — задержка ИИ за неделю, `/sum [N]` — сводка последних N сообщений;
- Понимает фото (описывает картинку vision-моделью), голосовые и кружки (транскрипция);
- цели: добавить/удалить/показать, авто-💩, стикеры, фразы-триггеры;
- бомбардировка реакциями `💩` и снятие реакций (5–100 сообщений);
- личные стикеры/фото/видео, привязка к цели;
- `/everyone` (админы группы + известные участники, без 100 `getChatMember`);
- `/mydata` — экспорт данных бота, `/deletedata confirm` — удаление сообщений, заметок ИИ, напоминаний и участий;
- inline-режим, кнопка HTML5-игры, лидерборды;
- админка: статистика, игроки, сброс/удаление, рейд, техработы, заморозка
  рейтинга, тестеры, анонс, сброс рейтинга, вайп прогресса.

**API игры** живёт в отдельном репозитории `telegram-poop-game` и отдельном
Worker'е: конфиг, авторизация Telegram, сохранения, колода, рейтинги, рейд,
соло-рейд, магазин, мета, таланты, достижения, аватарки.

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
| D1 чтение/запись | 5 млн строк/день, 100 тыс. записей/день | история чата для памяти AI |
| D1 размер | 500 МБ | более чем достаточно |
| Static Assets | 20 000 файлов, 25 МиБ/файл | у игры ~386 файлов (в отдельном Worker'е) |

`/api/game/config` собирает 420 КБ JSON один раз на изолят и дальше отдаёт
закэшированную строку. Лидерборды и мета читаются только при запросе.

---

## Память AI

- В `messages` хранится до **2000** последних сообщений на чат; старые
  удаляются пачками при записи.
- В промпт попадают последние **500** сообщений чата (до **48 000** символов),
  в хронологическом порядке и от всех участников, а не по одному пользователю.
- Всё, что старше этого окна, периодически сжимается в rolling summary
  (`ai_chat_memory`) и подмешивается в системный промпт. Сжатие запускается
  после ответа бота и страховочно кроном каждые 10 минут, батчами по 40 сообщений.
  Сводку делает Workers AI, при его недоступности — FreeLLMAPI.
- Ответы самого бота тоже сохраняются (`role = 'assistant'`) и попадают в
  историю, поэтому он видит, что уже говорил.
- Личные заметки о людях (`ai_people`, `/who`) и ростер участников идут
  отдельным блоком.
- Историю видят выбранные AI-провайдеры (Workers AI или FreeLLMAPI); это
  обычные сообщения чата, не отправляйте туда то, что не должно уходить
  провайдерам.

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
- **Токены** с датой из будущего отклоняются; API принимает токен в
  `Authorization: Bearer` или в теле запроса. Query-строка больше не принимается,
  чтобы токен не попадал в логи и Referer.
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
  index.ts          # fetch-роутер: webhook, /health, redirect на игру
  env.ts
  ai/               # промпт и персона, память, резерв FreeLLMAPI, vision
  bot/              # grammY: команды, реакции, админка, FSM в D1, i18n
  db/               # D1-запросы и бизнес-логика бота
  objects/          # Durable Object ChatBatcher (склейка быстрых сообщений)
  game/config.ts    # база из config.json + оверрайды
  game/data/config.json
  lib/              # токены, Telegram API
migrations/         # 0001_init .. 0010_processed_updates
scripts/            # webhook.mjs, commands.mjs, freellmapi-proxy.mjs
tests/              # vitest + node:sqlite (D1-совместимый шим)
```

Игра и её API — в отдельном репозитории `telegram-poop-game`.

---

## Полезные команды

```powershell
npm run db:migrate:local   # локальная D1
npm run db:migrate:remote  # боевая D1
npm run dev                # wrangler dev
npm run deploy             # wrangler deploy
npm run webhook:set        # setWebhook + setMyCommands
npm run webhook:delete
npm run webhook:info
```

---

## Payments / D1

Shared D1 schema is owned by the game repository (`telegram-poop-game/migrations`). This repository's `0008_payment_events.sql` only owns the bot payment inbox. Do not add new game tables here; add them to the game migration chain.

## Лицензия

MIT — см. `LICENSE`. Копирайт: Ga4iGnida, 2026.


</details>

<p align="center"><sub>Telegram × Cloudflare Workers × D1</sub></p>
