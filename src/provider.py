"""Compatibility wrapper for the repository-level NVIDIA provider module."""

from provider import NIMRateLimitError, NIMAPIError, NIMProvider, call_nim

__all__ = ["NIMRateLimitError", "NIMAPIError", "NIMProvider", "call_nim"]
