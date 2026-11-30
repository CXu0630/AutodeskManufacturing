"""The validator's review step (cnc-dfm-review skill) on the Anthropic Messages API, outside Claude Code.

Kept out of `cnc_dfm`, which never calls an LLM (docs/validator.md, D-59).
"""

from .agent import ReviewError, review

__all__ = ["ReviewError", "review"]
