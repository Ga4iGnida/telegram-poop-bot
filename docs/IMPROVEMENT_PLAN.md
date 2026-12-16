# План улучшений бота «Гачигнида»

Аудит: `telegram-poop-bot-master`, ветка `cloudflare-worker`, версия v89 (`6355baa`), 16.12.2026.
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
| D1-стоимость | Полный скан `messages` каждую минуту съедал 6.25M чтений/сутки | R1: сжатие памяти раз в час, ограниченный backlog; подтверждено в проде |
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
| Тесты/CI | Нет проверки в репозитории | R4/R5: тесты fallback, GitHub Actions `check.yml`; итог 165/165 |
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

## 5. Roadmap: что осталось

### P0 — надёжность под нагрузкой

1. **Очередь для вебхука (Cloudflare Queues).** Сейчас `handleWebhook` ждёт `bot.handleUpdate` целиком, включая ответ ИИ; резервный ИИ ждёт до 45 с. Если ответ дольше таймаута Telegram, update придёт повторно и бот ответит дважды. План: вебхук кладёт update в очередь и сразу отвечает `200`; consumer обрабатывает и пишет в чат. Заодно D1-задержки уходят из критического пути.
2. **Идемпотентность по `update_id`** (KV или таблица D1): отбрасывать повторные доставки при ретраях.
3. **Склейка быстрых сообщений (batching).** В consumer'е очереди собрать сообщения чата за 1–2 с окна и ответить один раз — сейчас каждое сообщение обрабатывается отдельно.

### P1 — UX и эксплуатация

4. **`/settings` с кнопками** вместо набора текстовых команд (`/ai`, `/style`, `/memory`).
5. **Rate limit ИИ по chat/user** — сейчас только точечные кулдауны (`/sum`, `/everyone`).
6. **Алерт владельцу при 5xx** из cron (переиспользовать `sendMessage`).
7. **`npm run set-commands`** для меню команд из репозитория (сейчас `setMyCommands` выполнен вручную).

### P2 — развитие

8. Расширение Mini App и Telegram widgets (анонс 2026).
9. Локализация en/ru.
10. Дашборд задержки ИИ по данным o11y.

## 6. Отклонено и почему

- **Durable Object ради батчинга** — очередь проще и дешевле для этого объёма.
- **Смена фреймворка (Hono и т.п.)** — grammY уже работает, выгоды нет.
- **Long polling вместо webhook** — Workers не держит процесс, webhook единственный вариант.
- **Отдельная база для каждого пользователя (DO-SQLite)** на free-плане ради latency — D1 здесь узкое место только при квоте, а квота уже ограничена.

## 7. Проверка

```powershell
npm run typecheck   # tsc --noEmit, чисто
npm test            # 14 файлов, 165/165
```

Деплой: `.\node_modules\.bin\wrangler.cmd deploy` (v89 `13e8a0d6`).

## Источники

- grammY: [Long Polling vs. Webhooks](https://grammy.dev/guide/deployment-types), [Cloudflare Workers](https://grammy.dev/hosting/cloudflare-workers-nodejs)
- [tunogya/cloudflare-telegram-bot-template](https://github.com/tunogya/cloudflare-telegram-bot-template) — Hono + grammY + Queues + D1 + KV
- [flashblaze: Telegram bot on Workers + Durable Objects](https://flashblaze.xyz/posts/cloudflare-workers-durable-objects-telegram-bot/)
- Telegram: [Bot Features](https://core.telegram.org/bots/features), [Mini Apps](https://core.telegram.org/bots/webapps), [Webhooks guide](https://core.telegram.org/bots/webhooks)
