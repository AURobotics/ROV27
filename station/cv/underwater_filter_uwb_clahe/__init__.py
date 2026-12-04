"""Underwater image compensation and adaptive-contrast filter."""

from .filter_uwb_clahe import (
    UnderwaterClaheConfig,
    UnderwaterClaheFilter,
    filter_uwb_clahe,
)

__all__ = ["UnderwaterClaheConfig", "UnderwaterClaheFilter", "filter_uwb_clahe"]
