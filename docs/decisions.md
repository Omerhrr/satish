# Design decisions

The decisions that shape Satish today, and why. Earlier, superseded choices are in the git history.

## 1. The wallet lives on the device, not the server

An early version kept the wallet on the server, which needed the recovery phrase to sign. That is not self-custody. Now keys are made, stored (encrypted with the person's password) and used only on the device, with `@scure/bip39`, `@scure/bip32` and `@scure/btc-signer`. The server has no wallet keys and no wallet endpoints. Bitcoin data comes from an Esplora server (mempool.space by default).

**Trade-off:** losing the phone means restoring from the 12 words (or the Telegram backup). The Esplora server sees which addresses are looked up.

## 2. Lightning on the device with the Breez SDK on Spark

Small payments need Lightning, but running a Lightning node for every user would mean holding liquidity and operating channels, and a custodial Lightning account would break the self-custody promise. The Breez SDK on Spark runs in the app (WebAssembly), from the same 12 words.

**Trade-off:** Spark transfers are co-signed by independent operators. They can't take funds and people can always exit on-chain, but it is a weaker guarantee than plain Bitcoin. The app explains this.

## 3. One password opens both wallets

"Unlock Satish" decrypts the phrase once per session for Bitcoin and Lightning. Showing the words, exporting keys and changing the password ask again. Locking forgets it.

## 4. @usernames without giving the server the xpub

The phone uploads a pool of its own receive addresses, each signed by a wallet identity key that can vouch for addresses but can't spend. The server hands out one per payment; the payer's phone checks the signature and remembers the key. Lightning addresses are published the same way.

**Trade-off:** the server learns which payments went to which username, but not balances or anything else.

## 5. Encrypted backup to the person's own Telegram, and social recovery

The phrase can be stored in Telegram Cloud Storage, encrypted with the same password; the address book syncs with its own key. Separately, the phrase can be split 2-of-3 among trusted people (Shamir's secret sharing with a checksum).

## 6. Safety for real life

An "I've checked" step for new addresses, large amounts and high fees; a daily spending limit that delays large sends by 30 seconds; app lock; fixing stuck payments with replace-by-fee; a recovery and family guide; export to other wallets. On mainnet, the app suggests keeping savings elsewhere above 1,000,000 sats until there has been an independent review.

## 7. Money in local terms

Amounts can be typed in sats or any currency (live rates from CoinGecko and open.er-api.com). What is sent is always the sats shown at that moment. The app speaks 12 languages, and Satish AI answers in the person's language.

## 8. Two ways to open Satish: Telegram and the browser

One Nuxt app, two builds. The browser extension (Manifest V3, side panel) signs in by sending a one-time code to the bot, so it shares the Telegram account. The wallet itself is per device.

## 9. Satish for developers

API keys (`sk_test_`, `sk_live_`, stored hashed, shown once) can only create, read and cancel their owner's payment requests. Requests take sats or any currency, `metadata` and `redirect_url`. Webhooks are signed (`Satish-Signature: t=...,v1=HMAC-SHA256`), retried with backoff, and only sent to public `https` addresses.

Bitcoin goes straight to the developer's @username address pool.

## 10. Developer Lightning: Satish receives, then forwards

A developer's Lightning wallet is on their phone, so the server can't see payments to it. Satish's operator Lightning wallet issues the invoice, marks the request paid at once (so the webhook fires immediately), then forwards the sats to the developer's Spark address, once per request (with a stable idempotency key), retrying up to 6 times.

**Trade-off:** Satish holds the money for a few seconds. Chosen so developers get instant webhooks. `methods: ["onchain"]` opts out.

## 11. A real demo shop

Kaduna Kicks is a separate web page with its own "server" that prices carts from its own catalogue and calls the payment request code exactly as a merchant would. It is opened from the app with a signed 4-hour pass, and orders are paid to whoever opened it.

## 12. Dev mode fails closed

Dev mode (sign-in without Telegram) is off by default and refused in staging and production.

## 13. Operator tools need a credential

`/ops` routes need `XP_OPS_OPERATOR_TOKEN`, compared in constant time, and every attempt is logged. Without it, they stay closed.

## 14. Rate limits, shared across workers

Token-bucket limits per kind of route (sign-in, money, reading), keyed by the signed-in user. With Redis they are shared across workers.

## 15. Settings keep the `XP_` prefix

The project began under another name. Server settings keep the `XP_` prefix, and some internal names keep `xp`, so existing servers and databases keep working. Everything people see says Satish.

## 16. Satish AI was removed after the hackathon

Satish AI, a research assistant paid in TK credits, was the first app built on Satish payments during the Btrust Build-A-thon. Afterwards it was removed so Satish could focus on the wallet and payments: less code, a smaller attack surface, no AI provider keys to run, and an extension that no longer needs to read web pages. Its code is in the git history.

Its database tables were left in place rather than dropped, so no records were deleted without a decision. Wallets still scan the address range (index 5000 up) where TK payments used to land, so an operator never loses sight of that money. The operator Lightning wallet stayed: it now serves only developer payments, under its original `XP_TK_*` setting names.

## 17. Connect to Claude: approvals for the main wallet, an agent wallet for small payments

Assistants connect over MCP with an agent key. The main wallet can't be spent from the server, so payments from it become approvals the owner completes on their phone. For payments without the phone, an optional per-user agent wallet (Breez Spark, phrase encrypted on the server) spends within the key's limits and server ceilings.

**Trade-off:** the agent wallet is custodial on the server, so it's capped and disclosed. claude.ai only supports OAuth for connectors, so the sign-in page asks for the agent key rather than a Telegram login (not possible in a plain browser).
