import asyncio
import importlib
import inspect
import os
import time


def _run_entry() -> None:
    module_name = os.getenv("BOKUKORO_ENTRY", "example")
    mod = importlib.import_module(module_name)

    for attr in ("main", "run"):
        fn = getattr(mod, attr, None)
        if callable(fn):
            if inspect.iscoroutinefunction(fn):
                asyncio.run(fn())
            else:
                fn()
            return


if __name__ == "__main__":
    _run_entry()
    if os.getenv("KEEP_ALIVE", "0") == "1":
        while True:
            time.sleep(3600)
