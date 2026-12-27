import importlib
import pkgutil

import studio.domain


def test_everything_the_modules_define_is_exported() -> None:
    """Code outside the package imports from `studio.domain` only. `contract` is a command, not vocabulary."""
    missing = [
        f"{module.name}.{name}"
        for module in pkgutil.iter_modules(studio.domain.__path__)
        if module.name != "contract"
        for name, value in vars(importlib.import_module(f"studio.domain.{module.name}")).items()
        if getattr(value, "__module__", None) == f"studio.domain.{module.name}"
        and not name.startswith("_")
        and name not in studio.domain.__all__
    ]
    assert missing == []
