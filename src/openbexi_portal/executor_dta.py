"""Read-only import binding for libSPELL_DTA_v3 inside the diagnostic worker.

The worker image contains both the sanitized standalone Executor and a separate
assigned-host build. Import the extension from the running Executor's library.
Loading both copies would duplicate static native state and double-free it.
"""

import copyreg
import importlib.util
from pathlib import Path
import sys

from spell_native import launcher

launcher.validate()
library = (launcher.ROOT / "bin" / "libspell_executor313.so").resolve(strict=True)
maps = Path("/proc/self/maps").read_text(encoding="utf-8")
loaded = {
    Path(line.split()[-1])
    for line in maps.splitlines()
    if "libspell_executor313.so" in line
}
if __name__ != "libSPELL_DTA_v3" or loaded != {library} or "libasan.so" not in maps:
    raise ImportError("Expected one matching sanitized native Executor")
spec = importlib.util.spec_from_file_location(__name__, library)
extension = importlib.util.module_from_spec(spec)
spec.loader.exec_module(extension)
sys.modules[__name__] = extension


def register_runtime():
    # "from spell.lang.functions import *" exports the live driver registry.
    # Preserve that alias by reference to this Executor's initialized services.
    # Locks, sockets and the previous process's driver must never be serialized.
    from spell.lib.registry import REGISTRY, RegistryClass

    def reduce_registry(value):
        if value is not REGISTRY:
            raise TypeError("Cannot restore a private service registry")
        return RegistryClass.instance, ()

    copyreg.pickle(RegistryClass, reduce_registry)


register_runtime()

# Embedded CPython ignores PYTHONPATH. Keep adapter code outside procpath so
# native line tracing stops at the procedure's call site.
sys.path.append("/tmp/slot-library")
if Path("/tmp/slot-library/_slot_rpc_recovery.py").is_file():
    from _slot_rpc_recovery import register

    register()
