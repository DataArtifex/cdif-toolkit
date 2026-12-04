"""Converters from external metadata models (e.g. DDI-Codebook) into CDIF 2.0 profiles."""

from .ddicodebook import DdiCodebookCdifConverter

__all__ = ["DdiCodebookCdifConverter"]
