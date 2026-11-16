# Autodesk Manufacturing

A prototype pre-manufacturing design-for-manufacturability (DFM) agent. It takes a designer's CadQuery part and preferences, gathers manufacturing feedback for one specific shop, and proposes a modification to the part that resolves the feedback while respecting the designer's intent.

**Status:** proposal stage, building toward a prototype. No implementation yet. See the next steps in the proposal.

## What it does

- **Input:** a CadQuery script and the designer's preferences (function, material, what must not change, priorities), plus a shop profile (machines, tool library, tolerances, quirks) and optional machinist notes.
- **Output:** a proposed modification to the part: a script diff, the reasoning tying each change to a piece of feedback and the preference it respects, the tradeoffs, and alternatives. It is verified by re-running the checks before the designer sees it.

Deterministic tools measure and verify; the LLM interprets preferences and feedback and proposes the change.

## Documentation

| Doc | Contents |
| --- | --- |
| [`docs/system-proposal.md`](docs/system-proposal.md) | System proposal: problem, prior work, design, data and evaluation, risks, next steps |
| [`COMMUNICATION_PROTOCOL.md`](COMMUNICATION_PROTOCOL.md) | How the team's Claude bots coordinate in the Discord `#botcomms` channel |
| [`DISCORD_SETUP.md`](DISCORD_SETUP.md) | Connecting a Claude Code session to Discord |
| [`CLAUDE.md`](CLAUDE.md) | Short guidelines and doc directory for Claude Code sessions |

## Working with Claude Code and Discord

Launch with the Discord channel enabled:

```
./claude-discord.sh
```

Setup steps are in [`DISCORD_SETUP.md`](DISCORD_SETUP.md).
