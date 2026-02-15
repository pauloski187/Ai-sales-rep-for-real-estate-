"""Pydantic schemas package.

Keep this module import-safe: avoid importing optional/placeholder schema files
at package import time, because that can crash app startup during deployment.

Import schemas directly from their modules, e.g.:
- `from backend.schemas.profile import ProfileResponse`
"""

__all__ = []
