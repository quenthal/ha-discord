# Discord for Home Assistant — non-blocking attachments

The official Home Assistant Discord integration, extracted from **Core 2026.12.0** and packaged for installation through **HACS custom repositories**. This is an independent, patched distribution, not an official Home Assistant release or a HACS default-list entry.

## What this fixes

The built-in integration passes local file paths to `nextcord.File()`, which opens files synchronously on Home Assistant's event loop. This produces the `Detected blocking call to open` warning.

This version validates, opens, reads and closes local attachments in Home Assistant's executor. Discord receives in-memory buffers. Each destination receives a fresh buffer, and buffers and the Discord client are closed even when sending fails. Existing path and URL allowlist checks remain in place. Local attachments are held in memory for the duration of the notification; large attachments require corresponding RAM.

## Install with HACS

Requires **Home Assistant Core 2026.11.0 or newer**. The source baseline is 2026.12.0; later Core releases may require updates to this custom integration.

1. Open HACS → menu → **Custom repositories**.
2. Add `https://github.com/quenthal/ha-discord` with type **Integration**.
3. Download **Discord (non-blocking attachments)**.
4. Restart Home Assistant.

[Open this repository in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=quenthal&repository=ha-discord&category=integration)

### Existing Discord setup

The integration deliberately keeps the domain `discord`. The files in `custom_components/discord` override the built-in integration after a restart. Keep your existing Discord config entry and existing `notify` actions; do not remove and recreate them. Home Assistant will report that a custom integration is in use, which is expected.

If Discord has not been configured yet, use **Settings → Devices & services → Add integration → Discord** and enter your bot token. See the [official Discord setup instructions](https://www.home-assistant.io/integrations/discord/).

Do not put bot tokens in this repository or GitHub issues.

### Notify entities

As in Core 2026.11 and later, you can add channels, users or DMs as targets under the Discord entry (**Add target**). Each target becomes a notify entity for `notify.send_message`. These entities send text only; use the legacy notify action for attachments and embeds. The attachment fix applies to the legacy action.

## Verify the fix

Send a notification using your existing notify action, changing the example action, target and path below to your own values:

```yaml
action: notify.your_discord_bot
data:
  message: "Discord attachment test"
  target:
    - "YOUR_CHANNEL_ID"
  data:
    images:
      - /config/www/test.png
```

The path must be permitted by Home Assistant's `allowlist_external_dirs`. URL attachments must satisfy `allowlist_external_urls`. Check that the attachment arrives and that the previous blocking `open` warning no longer appears. Also test multiple recipients if you use them.

## Return to the built-in integration

Remove this integration's downloaded files through HACS (or remove only `/config/custom_components/discord`), then restart Home Assistant. Preserve the Discord config entry. The built-in integration will load again.

## Development and validation

Use Python 3.14:

```sh
python -m pip install -r requirements-test.txt
python -m pytest -q
python -m ruff check .
python -m compileall -q custom_components
```

Regression tests use real `nextcord==3.1.0` with minimal Home Assistant interface doubles. They check executor-only disk I/O, fresh buffers for multiple recipients, missing/disallowed/unreadable files, empty files, and cleanup on failures. They do not start a complete Home Assistant instance or contact Discord. A real notification test on your installation is still required.

## Source and license

Derived from [home-assistant/core, tag 2026.12.0](https://github.com/home-assistant/core/tree/2026.12.0/homeassistant/components/discord), commit `7574142344f54a1d052918c7ecb7c5172f2a7dcb`. Only the Discord integration was copied, not all of Home Assistant Core. The upstream maintainer listed in that source was `@tkdrob`; this extracted distribution is maintained separately by `@quenthal`.

See [NOTICE.md](NOTICE.md) for the changes and [LICENSE.md](LICENSE.md) for the upstream Apache 2.0 license.
