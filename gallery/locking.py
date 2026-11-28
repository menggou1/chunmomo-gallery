"""A process lock guards shared registries/indexes; stale locks need explicit operator recovery."""
import os
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def operation_lock(state):
    root = Path(state)
    root.mkdir(parents=True, exist_ok=True)
    path = root / ".operation.lock"
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise ValueError(f"Another operation or stale lock exists: {path}; inspect the recorded PID") from None
    try:
        os.write(descriptor, str(os.getpid()).encode("ascii"))
        os.close(descriptor)
        yield
    finally:
        path.unlink(missing_ok=True)
