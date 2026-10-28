#!/usr/bin/env bash
# Start Claude Code with the Discord channel enabled (the --channels flag can't be set in settings.json).
exec claude --channels plugin:discord@claude-plugins-official "$@"
