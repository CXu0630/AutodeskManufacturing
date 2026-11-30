"""The validator's review step (cnc-dfm-review skill) on an LLM API, outside Claude Code: OpenAI or Claude.

Kept out of `cnc_dfm`, which never calls an LLM (docs/validator.md, D-59).
"""

from .agent import PROVIDERS, ReviewError, review

__all__ = ["PROVIDERS", "ReviewError", "review"]
