"""
Example plugin — demonstrates how to extend JsonSQL with custom functions
and formatters.

To create your own plugin:
  1. Create a .py file in this directory (or any directory passed via --plugins)
  2. Define a ``register(registry)`` function
  3. Use registry.add_scalar(), registry.add_aggregate(), or registry.add_formatter()
"""

from typing import Any, List


def register(registry):
    # Custom scalar: reverse a string
    registry.add_scalar("REVERSE", lambda s: s[::-1] if isinstance(s, str) else s)

    # Custom scalar: check if a value is in a comma-separated list
    registry.add_scalar(
        "CONTAINS",
        lambda haystack, needle: (
            needle in haystack if isinstance(haystack, (list, str)) else False
        ),
    )

    # Custom aggregate: collect values into a list string
    def group_concat(values: List[Any], distinct: bool = False) -> str:
        filtered = [str(v) for v in values if v is not None]
        if distinct:
            filtered = sorted(set(filtered))
        return ", ".join(filtered)

    registry.add_aggregate("GROUP_CONCAT", group_concat)
