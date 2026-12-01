"""GTK3 adapter. Importing this package does not initialize GTK."""

from __future__ import annotations

__all__ = [
    "PageHeaderBox",
    "empty_state",
    "info_row",
    "inline_banner",
    "page_header",
    "resolve_symbolic_icon",
    "set_status_label",
    "status_label",
]


def __getattr__(name: str):
    if name in __all__:
        from . import components
        return getattr(components, name)
    raise AttributeError(name)

