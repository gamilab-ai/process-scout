#!/usr/bin/env python3
"""Podpisana instalacja i aktualizacja skilla Czujka firmy od AI Biznes Lab.

Pochodna instalatora AI Biznes Lab - Next Level (`skill/nextlevel_secure_installer.py`):
ten sam przypięty klucz wydawcy, ta sama weryfikacja podpisu manifestu i SHA256 każdego
pliku, ta sama atomowa podmiana katalogu z kopią poprzedniej wersji. Różnice: produkt
`czujka-skill` i kanał Czujki (manifest Next Level jest odrzucany i odwrotnie), minimum
wersji 0.1.0 i sekwencji 1000, katalog `skills/czujka`, kopie w `.czujka-backups`, pliki
wymagane: SKILL.md, ten instalator i pomocnik logowania `czujka_dostep.py`. Bez instalacji
kanonu i skilli towarzyszących. Instalator nie czyta folderu firmy i zapisuje wyłącznie
globalny katalog skilla Czujki, dopiero po zgodzie na dokładny plan.

Funkcje oznaczone w testach jako wspólne są kopią bajt w bajt z instalatora Next Level
(`backend/tests/test_czujka_secure_installer.py`, test zgodności).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import unicodedata
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse


SCHEMA_VERSION = 1
SKILL_PRODUCT = "czujka-skill"
SKILL_NAME = "czujka"
PINNED_KEY_ID = "rsa-sha256:5a9862ce964b9df93b4a403076087407"
PINNED_RSA_MODULUS_HEX = (
    "b1ba4e9d7d831921673b39a2729a4318b8f6989cded0fa008847b5dae9f6ffe"
    "4911b2fc6c0d42ca7da4f6fa14732a81a91019e2e9f17f0a1717ec3269edf9588"
    "c1b89c4e506c0e5f57a2556fd21300c5ce5b729c54763c4af65ecc91ad1229e86"
    "f2e23937fb55bad5aeac792b021ebaf25361d271741c3a3d43d1230017e39711d"
    "051c0173aac9ff7f4b7280e2a9ad97ad3a065a87e24201ad3920c4ea0d26a38b"
    "765bf822385a8b51b5a7eededdb4074a06929a1ace2d1161a17ef5d09bc5faafd"
    "0270c5bd255e29bc53764fa7b1785ef3189fdd6fb361d51b60829234f779d8c09"
    "f3999199275e16fa9c4426d3f3657e9e3ec94a798451f118b64a665606247ed6e"
    "a246dd15e4b0fc21abfd10b6f347674a971b2ecf9c4409f15d1274ce6a49bc46"
    "f549402bfc7ca0dd781bf2568782c6bf996c140efe2cba18c12fc1e6ff0b43494"
    "95b5adc908ffddb6ce73be5aa18421906c2a499b909b9c97af52510bc1f0cb2f"
    "442e8ed9e09cdb4ebecffceebf73b943149d11273ee404b91bfa0c66cb"
)
PINNED_RSA_EXPONENT = 65537
RSA_SHA256_DIGEST_INFO_PREFIX = bytes.fromhex(
    "3031300d060960864801650304020105000420"
)

CHANNEL_BASE_URL = "https://www.aibizneslab.pl/skill/releases/czujka/stable"
MINIMUM_RELEASE_VERSION = "0.1.0"
MINIMUM_SEQUENCE = 1000
SKILL_STATE_NAME = "release_state.json"
BACKUP_DIR_NAME = ".czujka-backups"
MANIFEST_NAME = "release_manifest.json"
SIGNATURE_NAME = "release_manifest.sig"
MAX_DOWNLOAD_BYTES = 5 * 1024 * 1024
MAX_RELEASE_BYTES = 8 * 1024 * 1024
MAX_RELEASE_FILES = 64
REQUIRED_FILES = (
    Path("SKILL.md"),
    Path("czujka_secure_installer.py"),
    Path("czujka_dostep.py"),
)

SKILL_MANIFEST_FIELDS = {
    "schema_version",
    "product",
    "release_id",
    "version",
    "sequence",
    "channel",
    "key_id",
    "artifact_base_url",
    "scope",
    "revoked_release_ids",
    "files",
}
SKILL_FILE_FIELDS = {"path", "bytes", "sha256"}


REPARSE_POINT_ATTRIBUTE = 0x400


PLUGIN_MODE_STATUS = "AKTUALIZACJA_WYLACZONA_TRYB_WTYCZKI"
PLUGIN_MODE_ENV_FLAGS = ("CZUJKA_PLUGIN_MODE",)
PLUGIN_MODE_ENV_ROOTS = ("CLAUDE_PLUGIN_ROOT", "OPENAI_PLUGIN_ROOT")


STAGE_DIR_ATTEMPTS = 64


INSTALL_LOCALE_FILENAME = "czujka-locale.json"
GAMILAB_BRANDS = frozenset({"gamilab", "gamilab.ai", "process-scout", "process_scout"})
PL_BRANDS = frozenset({"aibl", "aibizneslab", "czujka"})
EN_LANGS = frozenset({"en", "en-us", "en-gb"})
PL_LANGS = frozenset({"pl", "pl-pl"})


# >>> skill-family:instalator_rdzen
class SecureInstallError(RuntimeError):
    pass


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def canonical_json(value) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def parse_version(value):
    if not isinstance(value, str) or re.fullmatch(r"\d+\.\d+\.\d+", value) is None:
        raise SecureInstallError("Wersja nie jest zgodna z SemVer")
    return tuple(int(part) for part in value.split("."))


def safe_relative(value, label="pliku"):
    if (
        not isinstance(value, str)
        or not value
        or value.strip() != value
        or "\\" in value
        or ":" in value
        or any(character in '<>"|?*' for character in value)
        or any(ord(character) < 32 for character in value)
    ):
        raise SecureInstallError(f"Niepoprawna ścieżka {label}")
    candidate = PurePosixPath(value)
    if (
        candidate.is_absolute()
        or candidate.as_posix() != value
        or ".." in candidate.parts
        or "." in candidate.parts
    ):
        raise SecureInstallError(f"Niebezpieczna ścieżka {label}")
    devices = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{number}" for number in range(1, 10)),
        *(f"LPT{number}" for number in range(1, 10)),
    }
    for part in candidate.parts:
        if part.rstrip(" .") != part or part.split(".", 1)[0].upper() in devices:
            raise SecureInstallError(f"Ścieżka {label} jest niebezpieczna w Windows")
    return Path(*candidate.parts)


def validate_https_url(value, label, expected_hostname=None, expected_version=None):
    if not isinstance(value, str) or not value or value.strip() != value:
        raise SecureInstallError(f"Adres {label} jest niepoprawny")
    parsed = urlparse(value)
    try:
        port = parsed.port
    except ValueError as exc:
        raise SecureInstallError(f"Adres {label} ma niepoprawny port") from exc
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
        or parsed.params
        or parsed.query
        or parsed.fragment
    ):
        raise SecureInstallError(f"Adres {label} nie używa dozwolonego HTTPS")
    hostname = parsed.hostname.casefold()
    if expected_hostname and hostname != expected_hostname.casefold():
        raise SecureInstallError(f"Adres {label} wskazuje inną domenę")
    if expected_version and PurePosixPath(parsed.path.rstrip("/")).name != expected_version:
        raise SecureInstallError(f"Adres {label} nie jest przypięty do wersji")
    return hostname, port or 443


def _is_reparse_point(path):
    try:
        stats = os.lstat(path)
    except OSError:
        return False
    attrs = int(getattr(stats, "st_file_attributes", 0) or 0)
    return bool(attrs & REPARSE_POINT_ATTRIBUTE)


def _raise_if_linked(path):
    if path.is_symlink() or _is_reparse_point(path):
        raise SecureInstallError(f"Ścieżka zawiera symlink albo punkt ponownego przetwarzania: {path}")


def reject_symlink_components(path, base):
    absolute = path.absolute()
    root = base.absolute()
    try:
        relative = absolute.relative_to(root)
    except ValueError as exc:
        raise SecureInstallError("Ścieżka wyszła poza dozwolony katalog") from exc
    cursor = root
    _raise_if_linked(cursor)
    for part in relative.parts:
        if part in ("", ".", os.sep):
            continue
        cursor = cursor / part
        if cursor.exists() or cursor.is_symlink():
            _raise_if_linked(cursor)


def verify_rsa_signature(payload, signature):
    try:
        modulus = int(PINNED_RSA_MODULUS_HEX, 16)
        exponent = int(PINNED_RSA_EXPONENT)
    except (TypeError, ValueError) as exc:
        raise SecureInstallError("Przypięty klucz wydawcy jest niepoprawny") from exc
    if modulus.bit_length() < 3072 or exponent != 65537:
        raise SecureInstallError("Klucz wydawcy nie spełnia polityki")
    size = (modulus.bit_length() + 7) // 8
    if len(signature) != size:
        raise SecureInstallError("Podpis ma niepoprawny rozmiar")
    encoded = pow(int.from_bytes(signature, "big"), exponent, modulus).to_bytes(size, "big")
    digest_info = RSA_SHA256_DIGEST_INFO_PREFIX + hashlib.sha256(payload).digest()
    padding_size = size - len(digest_info) - 3
    expected = b"\x00\x01" + (b"\xff" * padding_size) + b"\x00" + digest_info
    if padding_size < 8 or not hmac.compare_digest(encoded, expected):
        raise SecureInstallError("Podpis manifestu jest niezgodny")


def load_signed_skill_release(source=None):
    manifest_payload = read_source(MANIFEST_NAME, source)
    try:
        signature = base64.b64decode(read_source(SIGNATURE_NAME, source).strip(), validate=True)
    except Exception as exc:
        raise SecureInstallError("Podpis nie jest poprawnym Base64") from exc
    verify_rsa_signature(manifest_payload, signature)
    try:
        manifest = json.loads(manifest_payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SecureInstallError("Manifest nie jest poprawnym JSON") from exc
    if canonical_json(manifest) != manifest_payload:
        raise SecureInstallError("Manifest nie ma kanonicznego formatu")
    if not isinstance(manifest, dict) or set(manifest) != SKILL_MANIFEST_FIELDS:
        raise SecureInstallError("Manifest ma niepoprawny schemat")
    if manifest.get("schema_version") != SCHEMA_VERSION or manifest.get("product") != SKILL_PRODUCT:
        raise SecureInstallError("Manifest dotyczy innego produktu")
    if manifest.get("key_id") != PINNED_KEY_ID:
        raise SecureInstallError("Manifest wskazuje inny klucz")
    if (
        not isinstance(manifest.get("release_id"), str)
        or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", manifest["release_id"]) is None
    ):
        raise SecureInstallError("Manifest nie ma poprawnego release_id")
    if not isinstance(manifest.get("scope"), str) or not manifest["scope"].strip():
        raise SecureInstallError("Manifest nie ma poprawnego zakresu")
    if parse_version(manifest.get("version")) < parse_version(MINIMUM_RELEASE_VERSION):
        raise SecureInstallError("Wydanie jest starsze niż minimum instalatora")
    if type(manifest.get("sequence")) is not int or manifest["sequence"] < MINIMUM_SEQUENCE:
        raise SecureInstallError("Wydanie ma zbyt starą sekwencję")
    if manifest.get("release_id") in (manifest.get("revoked_release_ids") or []):
        raise SecureInstallError("Wydanie zostało unieważnione")
    if not isinstance(manifest.get("revoked_release_ids"), list):
        raise SecureInstallError("Lista unieważnień jest niepoprawna")
    channel_host, _ = validate_https_url(CHANNEL_BASE_URL, "kanału")
    validate_https_url(
        manifest.get("artifact_base_url"),
        "artefaktów",
        expected_hostname=channel_host,
        expected_version=manifest["version"],
    )
    if manifest.get("channel") not in {"local_candidate", "stable"}:
        raise SecureInstallError("Manifest wskazuje nieobsługiwany kanał")
    if not isinstance(manifest.get("files"), list) or not manifest["files"]:
        raise SecureInstallError("Manifest nie zawiera plików")
    return manifest, sha256_bytes(manifest_payload)


def _read_verified_local_file(existing_dir, relative, expected_bytes, expected_hash):
    if existing_dir is None:
        return None
    candidate = Path(existing_dir) / relative
    try:
        if candidate.is_symlink() or not candidate.is_file():
            return None
        payload = candidate.read_bytes()
    except OSError:
        return None
    if len(payload) == expected_bytes and sha256_bytes(payload) == expected_hash:
        return payload
    return None


def tree_snapshot(target, state_name):
    if not target.exists():
        return {"exists": False, "state": {}, "entries": [], "tree_sha256": sha256_bytes(b"[]\n")}
    if target.is_symlink() or not target.is_dir():
        raise SecureInstallError("Katalog docelowy jest niebezpieczny")
    entries = []
    for path in sorted(target.rglob("*"), key=lambda item: item.as_posix()):
        if path.is_symlink():
            raise SecureInstallError("Katalog docelowy zawiera symlink")
        relative = path.relative_to(target).as_posix()
        if path.is_dir():
            entries.append({"path": relative, "type": "directory"})
        elif path.is_file():
            payload = path.read_bytes()
            entries.append({
                "path": relative,
                "type": "file",
                "bytes": len(payload),
                "sha256": sha256_bytes(payload),
            })
        else:
            raise SecureInstallError("Katalog docelowy zawiera nieobsługiwany element")
    state_path = target / state_name
    state = {}
    if state_path.exists():
        if state_path.is_symlink() or not state_path.is_file():
            raise SecureInstallError("Stan wydania jest niebezpieczny")
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SecureInstallError("Stan wydania jest uszkodzony") from exc
        if not isinstance(state, dict):
            raise SecureInstallError("Stan wydania ma niepoprawny format")
    return {
        "exists": True,
        "state": state,
        "entries": entries,
        "tree_sha256": sha256_bytes(canonical_json(entries)),
    }


def validate_monotonic(version, sequence, release_id, manifest_hash, state):
    if state.get("version") and parse_version(version) <= parse_version(state["version"]):
        raise SecureInstallError("Cofnięcie albo ponowienie wersji jest zablokowane")
    if state.get("sequence", 0) >= sequence:
        raise SecureInstallError("Cofnięcie albo ponowienie sekwencji jest zablokowane")
    if state.get("release_id") == release_id or state.get("manifest_sha256") == manifest_hash:
        raise SecureInstallError("Ponowne użycie wydania jest zablokowane")


def _skill_release_is_current(manifest, manifest_hash, state):
    return bool(state) and all((
        state.get("schema_version") == SCHEMA_VERSION,
        state.get("product") == SKILL_PRODUCT,
        state.get("release_id") == manifest["release_id"],
        state.get("version") == manifest["version"],
        state.get("sequence") == manifest["sequence"],
        state.get("manifest_sha256") == manifest_hash,
        state.get("key_id") == PINNED_KEY_ID,
    ))


def approval_token(contract):
    return sha256_bytes(canonical_json(contract))


def approval_matches(provided, expected):
    return hmac.compare_digest(
        str(provided).encode("utf-8"), str(expected).encode("utf-8")
    )


def _move_dir(source, destination):
    """Przeniesienie katalogu także między dyskami (repozytorium na D:, dom na C:)."""
    try:
        Path(source).rename(destination)
    except OSError:
        shutil.move(str(source), str(destination))


def _damaged_installed_files(target, files):
    """Lista plików zaufanego wydania, których lokalna kopia brakuje albo różni się.

    Porównanie dotyczy wyłącznie plików, które przed chwilą przeszły weryfikację
    podpisu manifestu oraz SHA256. Wynik służy tylko do naprawy tej samej
    wersji; nie rozluźnia kontroli kolejności wersji ani podpisu.
    """
    if target.is_symlink() or not target.is_dir():
        raise SecureInstallError("Zainstalowany katalog jest niebezpieczny")
    damaged = []
    for relative, expected in sorted(files.items(), key=lambda item: item[0].as_posix()):
        path = target / relative
        if path.is_symlink():
            raise SecureInstallError("Katalog docelowy zawiera symlink")
        if not path.is_file() or not hmac.compare_digest(
            sha256_bytes(path.read_bytes()), sha256_bytes(expected)
        ):
            damaged.append(relative.as_posix())
    return damaged


def _validate_installed_files(target, files, state_name, state):
    if target.is_symlink() or not target.is_dir():
        raise SecureInstallError("Zainstalowany katalog jest niebezpieczny")
    for relative, expected in files.items():
        path = target / relative
        if path.is_symlink() or not path.is_file():
            raise SecureInstallError(f"Brak pliku po instalacji: {relative}")
        actual = path.read_bytes()
        if not hmac.compare_digest(sha256_bytes(actual), sha256_bytes(expected)):
            raise SecureInstallError(f"Plik zmienił się podczas instalacji: {relative}")
    state_path = target / state_name
    if state_path.is_symlink() or not state_path.is_file():
        raise SecureInstallError("Brak bezpiecznego stanu po instalacji")
    try:
        installed_state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SecureInstallError("Stan po instalacji jest uszkodzony") from exc
    if installed_state != state:
        raise SecureInstallError("Stan po instalacji różni się od planu")


def _is_windows():
    return os.name == "nt"


def _make_stage_dir(parent, prefix):
    """Katalog stagingowy, który po atomowej podmianie zostaje czytelny.

    Od CPython 3.12.4 (poprawka CVE-2024-4030) ``tempfile.mkdtemp`` nadaje na
    Windows prywatny DACL bez dziedziczenia praw katalogu nadrzędnego. Atomowe
    ``stage.rename(target)`` przenosiło ten DACL na aktywny katalog skilla, więc
    proces działający na ograniczonym tokenie (na przykład piaskownica Codex)
    dostawał Access denied przy odczycie ``SKILL.md`` (zgłoszenie Box74,
    04.09.2026). Na Windows katalog powstaje przez ``os.mkdir`` z domyślnym
    trybem, więc dziedziczy prawa rodzica tak jak każdy zwykły katalog. Na POSIX
    zostaje prywatne ``0o700`` z ``mkdtemp``.
    """
    parent = Path(parent)
    if not _is_windows():
        return Path(tempfile.mkdtemp(prefix=prefix, dir=parent))
    for _ in range(STAGE_DIR_ATTEMPTS):
        candidate = parent / f"{prefix}{secrets.token_hex(8)}"
        try:
            os.mkdir(candidate)
        except FileExistsError:
            continue
        return candidate
    raise SecureInstallError("Nie udało się utworzyć katalogu stagingowego instalacji")


def _atomic_install(target, files, state, expected_snapshot, state_name, label, backup_home=None):
    home = target.parents[2] if len(target.parents) >= 3 else target.parent
    parent = target.parent
    reject_symlink_components(parent, home)
    parent.mkdir(parents=True, exist_ok=True)
    stage = _make_stage_dir(parent, f".{label}-stage-")
    backup = None
    installed = False
    try:
        for relative, payload in files.items():
            destination = stage / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
        (stage / state_name).write_text(
            json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        if tree_snapshot(target, state_name) != expected_snapshot:
            raise SecureInstallError("Cel zmienił się po zatwierdzeniu planu")
        if target.exists():
            backup = _backup_path(target, label, backup_home)
            _move_dir(target, backup)
        stage.rename(target)
        installed = True
        _validate_installed_files(target, files, state_name, state)
    except Exception:
        if installed and target.exists():
            _move_dir(target, _backup_path(target, f"{label}-failed", backup_home))
        if backup is not None and backup.exists():
            _move_dir(backup, target)
        raise
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return backup
# <<< skill-family:instalator_rdzen


def _codex_target_candidates(home):
    candidates = []
    env_home = os.environ.get("CODEX_HOME", "").strip()
    if env_home:
        raw = Path(env_home)
        if raw.is_absolute() and not raw.is_symlink():
            candidates.append(raw / "skills" / SKILL_NAME)
    candidates.append(home / ".codex" / "skills" / SKILL_NAME)
    candidates.append(home / ".agents" / "skills" / SKILL_NAME)
    return list(dict.fromkeys(candidates))


def _has_skill_marker(target):
    if target.is_symlink():
        raise SecureInstallError(f"Katalog instalacji jest symlinkiem: {target}")
    return target.is_dir() and (target / "SKILL.md").is_file()


def _antigravity_target_candidates(home):
    return [
        home / ".gemini" / "config" / "skills" / SKILL_NAME,
        home / ".agents" / "skills" / SKILL_NAME,
    ]


def target_for(tool, home=None):
    """Claude `~/.claude/skills/czujka`; Codex i Google Antigravity pierwszy istniejący, potem domyślny katalog."""
    base = (home or Path.home()).resolve()
    if tool == "claude":
        return base / ".claude" / "skills" / SKILL_NAME
    if tool == "codex":
        existing = [path for path in _codex_target_candidates(base) if _has_skill_marker(path)]
        if existing:
            return existing[0]
        env_home = os.environ.get("CODEX_HOME", "").strip()
        if env_home:
            raw = Path(env_home)
            if raw.is_absolute() and not raw.is_symlink():
                return raw / "skills" / SKILL_NAME
        if (base / ".codex").is_dir() and not (base / ".codex").is_symlink():
            return base / ".codex" / "skills" / SKILL_NAME
        return base / ".agents" / "skills" / SKILL_NAME
    if tool == "antigravity":
        existing = [path for path in _antigravity_target_candidates(base) if _has_skill_marker(path)]
        if existing:
            return existing[0]
        return base / ".gemini" / "config" / "skills" / SKILL_NAME
    raise SecureInstallError("Narzędzie musi mieć wartość claude, codex albo antigravity")


def _installed_release_dir(path):
    """Katalog zainstalowanego wydania Czujki: zwykły katalog z SKILL.md i stanem wydania tego produktu."""
    state_path = path / SKILL_STATE_NAME
    if path.is_symlink() or not (path / "SKILL.md").is_file() or state_path.is_symlink() or not state_path.is_file():
        return False
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(state, dict) and state.get("product") == SKILL_PRODUCT


def default_target(tool, home=None, here=None):
    """Cel zapisu bez jawnego `--target`.

    Zgłoszenie ze skilla 14.10.2026: Czujka zainstalowana pod własnym katalogiem na hoście, który nie jest
    Claude Code ani Codex. Plan wersji i aktualizacja bez celu szły do katalogu domyślnego aplikacji, więc
    każdy start zgłaszał nową wersję („masz brak”), a „tak” zapisywało ją tam, skąd host jej nie czyta.
    Instalator uruchomiony z zainstalowanego wydania poza standardowymi katalogami aplikacji planuje i
    zapisuje tę samą kopię, z której działa. Standardowe katalogi (także `check-skill codex` uruchomiony
    z kopii Claude) i instalator spoza wydania (pierwsza instalacja) zostają przy `target_for`.
    Jawny `--target` zawsze wygrywa; podpis, monotoniczność i token zgody bez zmian."""
    here = Path(here or Path(__file__).resolve().parent).resolve()
    base = (home or Path.home()).resolve()
    standard = {
        target_for("claude", base).resolve(),
        *(path.resolve() for path in _codex_target_candidates(base)),
        *(path.resolve() for path in _antigravity_target_candidates(base)),
    }
    if here not in standard and _installed_release_dir(here):
        return here
    return target_for(tool, home)


def read_source(relative, source=None, base_url=None):
    safe = safe_relative(relative, "źródła")
    if source is not None:
        if source.is_symlink():
            raise SecureInstallError("Katalog źródła nie może być symlinkiem")
        root = source.resolve()
        candidate = root / safe
        reject_symlink_components(candidate, root)
        candidate = candidate.resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise SecureInstallError("Źródło wyszło poza katalog wydania") from exc
        if not candidate.is_file() or candidate.is_symlink():
            raise SecureInstallError(f"Brak bezpiecznego pliku: {relative}")
        return candidate.read_bytes()
    effective_base = (base_url or CHANNEL_BASE_URL).rstrip("/")
    expected_origin = validate_https_url(effective_base, "wydania")
    request = urllib.request.Request(
        f"{effective_base}/{safe.as_posix()}",
        headers={"User-Agent": "Czujka-Secure-Installer/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if getattr(response, "status", 200) != 200:
                raise SecureInstallError(f"Pobranie {relative} nie zwróciło HTTP 200")
            if validate_https_url(response.geturl(), "po przekierowaniu") != expected_origin:
                raise SecureInstallError("Pobranie przekierowało do innej domeny")
            payload = response.read(MAX_DOWNLOAD_BYTES + 1)
            if len(payload) > MAX_DOWNLOAD_BYTES:
                raise SecureInstallError(f"Pobrany plik jest zbyt duży: {relative}")
            return payload
    except SecureInstallError:
        raise
    except Exception as exc:
        raise SecureInstallError(f"Nie udało się pobrać {relative}") from exc


def fetch_skill_files(manifest, source=None, existing_dir=None):
    from concurrent.futures import ThreadPoolExecutor

    verified = {}
    planned = []
    seen = set()
    total = 0
    for record in manifest["files"]:
        if not isinstance(record, dict) or set(record) != SKILL_FILE_FIELDS:
            raise SecureInstallError("Rekord pliku ma niepoprawny schemat")
        relative = safe_relative(record.get("path"), "docelowa")
        portable = unicodedata.normalize("NFC", relative.as_posix()).casefold()
        if portable in seen:
            raise SecureInstallError("Manifest zawiera kolizję ścieżek")
        seen.add(portable)
        expected_bytes = record.get("bytes")
        expected_hash = record.get("sha256")
        if type(expected_bytes) is not int or not 0 < expected_bytes <= MAX_DOWNLOAD_BYTES:
            raise SecureInstallError("Manifest ma niepoprawny rozmiar pliku")
        if not isinstance(expected_hash, str) or re.fullmatch(r"[0-9a-f]{64}", expected_hash) is None:
            raise SecureInstallError("Manifest ma niepoprawny SHA 256")
        total += expected_bytes
        if total > MAX_RELEASE_BYTES or len(seen) > MAX_RELEASE_FILES:
            raise SecureInstallError("Wydanie przekracza limit")
        planned.append((relative, expected_bytes, expected_hash))

    to_fetch = []
    for item in planned:
        relative, expected_bytes, expected_hash = item
        cached = None if source is not None else _read_verified_local_file(existing_dir, relative, expected_bytes, expected_hash)
        if cached is not None:
            verified[relative] = cached
        else:
            to_fetch.append(item)

    if to_fetch:
        def _download(item):
            return read_source(item[0].as_posix(), source, manifest["artifact_base_url"])

        workers = 1 if source is not None else min(8, len(to_fetch))
        if workers <= 1:
            payloads = [_download(item) for item in to_fetch]
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                payloads = list(pool.map(_download, to_fetch))
        for (relative, expected_bytes, expected_hash), payload in zip(to_fetch, payloads):
            if len(payload) != expected_bytes or sha256_bytes(payload) != expected_hash:
                raise SecureInstallError(f"Plik nie zgadza się z manifestem: {relative}")
            verified[relative] = payload
    if set(REQUIRED_FILES) - set(verified):
        raise SecureInstallError("Wydanie nie zawiera pełnego skilla, instalatora i pomocnika logowania")
    linked = {
        Path(name) for name in re.findall(
            r"\]\((references/[A-Za-z0-9_-]+\.md)\)", verified[Path("SKILL.md")].decode("utf-8")
        )
    }
    if linked - set(verified):
        raise SecureInstallError("Wydanie nie zawiera instrukcji, do których odsyła SKILL.md")
    return verified


def _plan_contract(target, manifest, manifest_hash, files, snapshot):
    return {
        "product": SKILL_PRODUCT,
        "release_id": manifest["release_id"],
        "version_current": snapshot["state"].get("version", "brak"),
        "version_new": manifest["version"],
        "sequence": manifest["sequence"],
        "scope": manifest["scope"],
        "target": str(target.absolute()),
        "target_snapshot": snapshot,
        "manifest_sha256": manifest_hash,
        "files": [
            {"path": path.as_posix(), "bytes": len(payload), "sha256": sha256_bytes(payload)}
            for path, payload in sorted(files.items(), key=lambda item: item[0].as_posix())
        ],
        "writes_after_approval": [str(target), f"kopia poprzedniej wersji w katalogu {BACKUP_DIR_NAME}"],
    }


def _skill_plan_from_release(tool, target, manifest, manifest_hash, files):
    if len(target.parents) < 3:
        # Cel płytszy niż trzy poziomy (na przykład `--target /czujka`) dawał IndexError zamiast odmowy.
        raise SecureInstallError(
            "Cel instalacji jest za płytko w drzewie folderów. Podaj folder skilla co najmniej trzy poziomy "
            "pod katalogiem głównym, na przykład FOLDER_DOMOWY/skills/czujka"
        )
    home = target.parents[2]
    reject_symlink_components(target, home)
    snapshot = tree_snapshot(target, SKILL_STATE_NAME)
    if _skill_release_is_current(manifest, manifest_hash, snapshot["state"]):
        damaged = _damaged_installed_files(target, files)
        if damaged:
            # Przywrócenie plików tej samej podpisanej wersji: pliki przeszły podpis i SHA256,
            # więc naprawa nie może cofnąć wersji ani wgrać innej treści.
            contract = _plan_contract(target, manifest, manifest_hash, files, snapshot)
            contract.update({
                "repair": True,
                "scope": "przywrócenie uszkodzonych plików tej samej podpisanej wersji",
                "damaged_files": damaged,
            })
            return {"status": "GOTOWE_DO_ZGODY", **contract, "approval": approval_token(contract)}
        _validate_installed_files(target, files, SKILL_STATE_NAME, snapshot["state"])
        return {
            "status": "JUŻ_GOTOWE",
            "product": SKILL_PRODUCT,
            "tool": tool,
            "release_id": manifest["release_id"],
            "version": manifest["version"],
            "version_current": manifest["version"],
            "version_new": manifest["version"],
            "sequence": manifest["sequence"],
            "target": str(target.absolute()),
            "files_verified": len(files),
            "writes_after_approval": [],
            "approval_required": False,
            "restart_required": False,
        }
    validate_monotonic(
        manifest["version"], manifest["sequence"], manifest["release_id"],
        manifest_hash, snapshot["state"],
    )
    contract = _plan_contract(target, manifest, manifest_hash, files, snapshot)
    return {"status": "GOTOWE_DO_ZGODY", **contract, "approval": approval_token(contract)}


def is_plugin_mode(plugin_mode=False, script_path=None, env=None):
    """Wykrywa uruchomienie w trybie wtyczki katalogowej (Anthropic / OpenAI).

    W trybie wtyczki lokalny self-updater musi być wyłączony (karta R5, H05):
    aktualizacje dostarcza wyłącznie katalog wtyczek, bez zapisów do `~/.claude/skills/czujka`.
    """
    if plugin_mode:
        return True, "flaga"
    environ = os.environ if env is None else env
    for key in PLUGIN_MODE_ENV_FLAGS:
        if str(environ.get(key) or "").strip().lower() in ("1", "true", "yes", "on"):
            return True, f"env:{key}"
    for key in PLUGIN_MODE_ENV_ROOTS:
        if str(environ.get(key) or "").strip():
            return True, f"env:{key}"
    base = Path(script_path or __file__).resolve().parent
    for candidate in (base, *list(base.parents)[:3]):  # krojenie Path.parents dopiero od 3.10
        if (candidate / ".claude-plugin" / "plugin.json").is_file() or (candidate / "plugin.json").is_file():
            return True, "manifest:plugin.json"
    return False, ""


def _plugin_mode_blocked_response(tool, reason):
    return {
        "status": PLUGIN_MODE_STATUS,
        "product": SKILL_PRODUCT,
        "tool": tool,
        "plugin_mode": True,
        "local_self_updater_disabled": True,
        "reason": reason,
        "writes_after_approval": [],
        "approval_required": False,
        "restart_required": False,
    }


def prepare_skill_plan(tool, target, source=None, plugin_mode=False):
    active, reason = is_plugin_mode(plugin_mode=plugin_mode)
    if active:
        return _plugin_mode_blocked_response(tool, reason)
    manifest, manifest_hash = load_signed_skill_release(source)
    files = fetch_skill_files(manifest, source, existing_dir=target)
    return _skill_plan_from_release(tool, target, manifest, manifest_hash, files)


def check_skill_version(tool, target, source=None, plugin_mode=False):
    """Szybkie sprawdzenie wersji na starcie Czujki: podpisany manifest i podpis, bez pobierania plików wydania.

    Zgłoszenie Mirka 19.10.2026: `/czujka` na 0.1.8 dało menu bez propozycji aktualizacji, choć 0.1.20 była
    w kanale od 07:11 UTC. Pełny plan (`check-skill`) pobiera i sprawdza wszystkie pliki wydania po kolei (pomiar
    19.10.2026: od 12,8 do 20,7 s na 31 zapytań), a start dawał mu 30 s; przekroczenie czasu kończyło się menu bez
    słowa o wersji. Ten krok mówi tylko, czy kanał ma nowszą wersję albo czy pliki tej samej wersji różnią się od
    podpisanych sum. Zgodę i plan zapisu daje dalej wyłącznie `check-skill`. Niczego nie zapisuje."""
    active, reason = is_plugin_mode(plugin_mode=plugin_mode)
    if active:
        return _plugin_mode_blocked_response(tool, reason)
    manifest, manifest_hash = load_signed_skill_release(source)
    if len(target.parents) < 3:
        raise SecureInstallError(
            "Cel instalacji jest za płytko w drzewie folderów. Podaj folder skilla co najmniej trzy poziomy "
            "pod katalogiem głównym, na przykład FOLDER_DOMOWY/skills/czujka"
        )
    reject_symlink_components(target, target.parents[2])
    state = tree_snapshot(target, SKILL_STATE_NAME)["state"]
    wynik = {"product": SKILL_PRODUCT, "tool": tool, "release_id": manifest["release_id"],
             "version_new": manifest["version"], "version_current": state.get("version"),
             "target": str(target.absolute())}
    if not state:
        return {"status": "BRAK_INSTALACJI", **wynik}
    if _skill_release_is_current(manifest, manifest_hash, state):
        uszkodzone = []
        for record in manifest["files"]:
            if not isinstance(record, dict) or not isinstance(record.get("sha256"), str):
                raise SecureInstallError("Rekord pliku ma niepoprawny schemat")
            path = target / safe_relative(record.get("path"), "docelowa")
            if path.is_symlink() or not path.is_file() or not hmac.compare_digest(
                sha256_bytes(path.read_bytes()), record["sha256"]
            ):
                uszkodzone.append(Path(record["path"]).as_posix())
        return {"status": "NAPRAWA" if uszkodzone else "AKTUALNA", **wynik, "damaged_files": uszkodzone}
    try:
        starsza_albo_ta_sama = parse_version(manifest["version"]) <= parse_version(state.get("version"))
    except SecureInstallError:
        return {"status": "NIEZGODNY_STAN", **wynik, "powod": "stan wydania bez poprawnej wersji"}
    if starsza_albo_ta_sama:
        if parse_version(manifest["version"]) < parse_version(state["version"]):
            # Kanał ma wersję starszą od zainstalowanej: nie ma czego proponować, cofnięcia nie ma.
            return {"status": "AKTUALNA", **wynik, "damaged_files": []}
        # Ta sama wersja, ale inny podpisany manifest albo inny stan: pełny plan też by go odrzucił.
        return {"status": "NIEZGODNY_STAN", **wynik, "powod": "ta sama wersja z innym wydaniem"}
    try:
        validate_monotonic(manifest["version"], manifest["sequence"], manifest["release_id"], manifest_hash, state)
    except SecureInstallError as exc:
        return {"status": "NIEZGODNY_STAN", **wynik, "powod": str(exc)}
    return {"status": "NOWA_WERSJA", **wynik}


def _backup_path(target, label, backup_home=None):
    # `backup_home` istnieje dla zgodności `_atomic_install` z instalatorem Next Level;
    # kopie Czujki zostają w dotychczasowym katalogu obok celu.
    root = target.parent / BACKUP_DIR_NAME
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink():
        raise SecureInstallError("Katalog kopii jest niebezpieczny")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return root / f"{label}-{stamp}-{uuid.uuid4().hex[:8]}"


def _resolve_install_locale(brand=None, lang=None):
    """Zwraca kanoniczny znacznik marki/języka tylko gdy podano --brand albo --lang; domyślnie None (bez zapisu)."""
    b = str(brand or "").strip().lower()
    l = str(lang or "").strip().lower()
    if not b and not l:
        return None
    valid_brand = not b or b in GAMILAB_BRANDS or b in PL_BRANDS
    valid_lang = not l or l in EN_LANGS or l in PL_LANGS
    if not valid_brand or not valid_lang:
        raise SecureInstallError("Niepoprawny parametr marki albo języka instalacji")
    if b in GAMILAB_BRANDS or l in EN_LANGS:
        return {"brand": "gamilab", "lang": "en"}
    return {"brand": "aibl", "lang": "pl"}


def _write_install_locale(home, locale_record):
    """Zapisuje lokalny znacznik marki/języka w `~/.config/aibl/czujka-locale.json` bez podążania za symlinkami."""
    base = Path(home).expanduser().resolve() if home else Path.home().resolve()
    config_root = base / ".config"
    config_dir = config_root / "aibl"
    destination = config_dir / INSTALL_LOCALE_FILENAME
    for candidate in (config_root, config_dir, destination):
        if candidate.is_symlink() or _is_reparse_point(candidate):
            raise SecureInstallError("Katalog konfiguracji zawiera niebezpieczne dowiązanie")
    config_dir.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".czujka-locale.", dir=config_dir)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(locale_record, separators=(",", ":")) + "\n")
        os.chmod(temporary, 0o600)
        os.replace(temporary, destination)
        destination.chmod(0o600)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return destination


def apply_skill_release(tool, target, approve, source=None, plugin_mode=False, brand=None, lang=None, home=None):
    active, reason = is_plugin_mode(plugin_mode=plugin_mode)
    if active:
        raise SecureInstallError(
            f"Lokalna aktualizacja jest wyłączona w trybie wtyczki katalogowej ({reason}); aktualizacje dostarcza katalog."
        )
    locale_record = _resolve_install_locale(brand=brand, lang=lang)
    manifest, manifest_hash = load_signed_skill_release(source)
    files = fetch_skill_files(manifest, source, existing_dir=target)
    plan = _skill_plan_from_release(tool, target, manifest, manifest_hash, files)
    if plan["status"] == "JUŻ_GOTOWE":
        if locale_record is not None:
            _write_install_locale(home, locale_record)
            return {**plan, "install_locale": locale_record}
        return plan
    if not approval_matches(approve, plan["approval"]):
        raise SecureInstallError("Brak zgody na dokładny plan")
    skill = files[Path("SKILL.md")].decode("utf-8")
    if f"version: {manifest['version']}" not in skill or f"> **Wersja:** {manifest['version']}" not in skill:
        raise SecureInstallError("SKILL.md nie potwierdza wersji manifestu")
    if not skill.startswith("---\n") or f"\nname: {SKILL_NAME}\n" not in skill:
        raise SecureInstallError("SKILL.md ma niepoprawny nagłówek skilla")
    for relative, payload in files.items():
        if relative.suffix == ".py":
            compile(payload, relative.as_posix(), "exec")
    state = {
        "schema_version": SCHEMA_VERSION,
        "product": SKILL_PRODUCT,
        "release_id": manifest["release_id"],
        "version": manifest["version"],
        "sequence": manifest["sequence"],
        "manifest_sha256": manifest_hash,
        "key_id": PINNED_KEY_ID,
        "installed_at": datetime.now(timezone.utc).isoformat(),
    }
    backup = _atomic_install(
        target, files, state, plan["target_snapshot"], SKILL_STATE_NAME, SKILL_PRODUCT
    )
    if locale_record is not None:
        _write_install_locale(home, locale_record)
    result = {
        "status": "ZASTOSOWANE_I_ZWERYFIKOWANE",
        "version": manifest["version"],
        "repair": bool(plan.get("repair")),
        "target": str(target),
        "backup": str(backup) if backup else None,
        "restart_required": True,
    }
    if locale_record is not None:
        result["install_locale"] = locale_record
    return result


def self_test():
    """Dowód negatywny bez sieci i bez zapisu: niebezpieczne ścieżki, obcy adres, zły podpis."""
    rejected_paths = []
    for value in ("../SKILL.md", "/tmp/x.md", "x\\y.md", "a/./b.md", "CON.md", "x:y.md"):
        try:
            safe_relative(value)
        except SecureInstallError:
            rejected_paths.append(value)
    rejected_urls = []
    for value in (
        "http://www.aibizneslab.pl/skill/releases/czujka/0.1.0",
        "https://www.aibizneslab.pl/skill/releases/czujka/0.1.0?x=1",
        "https://www.aibizneslab.pl:8443/skill/releases/czujka/0.1.0",
    ):
        try:
            validate_https_url(value, "testu")
        except SecureInstallError:
            rejected_urls.append(value)
    try:
        validate_https_url(
            "https://www.aibizneslab.pl/skill/releases/czujka/0.1.0", "testu",
            expected_hostname="www.aibizneslab.pl", expected_version="0.2.0",
        )
    except SecureInstallError:
        rejected_urls.append("wersja")
    signature_rejected = False
    try:
        verify_rsa_signature(b"{}", b"\x00" * 384)
    except SecureInstallError:
        signature_rejected = True
    if len(rejected_paths) != 6 or len(rejected_urls) != 4 or not signature_rejected:
        raise SecureInstallError("Self test nie potwierdził wszystkich blokad")
    return {
        "status": "PASS",
        "product": SKILL_PRODUCT,
        "unsafe_paths_blocked": len(rejected_paths),
        "unsafe_urls_blocked": len(rejected_urls),
        "bad_signature_blocked": True,
    }


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("check-version", "check-skill", "apply-skill"):
        command = sub.add_parser(name)
        command.add_argument("tool", choices=("claude", "codex", "antigravity"))
        command.add_argument("--source", type=Path)
        command.add_argument("--home", type=Path)
        command.add_argument("--target", type=Path)
        command.add_argument("--plugin-mode", action="store_true",
                             help="Tryb wtyczki katalogowej: wyłącza lokalny self-updater bez zapisu i sieci.")
        if name == "apply-skill":
            command.add_argument("--approve", required=True)
            command.add_argument("--brand", default=None,
                                 help="Opcjonalna marka instalacji (np. gamilab dla Process Scout).")
            command.add_argument("--lang", default=None,
                                 help="Opcjonalny język instalacji (pl albo en).")
    sub.add_parser("self-test")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.command == "self-test":
            result = self_test()
        else:
            # Względny `--target` liczy się od bieżącego folderu (bez rozwijania dowiązań, które sprawdza plan).
            target = args.target.absolute() if args.target else default_target(args.tool, args.home)
            if args.command == "check-version":
                result = check_skill_version(args.tool, target, args.source, plugin_mode=args.plugin_mode)
            elif args.command == "check-skill":
                result = prepare_skill_plan(args.tool, target, args.source, plugin_mode=args.plugin_mode)
            else:
                result = apply_skill_release(
                    args.tool, target, args.approve, args.source,
                    plugin_mode=args.plugin_mode, brand=args.brand, lang=args.lang, home=args.home,
                )
    except SecureInstallError as exc:
        print(json.dumps({"status": "ODRZUCONE_BEZ_ZMIAN", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
