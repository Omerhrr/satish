# Architecture

## The pieces

```
 ┌───────────────┐  ┌─────────────────┐  ┌───────────────────┐
 │ Telegram bot  │  │ Mini App        │  │ Browser extension │
 │ (apps/bot)    │  │ (apps/web)      │  │ (apps/extension)  │
 └──────┬────────┘  └────────┬────────┘  └─────────┬─────────┘
        │                    │  the wallet runs here: keys,
        │                    │  signing, Bitcoin + Lightning
        │                    │                     │
        │                    └──────────┬──────────┘
        │                               │ signed-in API calls (never keys)
        ▼                               ▼
 ┌──────────────────────────────────────────────────────────┐
 │ Satish server (services/api, FastAPI)                    │
 │  Wallet services   @usernames, payment requests,         │
 │                    group pay, alerts, rates              │
 │  Developer API     keys, payment requests, webhooks,     │
 │                    Lightning hand-on, demo shop          │
 └──────┬───────────────────┬──────────────────┬────────────┘
        │                   │                  │
   SQLite/Postgres     Redis + worker      Operator Lightning wallet
                                            (Breez Spark, receives and
                                             forwards developer payments)

 Outside services: mempool.space (Bitcoin data), Breez/Spark (Lightning),
 CoinGecko and open.er-api.com (rates), Onramper (buy bitcoin)
```

## What runs where

| Part | Where | Holds |
|---|---|---|
| Wallet | on the person's device, in the Mini App or extension | the encrypted recovery phrase, signing, Bitcoin and Lightning |
| Bot | server (`bot` container) | Telegram commands, group pay cards, payment link hand-off, sign-in codes for the extension |
| API | server (`api` container) | accounts, @usernames and signed address pools, payment requests, developer API, demo shop, operator Lightning wallet |
| Worker | server (`worker`) | payment checks, alerts, webhooks, Telegram messages, clean-up |
| Web | server (`web`) | serves the Mini App |

## Trust boundaries

1. **Device and server.** Keys never cross. The server gets only what it needs to help: signed receive addresses for @usernames, the addresses someone asks it to watch for alerts, and a signed Lightning address.
2. **Telegram and server.** Telegram login data is checked with the bot token on every sign-in. Sessions last 24 hours (30 days for the extension) and can be revoked.
3. **Developers and Satish.** API keys can only create and read their owner's payment requests. Webhooks are signed and only go to public `https://` addresses.
4. **The operator wallet.** The one place the server holds a key that can spend: the operator's Lightning wallet (`XP_TK_WALLET_MNEMONIC`). It receives developer Lightning payments and forwards them within seconds, so keep only a small amount there.

## Data

The server database holds accounts and Telegram links, sessions, @usernames and their address pools, payment requests, developer keys (hashed) and webhooks, group payments, price alerts, savings goals, alert subscriptions, notifications and an audit trail.

It holds **no recovery phrases, no private keys and no balances**.

Older databases also hold tables from removed features: an early server-side wallet, and Satish AI with its TK credits. They have no models in the code and nothing writes to them; they were left in place so no data was deleted without a decision. Closing an account still erases that person's rows in them.

Rules that matter for money:

- A payment request is marked paid by a compare-and-set on its status, so only one check can win.
- Each Lightning forward to a developer uses a fixed idempotency key made from the request id, so a retry can't pay twice.

## Code layout

```
apps/web            Nuxt 4 app (Mini App + extension build)
  app/lib           wallet core: keys, signing, Lightning, backup, Shamir
apps/extension      extension manifest, background script, build
apps/bot            Telegram bot (aiogram)
services/api        FastAPI server
services/worker     background jobs (arq)
services/telegram-adapter
                    sends notifications through the Telegram Bot API
packages/py-core    shared models, settings, services
packages/api-client typed client used by the app
deploy              Docker, Caddy, settings template
```
