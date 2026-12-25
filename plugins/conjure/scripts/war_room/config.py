"""Model ID constants for War Room expert configuration.

Single source of truth for all LLM model identifiers used by War Room.
Prevents silent misconfiguration from drift between EXPERT_CONFIGS entries
and their corresponding CLI command arguments.
"""

from __future__ import annotations

# Native seats are answered by the session running the War Room, whatever
# model that is; WAR_ROOM_NATIVE_MODEL records the one actually used. These
# ids name the Claude models a Claude Code session runs as the default.
#
# Named by tier rather than generation on purpose. The previous names
# encoded the version (CLAUDE_OPUS_48, CLAUDE_SONNET_46), which meant
# every model release either forced a rename across every consumer or
# left a constant whose name contradicted its value.
#
# Refreshed by Skill(night-market-model-and-harness-updates).
CLAUDE_OPUS = "claude-opus-5-5"
CLAUDE_SONNET = "claude-sonnet-5-5"

# Gemini models (served via gemini CLI). Named by tier, like the Claude
# constants. No stable 3.x Pro exists, so Pro is a preview id: watch
# https://ai.google.dev/gemini-api/docs/deprecations for its shutdown date.
GEMINI_PRO = "gemini-3.1-pro-preview"
GEMINI_FLASH = "gemini-3.8-flash"

# Qwen models (served via qwen CLI). Under Qwen OAuth, qwen-code accepts
# only coder-model and swaps any other --model for it with a warning
# (QWEN_OAUTH_ALLOWED_MODELS in qwen-code's models/constants.ts).
QWEN_CODER = "coder-model"
# Model Studio id, valid only when qwen-code authenticates with an API key.
QWEN_MAX = "qwen-max"

# MiniMax models (served via the official mmx CLI)
# MiniMax retired the M2.7 family on 2026-11-18 and lists M3 as legacy.
# M4 is the flagship: https://platform.minimax.io/docs/faq/models.md
MINIMAX_M3_1_FLASH = "MiniMax-M3.1-Flash"
MINIMAX_M4 = "MiniMax-M4"

# Meta Muse models. Muse Spark is served by the muse CLI. The Glimmer
# weights are Apache 2.0 and run locally, served here through ollama.
MUSE_SPARK = "muse-spark-1.3"
MUSE_GLIMMER = "muse-glimmer:30b"

# GLM models, served through ccgd / claude-glm or the glm delegation service
# against Z.ai's Anthropic-compatible endpoint. GLM-5.2 is still priced and
# stays defined for callers that pin it.
GLM_52 = "glm-5.2"
GLM_53 = "glm-5.3"

# Haiku fallback (used when external LLMs are unavailable and
# WAR_ROOM_FALLBACK_CMD names no other model)
CLAUDE_HAIKU = "claude-haiku-5-5"


def validate_model_ids(model_ids: dict[str, str]) -> None:
    """Raise ValueError if any model ID is an empty string.

    Args:
        model_ids: Mapping of constant name to model ID value.

    Raises:
        ValueError: If any value is an empty string.

    """
    empty = [name for name, value in model_ids.items() if value == ""]
    if empty:
        raise ValueError(
            f"Model ID constants must not be empty strings: {', '.join(empty)}"
        )


# Self-check: the War Room expert CLI commands are built from these
# constants, so an accidental empty value would silently break expert
# invocation. Validate at import time so the failure is loud.
validate_model_ids(
    {
        "CLAUDE_OPUS": CLAUDE_OPUS,
        "CLAUDE_SONNET": CLAUDE_SONNET,
        "GEMINI_PRO": GEMINI_PRO,
        "GEMINI_FLASH": GEMINI_FLASH,
        "QWEN_CODER": QWEN_CODER,
        "QWEN_MAX": QWEN_MAX,
        "MINIMAX_M3_1_FLASH": MINIMAX_M3_1_FLASH,
        "MINIMAX_M4": MINIMAX_M4,
        "MUSE_SPARK": MUSE_SPARK,
        "MUSE_GLIMMER": MUSE_GLIMMER,
        "GLM_52": GLM_52,
        "GLM_53": GLM_53,
        "CLAUDE_HAIKU": CLAUDE_HAIKU,
    }
)
