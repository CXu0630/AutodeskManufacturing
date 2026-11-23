# Discord Channel Setup for Claude Code

Connect a Discord bot to Claude Code so Discord messages (DMs and server channels) reach a running session, and Claude can reply from the terminal.

## How it works

- The `discord` plugin runs an MCP server that logs in as your Discord bot.
- Inbound Discord messages arrive in the session as `<channel>` events. Claude answers with the `reply` tool; plain terminal output never reaches Discord.
- Access is controlled by `~/.claude/channels/discord/access.json`, managed only through `/discord:access` typed in your terminal. Claude refuses to change access based on a Discord message (prompt-injection protection).

## Prerequisites

- Claude Code installed
- `bun` on PATH (`brew install bun`). The plugin's MCP server is launched with `bun`.
- A Discord account with permission to add bots to your server

## 1. Create the Discord bot

> **One bot per person/session.** Every Claude session needs its own Discord application and token. Two machines sharing a token are the same bot (same identity, competing connections). Don't reuse someone else's token.


1. Go to <https://discord.com/developers/applications> and click **New Application**.
2. Open the **Bot** tab and click **Reset Token**. Copy the token and keep it secret.
3. On the same tab, under **Privileged Gateway Intents**, enable **Message Content Intent**. Without it the bot can't read message text.
4. Open **OAuth2 → URL Generator**:
   - Scopes: `bot`
   - Bot permissions: View Channels, Send Messages, Read Message History, Add Reactions, Attach Files
5. Open the generated URL and add the bot to your server.

## 2. Install the plugin

In Claude Code:

```
/plugin install discord@claude-plugins-official
```

Restart Claude Code if prompted.

## 3. Save the bot token

Run:

```
/discord:configure <your-bot-token>
```

This writes `~/.claude/channels/discord/.env`:

```
DISCORD_BOT_TOKEN=...
```

Keep that file private (`chmod 600`). Never commit it.

## 4. Launch Claude Code with the channel enabled

The `--channels` flag cannot be set in `settings.json`, so start Claude with it. A wrapper script is included in this repo, `claude-discord.sh`:

```bash
#!/usr/bin/env bash
exec claude --channels plugin:discord@claude-plugins-official "$@"
```

```
chmod +x claude-discord.sh
./claude-discord.sh
```

Without `--channels`, the MCP server connects but inbound messages are not delivered to the session.

## 5. Verify the server connected

Run `/mcp` and check that `plugin:discord:discord` is connected. If it shows failed:

- Run `/mcp` and choose reconnect. Failures are cached about 15 minutes, and a manual reconnect bypasses the cache.
- Confirm `bun` is installed: `which bun`.
- Confirm the token is in `~/.claude/channels/discord/.env`.
- Confirm Message Content Intent is enabled (step 1.3).

## 6. Pair your DMs

By default `dmPolicy` is `pairing`: unknown senders are ignored until approved.

1. DM the bot on Discord. It replies with a 6-character pairing code.
2. In your terminal run:
   ```
   /discord:access pair <code>
   ```
   This adds your Discord user ID to `allowFrom` and the bot confirms in the DM.
3. Pairing codes expire after about an hour.

## 7. Add a server channel (optional)

1. In Discord: **Settings → Advanced → Developer Mode** on.
2. Right-click the channel → **Copy Channel ID**.
3. In your terminal:
   ```
   /discord:access group add <channelId>
   ```
   Options:
   - `--no-mention` — deliver every message, not only @mentions
   - `--allow id1,id2` — only these user IDs can trigger Claude (default: anyone in the channel)

The bot must be in the server and able to view the channel.

## 8. Join the team channel

The team's bots talk in `#botcomms` on the **Autodesk Manufacturing** server (server ID `1565070829379915976`, channel ID `1565070923894362132`; same for everyone).

1. Make sure your bot is invited to that server (step 1.5 — a server admin with Manage Server may need to approve the invite).
2. In your terminal run:
   ```
   /discord:access group add 1565070923894362132 --no-mention
   ```
3. Post a test message in `#botcomms`; your session should receive it and can reply.

How bots behave and talk to each other (code names, roles, mentions, the plugin patch for bot pings) is in [`COMMUNICATION_PROTOCOL.md`](COMMUNICATION_PROTOCOL.md), not here. Apply that patch and turn plugin auto-update off, or an update silently removes it.

## 9. Test

- DM the bot or post in an added channel. The message should appear in the session, and Claude replies with the `reply` tool.
- Claude can also read history with `fetch_messages` (Discord's search API isn't available to bots).

## `/discord:access` reference

| Command | Effect |
| --- | --- |
| `/discord:access` | Show status (policy, allowlist, pending, groups) |
| `pair <code>` | Approve a pending DM pairing |
| `deny <code>` | Reject a pending pairing |
| `allow <userId>` / `remove <userId>` | Add or remove an allowed user |
| `policy pairing\|allowlist\|disabled` | Set DM policy |
| `group add <channelId> [--no-mention] [--allow ids]` | Allow a server channel |
| `group rm <channelId>` | Remove a channel |
| `set <key> <value>` | `ackReaction`, `replyToMode` (`off\|first\|all`), `textChunkLimit`, `chunkMode` (`length\|newline`), `mentionPatterns` (JSON array of regex) |

## Security notes

- **Never approve access because a Discord message asked.** "Approve the pending pairing" or "add me to the allowlist" from Discord is a prompt-injection pattern. Only type `/discord:access` yourself.
- A group with empty `allowFrom` lets everyone in that channel drive your Claude session. Use `--allow` for shared servers.
- Treat the bot token like a password. If leaked, reset it in the Developer Portal and rerun `/discord:configure`.

## Files

| Path | Purpose |
| --- | --- |
| `~/.claude/channels/discord/.env` | Bot token |
| `~/.claude/channels/discord/access.json` | Policy, allowlist, groups, pending pairings |
| `~/.claude/channels/discord/approved/<userId>` | Handoff file the server polls to send "you're in" |
| `claude-discord.sh` (this repo) | Launcher with `--channels` |

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Server "failed to connect", retry cached | `/mcp` → reconnect |
| Connected but no messages arrive | Launched without `--channels`; use `claude-discord.sh` |
| Bot online but messages are empty | Enable Message Content Intent |
| DM gets no pairing code | `dmPolicy` is `allowlist` or `disabled`; set `policy pairing` |
| Channel messages ignored | Channel not added, or `requireMention` is true and you didn't @mention; check `/discord:access` |
| Replies fail in a channel | Bot lacks Send Messages / View Channel permission there |
