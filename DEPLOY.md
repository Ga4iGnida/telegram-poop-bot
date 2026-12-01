# Деплой бота

Бот — отдельный Cloudflare Worker. Игра деплоится из репозитория
`telegram-poop-game` и здесь не обновляется.

## Один раз подключить Git

В Cloudflare Dashboard:

1. **Workers & Pages** → `telegram-poop-bot`.
2. **Settings** → **Builds** → **Connect**.
3. Выбрать GitHub-репозиторий `Ga4iGnida/telegram-poop-bot`.
4. Production branch: `cloudflare-worker`.
5. Build command: `npm run check`.
6. Deploy command: `npm run deploy`.
7. Preview builds: **выключить**.
8. Сохранить и выполнить первый build.

После этого каждый push в `cloudflare-worker` запускает:

```text
npm run check   # тесты + typecheck
npm run deploy  # wrangler deploy
```

Если `npm run check` упал, деплой не выполняется. Секреты Worker
(`BOT_TOKEN`, `WEBHOOK_SECRET`, `ADMIN_ID`, `ADMIN_USERNAME`) при деплое
не меняются.

## Миграции D1

Автоматически **не применяются**. Перед деплоем кода, которому нужна
новая схема, выполнить вручную:

```bash
npm run db:migrate:remote
```

Автодеплой не должен менять схему без контроля: откат кода не откатывает
миграцию.

## Откат

- Код: `git revert <commit>` и push — Cloudflare соберёт и задеплоит
  предыдущую версию.
- Быстро: Worker → **Deployments** → **Version History** → выбрать
  предыдущую версию → rollback.
- Миграции D1 откатываются отдельно, вручную.

## Если автодеплой не сработал

Проверить **Deployments** → **View build history**. Частые причины:
упали тесты, изменился `wrangler.jsonc`, нет доступа к GitHub-репозиторию.
Локальный аварийный деплой всё ещё работает: `npm run deploy`.
