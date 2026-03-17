"""
Plugin system for JsonSQL.

Plugins are Python modules placed in this directory (or registered via entry
points).  Each plugin module must define a ``register(registry)`` function
that receives a ``PluginRegistry`` instance.

Example plugin (plugins/my_plugin.py)::

    def register(registry):
        registry.add_scalar("MY_FUNC", lambda x: x * 2)
        registry.add_formatter("xml", my_xml_formatter)
"""

from __future__ import annotations

import importlib
import os
import pkgutil
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from jsonsql.functions import register_aggregate, register_scalar
from jsonsql.formatter import register_formatter


class PluginRegistry:
    """Facade passed to each plugin's ``register()`` function."""

    def add_scalar(self, name: str, fn: Callable) -> None:
        register_scalar(name, fn)

    def add_aggregate(self, name: str, fn: Callable) -> None:
        register_aggregate(name, fn)

    def add_formatter(self, name: str, fn: Callable) -> None:
        register_formatter(name, fn)


_registry = PluginRegistry()


def load_plugins(extra_dirs: Optional[List[str]] = None) -> None:
    """
    Auto-discover and load plugins.

    1. All modules in this ``plugins`` package directory.
    2. Any modules in ``extra_dirs``.
    """
    # Built-in plugins in this directory
    pkg_path = os.path.dirname(__file__)
    for importer, modname, ispkg in pkgutil.iter_modules([pkg_path]):
        mod = importlib.import_module(f"jsonsql.plugins.{modname}")
        if hasattr(mod, "register"):
            mod.register(_registry)

    # External directories
    for d in extra_dirs or []:
        for importer, modname, ispkg in pkgutil.iter_modules([d]):
            mod = importer.find_module(modname).load_module(modname)
            if hasattr(mod, "register"):
                mod.register(_registry)
