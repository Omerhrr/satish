# Satish browser extension

The same Satish app as the Telegram Mini App, packaged for Chrome, Edge and
Brave (Manifest V3, opens in the side panel).

## Build

```
SATISH_API=https://satish.rogan.live SATISH_BOT=YourBotUsername bun run build:extension
```

Output: `apps/extension/dist/` and `apps/extension/satish-extension.zip`.

## Try it

1. Unzip `satish-extension.zip` into a folder (Chrome can't load a .zip directly).
2. Open `chrome://extensions`, turn on Developer mode, click **Load unpacked** and pick that folder.
3. Click the Satish icon. It shows a code; send `/link CODE` to the bot.

## What it does

- The wallet (Bitcoin + Lightning), with the same account and @username as
  on Telegram. The wallet stays on each device: restore it with your 12 words.
- Right-click a `lightning:` or `bitcoin:` link, or a selected invoice or
  address: "Pay with Satish".

## Permissions

`sidePanel`, `contextMenus`, `storage` and the Satish API. No content
scripts, and the extension never reads the pages you visit.
