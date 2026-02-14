property_search_tool = None

try:
    from .tools import property_search_tool  # type: ignore
except Exception:
    # Keep agents package importable in lightweight contexts (e.g. email monitor)
    # where vector/RAG dependencies may not be installed.
    property_search_tool = None

__all__ = ["property_search_tool"]
