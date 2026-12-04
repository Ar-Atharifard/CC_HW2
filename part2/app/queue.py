"""Queue stored as one UTF-8 name per line."""

from pathlib import Path


def validate(name: str) -> str:
    if not isinstance(name, str) or name.splitlines() != [name]:
        raise ValueError("invalid name")
    name = name.strip()
    if not 1 <= len(name) <= 40:
        raise ValueError("invalid name")
    return name


def _read(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []


def join(path: str | Path, name: str) -> int:
    """Append a validated name and return the new queue length."""
    name = validate(name)
    path = Path(path)
    names = _read(path)
    with path.open("a", encoding="utf-8") as file:
        file.write(name + "\n")
    return len(names) + 1


def take(path: str | Path) -> str:
    """Remove and return the oldest name."""
    path = Path(path)
    names = _read(path)
    if not names:
        raise LookupError("empty")
    path.write_text("".join(name + "\n" for name in names[1:]), encoding="utf-8")
    return names[0]
