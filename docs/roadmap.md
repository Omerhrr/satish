# Roadmap

## Done

**The wallet**
- Self-custodial Bitcoin wallet on the device: create, restore, send, receive, speed up and cancel payments
- Lightning on the device with the Breez SDK on Spark, from the same 12 words
- Pay and get paid by @username, on Bitcoin and Lightning, with signed addresses
- Payment requests and links, group pay and bill splitting in Telegram
- Amounts in any currency, 12 languages, light and dark mode, app colours
- Telegram backup, social recovery, daily limit, safety checks, app lock
- Alerts, price alerts, savings goals, contacts, CSV history, export and leaving tools
- Telegram Mini App and browser extension

**Satish for developers**
- API keys, payment requests (sats or any currency), signed webhooks
- Lightning and Bitcoin payments, with Lightning forwarded to the developer's wallet
- Kaduna Kicks demo shop

**Connect to Claude**
- MCP connector for Claude and other assistants: prices, payment requests, payments with limits, phone approvals
- Agent wallet for small Lightning payments; OAuth sign-in for claude.ai

## Removed

Satish AI (the research assistant paid in TK credits) was removed after the hackathon to keep Satish focused on the wallet and payments. Its code is in the git history.

## Next

1. **Independent security review** of the wallet and payment code, before encouraging larger balances on mainnet.
2. **Payments that never pass through Satish, even briefly.** Let developers receive Lightning payments straight to their own wallet while still getting instant webhooks.
3. **Our own Esplora server** so wallet lookups don't depend on a third party, for privacy.
4. **Native-speaker review** of the Hausa, Yoruba, Igbo and Pidgin text.
5. **More for developers:** client libraries (JavaScript, Python, PHP), WooCommerce and Shopify plugins, refunds, and payment links without code.
6. **Bring other wallets in:** import from other apps' recovery phrases (other address types and paths), and watch-only wallets.
7. **Automated checks on GitHub** for every pull request.
8. **Contributors** through the Btrust Builders community, with good first issues in the wallet, the developer API and translations.
