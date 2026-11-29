"""Designer agent: reads the validator's generator brief and proposes a modification to the CadQuery model.

Pipeline (one iteration): brief -> work list -> proposer (LLM) -> guard (deterministic) -> next ValidationRequest.
The validator then re-checks the new request; the loop and its stop conditions live in .claude/commands/dfm-validate.md.
"""
