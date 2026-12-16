# План улучшений бота «Гачигнида»

Аудит: `telegram-poop-bot-master`, ветка `cloudflare-worker`, версия v105 (`8389e374`), 16.12.2026.
Критерии: надёжность, стоимость (D1 free tier), UX, безопасность, поддерживаемость.

## 1. Метод

- Полное чтение кода воркера, конфигов (`wrangler.jsonc`, `.dev.vars`), миграций и тестов.
- Фактическое поведение продакшена: o11y-телеметрия, `getMe` / `getWebhookInfo` / `getMyCommands` Telegram API.
- Стоимость: расход строк D1 (инцидент 15.12: 7.5M из 5M за сутки).
- Сравнение с другими Telegram-ботами и руководствами (источники в конце).

## 2. Как устроены другие боты

- **Webhook + очередь.** Стартовый шаблон на Workers ([tunogya](https://github.com/tunogya/cloudflare-telegram-bot-template)) принимает вебхук через Hono, сразу отвечает `200 OK`, а обработку отдаёт в Cloudflare Queues; D1 хранит данные, KV — идемпотентность.
- **Durable Objects для состояния** ([flashblaze](https://flashblaze.xyz/posts/cloudflare-workers-durable-objects-telegram-bot/)): у каждого пользователя свой экземпляр с близким к нулю временем доступа вместо D1.
- **grammY прямо предупреждает** ([deployment-types](https://grammy.dev/guide/deployment-types)): долгую middleware в вебхуке держать нельзя. Telegram ждёт завершения запроса, иначе повторно присылает тот же update, и бот обрабатывает его несколько раз («бот спамит одинаковыми ответами»). Рекомендуемый выход — очередь.
- **Меню команд**: `setMyCommands` регистрирует команды в интерфейсе Telegram динамически, без BotFather.
- **Mini Apps** ([core.telegram.org/bots/webapps](https://core.telegram.org/bots/webapps)) для сложного UI, **платежи** и **inline mode** ([bot features](https://core.telegram.org/bots/features)) для богатых сценариев.

## 3. Что найдено и что сделано

| Область | Проблема | Исправление |
|---|---|---|
| D1-стоимость | Полный скан `messages` каждую минуту съедал 6.25M чтений/сутки | R1: сжатие памяти раз в 10 минут, ограниченный backlog; подтверждено в проде |
| Надёжность | Ответ 500 от `saveMessage` при квоте D1 → Telegram копил 617 апдейтов | R1: `saveMessage` best-effort, бот отвечает даже при сбое D1 |
| Игровая логика | `set_points` затирал Act II | R1: Act II сохраняется |
| Напоминания | Гонки при параллельной отправке | R1: атомарные задачи; R4: retry с откатом 5 мин |
| Секреты | Вебхук проверялся обычным сравнением строк | R1: timing-safe сравнение |
| Приватность | `/mydata` мог выгрузить данные в группу | R5: только в личке; `/deletedata` с подтверждением |
| ИИ | Нет управления в чате, нет учёта задержки | R2: `/ai on|off`, `/style`; батчи A–C: «печатает…», статус, `/memory clear`, `/sum` |
| ИИ | Не понимал фото | Батч B: vision-модель Workers AI (`AI_VISION_MODEL`) |
| Контекст ответа | Бот не знал, кто reply-нул и что было в медиа | R6: `@user (Name)`, плейсхолдеры медиа |
| Память | Нет просмотра | R6: `/memory` |
| Внутренние | Дублирование, мёртвый код, лишние индексы | R1/R3/R6: NAV_TEXTS, кеш целей, миграция 0009 |
| Тесты/CI | Нет проверки в репозитории | R4/R5: тесты fallback, GitHub Actions `check.yml`; итог 197/197 |
| Защита входа | Нет лимита тела вебхука | R5: 1 МБ, 413 до парсинга |

## 4. Живая проверка (16.12.2026)

```
getMe: ok=True id=8661179023 username=Ga4iGnida_bot
webhook: url=https://telegram-poop-bot.klaksivex.workers.dev/telegram/webhook pending=0 lastError=[]
getMyCommands: пусто → setMyCommands: ok=True
now: /help /game /top /remind /ai /style /memory /sum /everyone /mydata
```

o11y за последний час: 59 служебных событий, 9×302, 7×200, **ни одного 5xx**.
Ограничение: отправить сообщение от лица пользователя из этой среды нельзя, поэтому ответы команд проверены тестами (165/165), а не живой перепиской. Меню команд установлено вживую.

После P0 (финальный деплой v91 `352ffdb3`): созданы очереди `poop-bot-updates` и `poop-bot-updates-dlq`, миграция `0010_processed_updates` применена удалённо, деплой подтвердил `Producer for poop-bot-updates` / `Consumer for poop-bot-updates`. Тесты: 168/168.

## 5. Roadmap: что осталось

### P0 — надёжность под нагрузкой

1. ~~**Очередь для вебхука**~~ — **сделано (v90).** Producer/consumer `poop-bot-updates` + DLQ; вебхук отвечает Telegram сразу, обработка идёт в `queue()` последовательно (`max_concurrency: 1`), чтобы сохранялся порядок Telegram по чатам. Inline-фоллбэк остаётся для тестов и локальной разработки.
2. ~~**Идемпотентность по `update_id`**~~ — **сделано.** Таблица `processed_updates` (миграция 0010): update «занимается» до обработки и освобождается при ошибке, чтобы retry очереди мог его обработать снова.
3. ~~**Склейка быстрых сообщений (batching)**~~ — **сделано.** Durable Object `ChatBatcher` на чат (`src/objects/chat_batcher.ts`): буфер с debounce 1.5 с, не более 10 сообщений или 8 с на пачку; команды и медиа выпускаются сразу, чтобы не задерживать ответ. При выпуске буфер сливается чистой функцией `mergeBurst` (`src/bot/batching.ts`): подряд идущие текстовые сообщения одного автора становятся одним update, поэтому ИИ отвечает один раз со всей пачкой в контексте. Ошибка отправки в очередь оставляет буфер, alarm повторяется, а идемпотентность по `update_id` гасит повторы.

### P1 — UX и эксплуатация

4. ~~**`/settings` с кнопками**~~ — **сделано.** `/settings` (владелец): ИИ вкл/выкл, смена характера через flow-ввод, просмотр и очистка памяти с подтверждением.
5. ~~**Rate limit ИИ по чату**~~ — **сделано.** Скользящее окно в `brain.ts`: 8 вызовов в минуту на чат плюс 3-секундный кулдаун между ответами.
6. ~~**Алерт владельцу при 5xx**~~ — **сделано.** `alertAdmin` (`src/lib/alert.ts`) с throttling 10 минут через D1: вызывается из `processUpdate` при падении вебхука, из cron при исчерпанных попытках напоминаний и при сбоях повторов платежей/возвратов.
7. ~~**`npm run set-commands`**~~ — **сделано.** `scripts/commands.mjs`: меню команд для default / all_private_chats / all_group_chats, проверено вживую.

### P2 — развитие

8. ~~Расширение Mini App и Telegram widgets~~ — **зафиксировано как отдельный проект.** Mini App живёт в отдельном Worker и отдельном репозитории `telegram-poop-game` (`C:\Users\Rusla\poop-bot\telegram-poop-game`, ветка `master`, собственный GDD); этот бот интегрируется с ним только подписанными URL, игровыми карточками, рейтингами и платежами. Проверка 16.12.2026: `npm run check` там даёт 3 падающих теста (425/428) — `config-integrity` («has one ally reaction after each non-final boss with unique lines») и 2 probe-теста в неотслеживаемом `tests/recheck-probes.test.ts`; поэтому сначала нужен отдельный аудит игры, а не расширение поверх красного дерева. Telegram widgets (анонс 2026) — платформенная фича фронтенда Mini App, в этом репозитории точки интеграции нет.
9. ~~Локализация en/ru~~ — **сделано.** Каталог строк `src/bot/i18n.ts` (ru/en), язык чата хранится в `ai_cfg.lang` (по умолчанию ru), переключатель в `/settings`. Переведены все пользовательские команды, игровая карточка и админ-панель целиком (экраны, кнопки, подтверждения, подсказки ввода). Единственная русская заглушка — «Без названия» для косметики без id и имени.
10. ~~Дашборд задержки ИИ~~ — **сделано.** Агрегаты по дням в `settings` (`ai_lat:<день>`: ответы, суммарные мс, максимум, сбои), ретеншн 30 дней в cron, отчёт владельцу через `/stats`.

## 6. Отклонено и почему

- **Durable Object ради батчинга** — очередь проще и дешевле для этого объёма.
- **Смена фреймворка (Hono и т.п.)** — grammY уже работает, выгоды нет.
- **Long polling вместо webhook** — Workers не держит процесс, webhook единственный вариант.
- **Отдельная база для каждого пользователя (DO-SQLite)** на free-плане ради latency — D1 здесь узкое место только при квоте, а квота уже ограничена.

## 7. Проверка

```powershell
npm run typecheck   # tsc --noEmit, чисто
npm test            # 18 файлов, 197/197
```

Деплой: `.\node_modules\.bin\wrangler.cmd deploy` (v105 `8389e374`).

## 8. Нейросеть: Workers AI или FreeLLMAPI (решение)

Держим **Workers AI основной**, FreeLLMAPI — только резерв (`AI_FALLBACK_URL`). Причины:

- бесплатный дневной лимит Workers AI и ноль внешних зависимостей: бот работает, даже если домашний ПК выключен, Tailscale разлогинен или пропал свет;
- резерв уже реализован в `askModel` (`src/ai/brain.ts`): при квоте, 429 или пустом ответе запрос уходит в OpenAI-совместимый `/v1/chat/completions` с таймаутом 45 с;
- полный переезд на FreeLLMAPI экономит нейроны Cloudflare, но ставит весь бот в зависимость от домашнего интернета и funnel.

Если качество ответов не устраивает: сначала сменить `AI_MODEL` на более сильную модель Workers AI или подтянуть промпт, и только если это не помогло — поднимать funnel и переезжать. Деньги: обе схемы на free-плане, платных вызовов нет.

Замер скорости 16.12.2026 (o11y, 29 ответов за 2 часа): Workers AI — медиана 15.3 с, среднее 15.9 с; FreeLLMAPI — медиана 16.2 с, среднее 17.2 с. Скорость не является аргументом за переезд: узкое место — модель и длинный контекст, а не провайдер.

## Источники

- grammY: [Long Polling vs. Webhooks](https://grammy.dev/guide/deployment-types), [Cloudflare Workers](https://grammy.dev/hosting/cloudflare-workers-nodejs)
- [tunogya/cloudflare-telegram-bot-template](https://github.com/tunogya/cloudflare-telegram-bot-template) — Hono + grammY + Queues + D1 + KV
- [flashblaze: Telegram bot on Workers + Durable Objects](https://flashblaze.xyz/posts/cloudflare-workers-durable-objects-telegram-bot/)
- Telegram: [Bot Features](https://core.telegram.org/bots/features), [Mini Apps](https://core.telegram.org/bots/webapps), [Webhooks guide](https://core.telegram.org/bots/webhooks)
