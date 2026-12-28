"""Domain-neutral storage, locking, and configuration for agent skills."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

REPO = Path(__file__).resolve().parents[1]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"Timestamp must include a timezone: {value}")
    return parsed.astimezone(timezone.utc)


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def safe_id(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value or ""):
        raise ValueError("Identifier must contain 1-128 letters, digits, dots, underscores, or hyphens.")
    return value


def project_name() -> str:
    git = REPO / ".git"
    try:
        if git.is_file():
            git_dir = Path(git.read_text(encoding="utf-8").strip().split(":", 1)[1].strip())
            if not git_dir.is_absolute():
                git_dir = (REPO / git_dir).resolve()
            common = git_dir / "commondir"
            git = (git_dir / common.read_text().strip()).resolve() if common.is_file() else git_dir
        config = (git / "config").read_text(encoding="utf-8")
        section = re.search(r'\[remote "origin"\]([^\[]*)', config)
        if section:
            match = re.search(r"^\s*url\s*=\s*(.+)$", section.group(1), re.M)
            if match:
                url = match.group(1).strip()
                url = re.sub(r"^[a-z]+://(?:[^/@]+@)?", "", url, flags=re.I)
                url = re.sub(r"^[^/@]+@", "", url)
                url = re.sub(r"\.git$", "", url).rstrip("/")
                name = re.sub(r"[^A-Za-z0-9_.-]+", "-", url).strip("-.")
                if name:
                    return name[:128]
    except (OSError, IndexError):
        pass
    return REPO.name


def storage_location() -> tuple[Path, bool]:
    explicit = os.environ.get("AGENT_STATE_DIR", "").strip()
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_absolute():
            raise ValueError("AGENT_STATE_DIR must be an absolute path.")
        return path, True
    user_store = Path("/cursor/stores/user")
    if user_store.is_dir() and os.access(user_store, os.W_OK):
        return user_store / "agent-state" / project_name(), True
    return REPO / ".agent-state", False


def state_root() -> Path:
    return storage_location()[0]


def atomic_write(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        with contextlib.suppress(OSError):
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)


def write_json(path: Path, value: Any) -> None:
    atomic_write(path, json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def read_json(path: Path) -> Any:
    with Path(path).open(encoding="utf-8-sig") as handle:
        return json.load(handle)


def ensure_writable(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=".write-check-", dir=path.parent)
    os.close(fd)
    os.unlink(temporary)


@contextlib.contextmanager
def file_lock(path: Path, timeout: float = 120.0) -> Iterator[None]:
    """Hold an OS lock released automatically when the process exits."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    acquired = False
    try:
        deadline = time.monotonic() + timeout
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except (BlockingIOError, PermissionError):
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Timed out waiting for lock: {path.name}") from None
                time.sleep(0.1)
            except OSError as exc:
                if os.name == "nt" and exc.errno in (13, 36):
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"Timed out waiting for lock: {path.name}") from None
                    time.sleep(0.1)
                    continue
                raise
        yield
    finally:
        if acquired:
            with contextlib.suppress(OSError):
                if os.name == "nt":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def parse_dotenv(path: Path) -> dict[str, str]:
    """Parse UTF-8 dotenv files without executing or expanding their contents."""
    path = Path(path)
    if not path.is_file():
        return {}
    data: dict[str, str] = {}
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            raise ValueError(f"Invalid configuration syntax in {path.name}, line {number}.")
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            raise ValueError(f"Invalid configuration key in {path.name}, line {number}.")
        if value.startswith(("'", '"')):
            quote = value[0]
            chars: list[str] = []
            index = 1
            closed = False
            while index < len(value):
                char = value[index]
                if quote == '"' and char == "\\" and index + 1 < len(value):
                    following = value[index + 1]
                    if following in ('"', "\\"):
                        chars.append(following)
                        index += 2
                        continue
                    if following in ("n", "r", "t"):
                        chars.append({"n": "\n", "r": "\r", "t": "\t"}[following])
                        index += 2
                        continue
                if char == quote:
                    closed = True
                    index += 1
                    break
                chars.append(char)
                index += 1
            remainder = value[index:].strip()
            if not closed or (remainder and not remainder.startswith("#")):
                raise ValueError(f"Invalid quoted value in {path.name}, line {number}.")
            value = "".join(chars)
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].rstrip()
        data[key] = value
    return data


def update_dotenv(path: Path, updates: dict[str, str]) -> None:
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.is_file() else []
    seen: set[str] = set()
    output: list[str] = []

    def encode(key: str, value: str) -> str:
        value = str(value)
        if "\n" in value or "\r" in value:
            raise ValueError(f"Configuration value for {key} must be a single line.")
        if value and (re.search(r"\s|#", value) or value[0] in "'\""):
            value = '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
        return f"{key}={value}"

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("export "):
            stripped = stripped[7:].lstrip()
        key = stripped.partition("=")[0].strip()
        if stripped and not stripped.startswith("#") and "=" in stripped and key in updates:
            if key not in seen:
                output.append(encode(key, updates[key]))
                seen.add(key)
            continue
        output.append(line)
    for key, value in updates.items():
        if key not in seen:
            output.append(encode(key, updates[key]))
    atomic_write(path, "\n".join(output) + "\n")
