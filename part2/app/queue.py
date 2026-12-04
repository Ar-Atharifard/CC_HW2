"""Queue stored as one UTF-8 name per line."""

import fcntl
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


def validate(name: str) -> str:
    if not isinstance(name, str) or name.splitlines() != [name]:
        raise ValueError("invalid name")
    name = name.strip()
    if not 1 <= len(name) <= 40:
        raise ValueError("invalid name")
    name.encode("utf-8")
    return name


def _read(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []


@contextmanager
def _locked(path: Path):
    # Replacing queue.txt changes its inode, so every worker locks a separate,
    # stable file. A fresh descriptor also serializes threads.
    with path.with_name(path.name + ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def join(path: str | Path, name: str) -> int:
    """Append a validated name and return the new queue length."""
    name = validate(name)
    path = Path(path)
    with _locked(path), path.open("a+", encoding="utf-8") as file:
        file.seek(0)
        contents = file.read()
        if contents and not contents.endswith("\n"):
            file.write("\n")
        file.write(name + "\n")
        return len(contents.splitlines()) + 1


def take(path: str | Path) -> str:
    """Remove and return the oldest name."""
    path = Path(path)
    if not path.parent.is_dir():
        raise LookupError("empty")
    with _locked(path):
        names = _read(path)
        if not names:
            raise LookupError("empty")
        temp_path = None
        try:
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, delete=False
            ) as file:
                temp_path = Path(file.name)
                file.writelines(name + "\n" for name in names[1:])
            os.replace(temp_path, path)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
        return names[0]
