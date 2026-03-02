import os
from typing import Optional

from sqlalchemy.orm import Query

DEFAULT_DEMO_TAG = "demo_usa_dayinlife_2026w07"


def demo_only_enabled() -> bool:
    # Default to demo-only so showcase environments stay deterministic.
    return os.getenv("DEMO_ONLY_MODE", "true").strip().lower() in {"1", "true", "yes"}


def demo_tag() -> str:
    return (os.getenv("DEMO_DATA_TAG") or DEFAULT_DEMO_TAG).strip()


def should_filter_demo(requested_demo_only: Optional[bool] = None) -> bool:
    if requested_demo_only is None:
        return demo_only_enabled()
    return requested_demo_only or demo_only_enabled()


def lead_demo_prefix() -> str:
    return f"{demo_tag()}:%"


def apply_lead_demo_filter(query: Query, lead_model, requested_demo_only: Optional[bool] = None) -> Query:
    if not should_filter_demo(requested_demo_only):
        return query
    return query.filter(lead_model.source_identifier.like(lead_demo_prefix()))
