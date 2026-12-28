"""Finds feature modules, so adding a feature does not mean editing a shared file."""

import importlib
import importlib.util
import pkgutil
from collections.abc import Iterator
from types import ModuleType

from tms import features


def feature_modules(part: str) -> Iterator[ModuleType]:
    for info in pkgutil.iter_modules(features.__path__):
        name = f"{features.__name__}.{info.name}.{part}"
        if importlib.util.find_spec(name):
            yield importlib.import_module(name)


def import_models() -> None:
    importlib.import_module("tms.core.audit")
    for _ in feature_modules("models"):
        pass
