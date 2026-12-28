"""Credential loading and durable storage for rotating authorization tokens."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shared.storage import (
    digest,
    ensure_writable,
    file_lock,
    parse_dotenv,
    read_json,
    state_root,
    update_dotenv,
    write_json,
)


@dataclass(frozen=True)
class CredentialConfig:
    name: str
    prefix: str
    env_file: Path
    fields: tuple[str, ...]
    json_file: Path | None = None
    json_mapping: tuple[tuple[str, str], ...] = ()

    def key(self, suffix: str) -> str:
        return f"{self.prefix}_{suffix}"

    @property
    def token_keys(self) -> tuple[str, str, str]:
        return (
            self.key("ACCESS_TOKEN"),
            self.key("REFRESH_TOKEN"),
            self.key("TOKEN_EXPIRES_AT"),
        )

    @property
    def token_file(self) -> Path:
        return state_root() / "credentials" / f"{self.name}.json"

    def lock(self):
        return file_lock(state_root() / "locks" / f"credentials-{self.name}.lock")


def _fingerprint(value: str) -> str:
    return digest(value)


def local_sources(config: CredentialConfig) -> list[tuple[Path, str, dict[str, str]]]:
    sources: list[tuple[Path, str, dict[str, str]]] = []
    if config.env_file.is_file():
        sources.append((config.env_file, "env", parse_dotenv(config.env_file)))
    if config.json_file and config.json_file.is_file():
        raw = read_json(config.json_file)
        if not isinstance(raw, dict):
            raise ValueError(f"{config.json_file.name} must contain a JSON object.")
        values = {
            env: "" if raw.get(key) is None else str(raw.get(key))
            for key, env in config.json_mapping
        }
        sources.append((config.json_file, "json", values))
    return sources


def base_credentials(config: CredentialConfig) -> dict[str, str]:
    """Merge nonempty fields; local files take precedence over the environment."""
    keys = [config.key(field) for field in config.fields]
    result = {key: os.environ.get(key, "") for key in keys}
    token_keys = config.token_keys
    sources = local_sources(config)

    # Tokens form one authorization grant. Take the whole grant from one source.
    grant: dict[str, str] = {}
    for source in [result] + [values for _, _, values in reversed(sources)]:
        if source.get(token_keys[0]) or source.get(token_keys[1]):
            grant = {key: source.get(key, "") for key in token_keys}
    for _, _, values in reversed(sources):
        for key in keys:
            if values.get(key):
                result[key] = values[key]
    for key in token_keys:
        result[key] = grant.get(key, "")
    return result


def load(config: CredentialConfig) -> tuple[dict[str, str], Path, str]:
    base = base_credentials(config)
    sources = local_sources(config)
    source, kind = (sources[0][0], sources[0][1]) if sources else (config.token_file, "state")
    access, refresh, _ = config.token_keys
    if config.token_file.is_file():
        saved = read_json(config.token_file)
        tokens = saved["tokens"]
        known = set(saved.get("known", []))
        current = base.get(refresh) or base.get(access)
        if not current or _fingerprint(current) in known:
            for key in config.token_keys:
                base[key] = tokens.get(key, "")
    return base, source, kind


def prepare(config: CredentialConfig) -> None:
    ensure_writable(config.token_file)
    for path, _, _ in local_sources(config)[:1]:
        ensure_writable(path)


def save(config: CredentialConfig, updates: dict[str, str], *, replace_grant: bool = False) -> None:
    """Save tokens durably. The caller must hold config.lock()."""
    base = base_credentials(config)
    current, _, _ = load(config)
    access, refresh, _ = config.token_keys
    tokens = {key: current.get(key, "") for key in config.token_keys}
    for key in config.token_keys:
        if key in updates:
            tokens[key] = str(updates[key])

    known: list[str] = []
    if config.token_file.is_file():
        known = list(read_json(config.token_file).get("known", []))
    for values in (base, current, tokens):
        for key in (access, refresh):
            if values.get(key):
                fingerprint = _fingerprint(values[key])
                if fingerprint not in known:
                    known.append(fingerprint)

    # The central record is authoritative if mirroring to an adapter file fails.
    # Retain every seed fingerprint so an unchanged environment cannot restore an old grant.
    write_json(config.token_file, {"tokens": tokens, "known": known})

    extra = {key: str(value) for key, value in updates.items() if key not in config.token_keys}
    sources = local_sources(config)
    if sources:
        path, kind, _ = sources[0]
        mirror = {**tokens, **extra}
        if kind == "env":
            update_dotenv(path, mirror)
        else:
            raw: dict[str, Any] = read_json(path)
            reverse = {env: key for key, env in config.json_mapping}
            for key, value in mirror.items():
                raw[reverse[key]] = value
            write_json(path, raw)
    elif extra:
        # Non-token account identifiers discovered during authorization.
        write_json(state_root() / "credentials" / f"{config.name}-account.json", extra)


def load_account(config: CredentialConfig, values: dict[str, str]) -> dict[str, str]:
    path = state_root() / "credentials" / f"{config.name}-account.json"
    if path.is_file():
        # Account identifiers discovered during authorization belong to that grant.
        for key, value in read_json(path).items():
            if value:
                values[key] = value
    return values


def add_repo_to_path(file: str) -> None:
    root = str(Path(file).resolve().parents[2])
    if root not in sys.path:
        sys.path.insert(0, root)
