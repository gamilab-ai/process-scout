#!/usr/bin/env python3
"""Logowanie do Czujki firmy emailem z kodem i sprawdzenie dostępu w koncie AI Biznes Lab.

Kontrakt widziany przez skill: `references/dostep.md`. Każda komenda wypisuje jeden
status jako jedyną linię wyniku. Pomocnik nie czyta folderu firmy. Do AI Biznes Lab
trafia wyłącznie email przy wysłaniu kodu, kod przy jego sprawdzeniu, numer wersji
skilla i nazwa kamienia pomiaru z zamkniętej listy dwóch nazw, a po słowie „tak” właściciela
opinia: wyłącznie tekst, który sam wpisał, wersja skilla, rodzaj momentu i email z logowania
(decyzja Mirka 08.10.2026, komenda „opinia”). Zapisuje wyłącznie
pliki sesji i listę kamieni w `~/.config/aibl/`, z prawami tylko dla właściciela konta.

Przepływ logowania jest ten sam co w AI Biznes Lab - Next Level (`nextlevel_access.py`):
wspólna pula kont, SignUp z losowym hasłem, `CUSTOM_AUTH` z kodem z maila, trzy próby
jednego kodu. Dostęp potwierdza konto AI Biznes Lab (`/me/portals?include=czujka`),
więc tokeny zapisujemy dopiero po jego odpowiedzi.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


COGNITO_URL = "https://cognito-idp.eu-central-1.amazonaws.com/"
CLIENT_ID = "b135dlhqvdub040q39rqj2hnu"
PORTALS_URL = "https://a8h5x7ugs0.execute-api.eu-central-1.amazonaws.com/prod/me/portals?include=czujka"
VERSION_FILE = Path(__file__).resolve().with_name("czujka.version.txt")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
VERSION_RE = re.compile(r"^\d{1,3}\.\d{1,3}\.\d{1,3}$")
MAX_SECRET_BYTES = 32_768
MAX_CODE_ATTEMPTS = 3
# Zamknięta lista nazw z kontraktu konta (`X-Czujka-Kamien`); każda inna jest odrzucana tu,
# zanim cokolwiek wyjdzie z komputera.
KAMIENIE = ("pierwsza_mapa", "pierwszy_krok_odpowiedziany")
# Opinie (decyzja Mirka 08.10.2026): ta sama usługa zgłoszeń co skill AI Biznes Lab - Master, projekt
# `czujka`, kategoria Czujka firmy w kolejce biurka jako dane niezaufane. Wyłącznik po stronie usługi
# (`CZUJKA_FEEDBACK_ENABLED`, domyślnie zamknięty): zamknięty daje odmowę, a pomocnik `OPINIA_NIEWYSŁANA`.
FEEDBACK_URL = "https://jrmglajzhl.execute-api.eu-central-1.amazonaws.com/prod/feedback"
FEEDBACK_ORIGIN = "https://www.aibizneslab.pl"
FEEDBACK_PAGE = "https://www.aibizneslab.pl/czujka"
FEEDBACK_PROJECT = "czujka"
MOMENTY_OPINII = {
    "komenda": "komenda opinia",
    "po_pierwszej_mapie": "pytanie po pierwszej mapie",
    "po_tygodniu": "pytanie po tygodniu",
    "temat_zespolu": "pytanie o zespół",
    "brak_procesu": "pytanie o brakujący proces",
}
OPINIA_MIN, OPINIA_MAX = 3, 1900  # usługa zgłoszeń przyjmuje 2000 znaków razem z prefiksem
# Dłuższa opinia idzie kilkoma wiadomościami po OPINIA_MAX znaków (zgłoszenie 14.10.2026); powyżej tej liczby
# części podgląd odmawia zamiast ciąć, żeby nic nie zginęło po cichu.
OPINIA_MAKS_CZESCI = 10
KONIEC_ZDANIA_RE = re.compile(r"[.!?…]+[\"”»)]*\s+")
ADRES_W_TEKSCIE_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
TELEFON_W_TEKSCIE_RE = re.compile(r"(?<!\w)(?<!\d[.,/])\+?\d(?:[ -]?\d){7,13}(?!\w)(?![.,/]\d)")
KWOTA_W_TEKSCIE_RE = re.compile(
    r"[$€£]\s?\d[\d  ]*(?:[.,]\d+)?"
    r"|\d[\d  ]*(?:[.,]\d+)?\s?(?:tys\.?\s?)?(?:zł|złotych|złote|zl|pln|eur|euro|usd|dolarów|dolarow|[$€£])(?!\w)",
    re.IGNORECASE)
SEKRET_W_TEKSCIE_RE = re.compile(r"\b(?:api[_ -]?key|token|secret|password|hasło|haslo)\s*[:=]\s*\S+", re.IGNORECASE)
USUNIETY_ADRES, USUNIETY_TELEFON, USUNIETA_KWOTA, USUNIETY_SEKRET = (
    "[adres usunięty]", "[telefon usunięty]", "[kwota usunięta]", "[sekret usunięty]")

# Odmowa bramki rejestracji konta (preSignup) dla adresu bez prawa do konta.
NOT_ELIGIBLE_MARKER = "NOT_ELIGIBLE"

SHARED_SESSION_FILE = "aibl-account.json"
ID_FILE = "czujka-account.id"
REFRESH_FILE = "czujka-account.refresh"
LOGIN_FILE = "czujka-login-session.json"
KAMIENIE_FILE = "czujka-kamienie.json"
LOCALE_FILE = "czujka-locale.json"
_COGNITO_SESSION_FILES = (
    SHARED_SESSION_FILE,
    ID_FILE,
    REFRESH_FILE,
    LOGIN_FILE,
    "master-account.json",
    "master-login-session.json",
    "headers-nextlevel",
    "nextlevel-account.id",
    "nextlevel-account.refresh",
    "nextlevel-login-session.json",
)
GAMILAB_BRANDS = frozenset({"gamilab", "gamilab.ai", "process-scout", "process_scout"})
PL_BRANDS = frozenset({"aibl", "aibizneslab", "czujka"})
EN_LANGS = frozenset({"en", "en-us", "en-gb"})
PL_LANGS = frozenset({"pl", "pl-pl"})

AKTYWNY = "DOSTĘP_AKTYWNY"
ODNOWIONY = "DOSTĘP_ODNOWIONY"
LOKALNY = "TRYB_LOKALNY"
WYMAGA_LOGOWANIA = "WYMAGA_LOGOWANIA"
KOD_WYSLANY = "KOD_WYSŁANY"
NIEPOPRAWNY_EMAIL = "NIEPOPRAWNY_EMAIL"
NIEPOPRAWNY_KOD = "NIEPOPRAWNY_KOD"
KOD_WYGASL = "KOD_WYGASŁ"
BRAK_LOGOWANIA = "BRAK_ROZPOCZĘTEGO_LOGOWANIA"
BRAK_POLACZENIA = "BRAK_POŁĄCZENIA"
LOGOWANIE_NIEDOSTEPNE = "LOGOWANIE_NIEDOSTĘPNE"
NIEDOSTEPNA = "CZUJKA_NIEDOSTĘPNA"
KAMIEN_ZGLOSZONY = "KAMIEŃ_ZGŁOSZONY"
KAMIEN_JUZ = "KAMIEŃ_JUŻ_ZGŁOSZONY"
KAMIEN_NIEZNANY = "NIEZNANY_KAMIEŃ"
WYLOGOWANO = "WYLOGOWANO"
OPINIA_DO_POTWIERDZENIA = "OPINIA_DO_POTWIERDZENIA"
OPINIA_WYSLANA = "OPINIA_WYSŁANA"
OPINIA_WYSLANA_CZESCIOWO = "OPINIA_WYSŁANA_CZĘŚCIOWO"
OPINIA_NIEWYSLANA = "OPINIA_NIEWYSŁANA"
OPINIA_BEZ_ZGODY = "OPINIA_BEZ_ZGODY"
OPINIA_ODRZUCONA = "OPINIA_ODRZUCONA"
WYLOGOWANO_LOKALNIE = "WYLOGOWANO_LOKALNIE"
# Brak prawa zapisu w katalogu sesji na tym komputerze: problem lokalny, nie logowania (zgłoszenie 14.10.2026).
BRAK_ZAPISU = "BRAK_ZAPISU_LOKALNIE"
# Katalog sesji (`.config` albo `.config/aibl`) jest dowiązaniem: Czujka zapisuje sesję tylko w zwykłym folderze.
KATALOG_DOWIAZANY = "KATALOG_SESJI_DOWIĄZANY"
# Inny błąd tego komputera w pomocniku. `LOGOWANIE_NIEDOSTĘPNE` zostaje wyłącznie dla odpowiedzi usługi logowania.
BLAD_POMOCNIKA = "BŁĄD_POMOCNIKA"
# Zdania dla właściciela przy dwóch stanach lokalnych; pomocnik wypisuje je z pełną ścieżką folderu.
TEKST_BRAK_ZAPISU = ("Czujka nie może zapisać na tym komputerze informacji o Twoim logowaniu, bo nie ma pozwolenia na "
                     "zapis w folderze {sciezka}. To ustawienie tego komputera, a nie awaria logowania. Poproś osobę, "
                     "która opiekuje się tym komputerem, o pozwolenie na zapis w tym folderze, a potem napisz /czujka "
                     "jeszcze raz.")
TEKST_DOWIAZANIE = ("Folder {sciezka}, w którym Czujka zapisuje logowanie, jest skrótem do innego miejsca na dysku. Dla "
                    "bezpieczeństwa Czujka zapisuje logowanie tylko w zwykłym folderze. Poproś osobę, która opiekuje się "
                    "komputerem, o zamianę skrótu na zwykły folder, a potem napisz /czujka jeszcze raz.")

# Wynik jednego zapytania o dostęp w koncie.
_ACTIVE, _DENIED, _RENEW, _OFFLINE = "active", "denied", "renew", "offline"


class AccessError(RuntimeError):
    pass


class LocalWriteError(RuntimeError):
    """Katalog sesji albo plik sesji nie daje się zapisać ani odczytać na tym komputerze. Osobna klasa, nie
    AccessError: odczyt bez sieci daje TRYB_LOKALNY, a brak zapisu nie może udawać ani trybu lokalnego, ani awarii
    logowania. `sciezka` to pełna ścieżka folderu do zdania dla właściciela."""

    def __init__(self, sciezka: str):
        super().__init__("Brak prawa zapisu w katalogu sesji")
        self.sciezka = sciezka


class LinkedConfigError(AccessError):
    """`.config` albo `.config/aibl` jest dowiązaniem do innego miejsca; sesji tam nie zapisujemy."""

    def __init__(self, sciezka: str):
        super().__init__("Katalog dostępu jest niebezpieczny")
        self.sciezka = sciezka


def _config(home: Path | None = None) -> Path:
    try:
        base = Path(home or Path.home()).expanduser().resolve()
    except (RuntimeError, KeyError, OSError) as exc:
        # Brak katalogu domowego (na przykład konto bez wpisu HOME): to też brak miejsca na sesję.
        raise LocalWriteError(str(Path("~") / ".config" / "aibl")) from exc
    root = base / ".config"
    target = root / "aibl"
    if not base.is_dir():
        raise LocalWriteError(str(target))
    for path in (root, target):
        if path.is_symlink():
            raise LinkedConfigError(str(path))
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise LocalWriteError(str(target)) from exc
    return target


def _sonda_zapisu(config: Path) -> None:
    """Próbny plik w katalogu sesji przed pierwszym zapytaniem do usługi (zgłoszenie 14.10.2026: kod logowania
    przychodził mailem, a brak prawa zapisu wychodził dopiero przy zapisie sesji)."""
    try:
        descriptor, temporary = tempfile.mkstemp(prefix=".czujka-sonda-", dir=config)
        os.close(descriptor)
        os.unlink(temporary)
    except OSError as exc:
        raise LocalWriteError(str(config)) from exc


def _remove(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        raise LocalWriteError(str(path.parent)) from exc


def _read_secret(path: Path) -> str:
    try:
        if path.is_symlink() or not path.is_file():
            return ""
        payload = path.read_bytes()
    except OSError as exc:
        # Plik sesji bez prawa odczytu (na przykład prawa 000) to stan tego komputera, nie brak logowania.
        raise LocalWriteError(str(path.parent)) from exc
    if not payload or len(payload) > MAX_SECRET_BYTES:
        return ""
    try:
        return payload.decode("utf-8").strip()
    except UnicodeDecodeError:
        return ""


def _write_secret(path: Path, value: str) -> None:
    """Zapis atomowy z prawami 0o600; chmod po zamknięciu deskryptora działa też na Windows."""
    if path.is_symlink():
        raise AccessError("Plik dostępu jest niebezpieczny")
    try:
        descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    except OSError as exc:
        raise LocalWriteError(str(path.parent)) from exc
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(value.rstrip("\n") + "\n")
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
        path.chmod(0o600)
    except OSError as exc:
        raise LocalWriteError(str(path.parent)) from exc
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _read_json(path: Path) -> dict:
    try:
        value = json.loads(_read_secret(path) or "{}")
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def _open(request, opener=None, timeout=20):
    return (opener or urllib.request.urlopen)(request, timeout=timeout)


def skill_version() -> str:
    """Wersja z `czujka.version.txt` obok pomocnika; niepoprawna wersja nie jest wysyłana."""
    try:
        value = VERSION_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return value if VERSION_RE.fullmatch(value) else ""


def _cognito(target: str, payload: dict, opener=None) -> dict:
    request = urllib.request.Request(
        COGNITO_URL,
        data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
        headers={
            "Content-Type": "application/x-amz-json-1.1",
            "X-Amz-Target": f"AWSCognitoIdentityProviderService.{target}",
        },
        method="POST",
    )
    try:
        with _open(request, opener) as response:
            body = response.read(MAX_SECRET_BYTES + 1)
    except urllib.error.HTTPError as exc:
        body = exc.read(MAX_SECRET_BYTES + 1)
    except Exception as exc:
        raise AccessError("network") from exc
    if len(body) > MAX_SECRET_BYTES:
        raise AccessError("response")
    try:
        result = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AccessError("response") from exc
    if not isinstance(result, dict):
        raise AccessError("response")
    return result


def _error_type(result: dict) -> str:
    return str(result.get("__type") or result.get("code") or "").split("#")[-1]


def _jwt_active(token: str) -> bool:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload))
        return float(claims.get("exp") or 0) > time.time() + 60
    except (IndexError, ValueError, TypeError, json.JSONDecodeError):
        return False


def _check_access(id_token: str, kamien: str = "", opener=None) -> str:
    """Jedno zapytanie o dostęp. Brak bloku `czujka` (konto przed wydaniem) to brak dostępu."""
    headers = {"Authorization": f"Bearer {id_token}"}
    version = skill_version()
    if version:
        headers["X-Czujka-Skill-Version"] = version
    if kamien in KAMIENIE:
        headers["X-Czujka-Kamien"] = kamien
    request = urllib.request.Request(PORTALS_URL, headers=headers)
    try:
        with _open(request, opener, 15) as response:
            code = getattr(response, "status", 200)
            body = response.read(MAX_SECRET_BYTES + 1)
    except urllib.error.HTTPError as exc:
        code, body = exc.code, b""
    except Exception:
        return _OFFLINE
    if code == 401:
        return _RENEW
    if code == 429 or code >= 500:
        return _OFFLINE
    if code != 200 or len(body) > MAX_SECRET_BYTES:
        return _DENIED
    try:
        czujka = json.loads(body.decode("utf-8")).get("czujka")
    except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
        return _OFFLINE
    if isinstance(czujka, dict) and czujka.get("available") is True and czujka.get("has_access") is True:
        return _ACTIVE
    return _DENIED


def _mtime_ns(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return -1


def _write_shared_session(
    config: Path,
    *,
    id_token: str = "",
    access_token: str = "",
    refresh_token: str = "",
    email: str = "",
) -> None:
    shared_path = config / SHARED_SESSION_FILE
    state = _read_json(shared_path)
    state["client_id"] = CLIENT_ID
    if id_token:
        state["id_token"] = id_token
    if access_token:
        state["access_token"] = access_token
    if refresh_token:
        state["refresh_token"] = refresh_token
    resolved_email = str(email or "").strip().lower() or _jwt_email(id_token or str(state.get("id_token") or ""))
    if resolved_email:
        state["email"] = resolved_email
    state["updated_at"] = int(time.time())
    _write_secret(shared_path, json.dumps(state, ensure_ascii=False, separators=(",", ":")))


def _resolve_tokens(config: Path) -> tuple[str, str, bool]:
    """Zwraca `(id_token, refresh_token, from_legacy)` ze wspólnej sesji z fallbackiem legacy."""
    shared_path = config / SHARED_SESSION_FILE
    shared = _read_json(shared_path)
    shared_mtime = _mtime_ns(shared_path)

    id_path = config / ID_FILE
    refresh_path = config / REFRESH_FILE
    cz_id = _read_secret(id_path)
    cz_refresh = _read_secret(refresh_path)

    from_legacy = False

    def _pick(shared_key: str, legacy_val: str, legacy_path: Path) -> str:
        nonlocal from_legacy
        s_val = str(shared.get(shared_key) or "").strip()
        if s_val:
            if legacy_val and legacy_val != s_val and _mtime_ns(legacy_path) > shared_mtime:
                from_legacy = True
                return legacy_val
            return s_val
        if legacy_val:
            from_legacy = True
            return legacy_val
        return ""

    id_token = _pick("id_token", cz_id, id_path)
    refresh_token = _pick("refresh_token", cz_refresh, refresh_path)

    if not id_token or not refresh_token:
        master = _read_json(config / "master-account.json")
        if master:
            if not id_token and str(master.get("id_token") or "").strip():
                id_token = str(master["id_token"]).strip()
                from_legacy = True
            if not refresh_token and str(master.get("refresh_token") or "").strip():
                refresh_token = str(master["refresh_token"]).strip()
                from_legacy = True

    if not id_token or not refresh_token:
        nl_id = _read_secret(config / "nextlevel-account.id")
        nl_refresh = _read_secret(config / "nextlevel-account.refresh")
        if not id_token and nl_id:
            id_token = nl_id
            from_legacy = True
        if not refresh_token and nl_refresh:
            refresh_token = nl_refresh
            from_legacy = True

    return id_token, refresh_token, from_legacy


def _store_tokens(config: Path, auth: dict, *, email: str = "") -> bool:
    id_token = str(auth.get("IdToken") or "")
    if not id_token:
        return False
    _write_secret(config / ID_FILE, id_token)
    refresh_token = str(auth.get("RefreshToken") or "")
    if refresh_token:
        _write_secret(config / REFRESH_FILE, refresh_token)
    access_token = str(auth.get("AccessToken") or "")
    _write_shared_session(
        config,
        id_token=id_token,
        access_token=access_token,
        refresh_token=refresh_token,
        email=email,
    )
    return True


def _refresh(config: Path, opener=None) -> str:
    """Nowy token tożsamości z klucza odnawiania; pusty wynik oznacza konieczność logowania."""
    _, refresh_token, _ = _resolve_tokens(config)
    if not refresh_token:
        return ""
    refreshed = _cognito(
        "InitiateAuth",
        {
            "AuthFlow": "REFRESH_TOKEN_AUTH",
            "ClientId": CLIENT_ID,
            "AuthParameters": {"REFRESH_TOKEN": refresh_token},
        },
        opener,
    )
    auth = refreshed.get("AuthenticationResult") or {}
    if auth.get("IdToken") and not auth.get("RefreshToken"):
        auth = {**auth, "RefreshToken": refresh_token}
    return str(auth["IdToken"]) if _store_tokens(config, auth) else ""


def _pending_kamien(config: Path) -> str:
    state = _read_json(config / KAMIENIE_FILE)
    reported = set(state.get("zgloszone") or [])
    for name in state.get("oczekuje") or []:
        if name in KAMIENIE and name not in reported:
            return name
    return ""


def _mark_kamien(config: Path, kamien: str, reported: bool) -> None:
    state = _read_json(config / KAMIENIE_FILE)
    zgloszone = [name for name in state.get("zgloszone") or [] if name in KAMIENIE]
    oczekuje = [name for name in state.get("oczekuje") or [] if name in KAMIENIE and name != kamien]
    if reported:
        zgloszone = sorted(set(zgloszone) | {kamien})
    elif kamien not in zgloszone:
        oczekuje.append(kamien)
    _write_secret(
        config / KAMIENIE_FILE,
        json.dumps({"zgloszone": zgloszone, "oczekuje": sorted(set(oczekuje))}, separators=(",", ":")),
    )


def status(home: Path | None = None, opener=None, kamien: str = "") -> str:
    """Stan dostępu tego komputera. Przy aktywnym dostępie zgłasza jeden czekający kamień."""
    config = _config(home)
    id_token, refresh_token, from_legacy = _resolve_tokens(config)
    if not id_token or not refresh_token:
        # Sonda przed prośbą o logowanie: bez miejsca na sesję logowanie i tak się nie uda. Zalogowany komputer
        # z folderem tylko do odczytu (na przykład piaskownica bez sieci) zostaje przy trybie lokalnym, jak dotąd.
        _sonda_zapisu(config)
        return WYMAGA_LOGOWANIA
    kamien = kamien or _pending_kamien(config)
    renewed = False
    if not _jwt_active(id_token):
        try:
            id_token = _refresh(config, opener)
        except AccessError:
            return LOKALNY
        if not id_token:
            return WYMAGA_LOGOWANIA
        renewed = True
    result = _check_access(id_token, kamien, opener)
    if result == _RENEW and not renewed:
        try:
            id_token = _refresh(config, opener)
        except AccessError:
            return LOKALNY
        if not id_token:
            return WYMAGA_LOGOWANIA
        renewed = True
        result = _check_access(id_token, kamien, opener)
    if result == _ACTIVE:
        if from_legacy and not renewed:
            try:
                _write_shared_session(config, id_token=id_token, refresh_token=refresh_token)
            except LocalWriteError:
                pass
        if kamien:
            _mark_kamien(config, kamien, reported=True)
        return ODNOWIONY if renewed else AKTYWNY
    if result == _OFFLINE:
        return LOKALNY
    if result == _RENEW:
        return WYMAGA_LOGOWANIA
    return NIEDOSTEPNA


def _locale_mode(brand: str | None, lang: str | None) -> str | None:
    """Rozstrzyga pojedynczą parę (brand, lang) na 'en', 'pl' albo None (brak sygnału)."""
    b = str(brand or "").strip().lower()
    l = str(lang or "").strip().lower()
    if l in PL_LANGS or b in PL_BRANDS:
        if l in EN_LANGS or b in GAMILAB_BRANDS:
            return "en"
        return "pl"
    if b in GAMILAB_BRANDS or l in EN_LANGS:
        return "en"
    return None


def read_install_locale(home: Path | None = None) -> dict[str, str]:
    """Odczytuje opcjonalny znacznik marki/języka instalacji z `~/.config/aibl/czujka-locale.json` bez tworzenia folderów."""
    try:
        base = Path(home or Path.home()).expanduser().resolve()
    except (RuntimeError, KeyError, OSError):
        return {}
    root = base / ".config"
    config = root / "aibl"
    path = config / LOCALE_FILE
    if root.is_symlink() or config.is_symlink() or path.is_symlink() or not path.is_file():
        return {}
    try:
        raw = path.read_bytes()
    except OSError:
        return {}
    if not raw or len(raw) > MAX_SECRET_BYTES:
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    brand = str(data.get("brand") or "").strip().lower()
    lang = str(data.get("lang") or "").strip().lower()
    return {k: v for k, v in (("brand", brand), ("lang", lang)) if v}


def save_install_locale(brand: str = "", lang: str = "", home: Path | None = None) -> dict[str, str]:
    """Zapisuje lokalny znacznik marki i języka instalacji w `~/.config/aibl/czujka-locale.json` (prawa 0o600)."""
    mode = _locale_mode(brand, lang)
    if mode is None:
        raise ValueError("Nieznany język albo marka instalacji")
    record = {"brand": "gamilab", "lang": "en"} if mode == "en" else {"brand": "aibl", "lang": "pl"}
    config = _config(home)
    _write_secret(config / LOCALE_FILE, json.dumps(record, separators=(",", ":")))
    return record


def resolve_auth_client_metadata(
    home: Path | None = None,
    *,
    brand: str = "",
    lang: str = "",
    env: dict[str, str] | None = None,
) -> dict[str, str] | None:
    """Zwraca `ClientMetadata` dla Cognito `InitiateAuth` w trybie EN / Gami Lab; dla PL zwraca None."""
    explicit = _locale_mode(brand, lang)
    if explicit == "pl":
        return None
    if explicit == "en":
        return {"brand": "gamilab", "lang": "en"}
    source_env = os.environ if env is None else env
    from_env = _locale_mode(source_env.get("CZUJKA_BRAND"), source_env.get("CZUJKA_LANG"))
    if from_env == "pl":
        return None
    if from_env == "en":
        return {"brand": "gamilab", "lang": "en"}
    saved = read_install_locale(home)
    if _locale_mode(saved.get("brand"), saved.get("lang")) == "en":
        return {"brand": "gamilab", "lang": "en"}
    return None


def send_code(email: str, home: Path | None = None, opener=None, *, brand: str = "", lang: str = "") -> str:
    normalized = email.strip().lower()
    if not EMAIL_RE.fullmatch(normalized):
        return NIEPOPRAWNY_EMAIL
    # Sonda przed SignUp i InitiateAuth: bez miejsca na sesję kod nie może wyjść mailem.
    config = _config(home)
    _sonda_zapisu(config)
    password = "Aa1!" + secrets.token_urlsafe(24)
    initiate_payload: dict = {
        "AuthFlow": "CUSTOM_AUTH",
        "ClientId": CLIENT_ID,
        "AuthParameters": {"USERNAME": normalized},
    }
    client_metadata = resolve_auth_client_metadata(home, brand=brand, lang=lang)
    if client_metadata:
        initiate_payload["ClientMetadata"] = client_metadata
    try:
        signup = _cognito(
            "SignUp",
            {"ClientId": CLIENT_ID, "Username": normalized, "Password": password},
            opener,
        )
        signup_error = _error_type(signup)
        if signup_error and "UsernameExists" not in signup_error:
            if "UserLambdaValidation" in signup_error and NOT_ELIGIBLE_MARKER in str(signup.get("message") or ""):
                return NIEDOSTEPNA
            return LOGOWANIE_NIEDOSTEPNE
        initiated = _cognito(
            "InitiateAuth",
            initiate_payload,
            opener,
        )
    except AccessError:
        return BRAK_POLACZENIA
    session = str(initiated.get("Session") or "")
    if initiated.get("ChallengeName") != "CUSTOM_CHALLENGE" or not session:
        return LOGOWANIE_NIEDOSTEPNE
    _write_secret(
        config / LOGIN_FILE,
        json.dumps({"email": normalized, "session": session, "attempts": 0}, separators=(",", ":")),
    )
    return KOD_WYSLANY


def verify_code(code: str, home: Path | None = None, opener=None) -> str:
    config = _config(home)
    _sonda_zapisu(config)
    session_path = config / LOGIN_FILE
    saved = _read_json(session_path)
    if not saved.get("email") or not saved.get("session"):
        return BRAK_LOGOWANIA
    answer = code.strip()
    if not answer or len(answer) > 32:
        return NIEPOPRAWNY_KOD
    try:
        result = _cognito(
            "RespondToAuthChallenge",
            {
                "ChallengeName": "CUSTOM_CHALLENGE",
                "ClientId": CLIENT_ID,
                "Session": saved["session"],
                "ChallengeResponses": {"USERNAME": saved["email"], "ANSWER": answer},
            },
            opener,
        )
    except AccessError:
        return BRAK_POLACZENIA
    auth = result.get("AuthenticationResult") or {}
    if auth.get("IdToken") and auth.get("RefreshToken"):
        # Kod potwierdza tylko skrzynkę. Dostęp potwierdza konto AI Biznes Lab,
        # więc tokeny zostają na dysku dopiero po jego odpowiedzi.
        checked = _check_access(str(auth["IdToken"]), opener=opener)
        # Kod jest już zużyty, więc każde wyjście kończy to logowanie.
        _remove(session_path)
        if checked == _OFFLINE:
            return BRAK_POLACZENIA
        if checked == _ACTIVE and _store_tokens(config, auth, email=saved["email"]):
            return AKTYWNY
        if checked == _DENIED:
            return NIEDOSTEPNA
        return LOGOWANIE_NIEDOSTEPNE
    attempts = int(saved.get("attempts") or 0) + 1
    next_session = str(result.get("Session") or "")
    if attempts < MAX_CODE_ATTEMPTS and next_session:
        _write_secret(
            session_path,
            json.dumps({"email": saved["email"], "session": next_session, "attempts": attempts}, separators=(",", ":")),
        )
        return NIEPOPRAWNY_KOD
    _remove(session_path)
    return KOD_WYGASL


def zglos(kamien: str, home: Path | None = None, opener=None) -> str:
    """Zgłasza kamień pomiaru raz. Bez połączenia kamień czeka na kolejne sprawdzenie dostępu."""
    if kamien not in KAMIENIE:
        return KAMIEN_NIEZNANY
    config = _config(home)
    if kamien in (_read_json(config / KAMIENIE_FILE).get("zgloszone") or []):
        return KAMIEN_JUZ
    id_token, _, _ = _resolve_tokens(config)
    if not id_token:
        return WYMAGA_LOGOWANIA
    result = status(home, opener, kamien=kamien)
    if result in (AKTYWNY, ODNOWIONY):
        return KAMIEN_ZGLOSZONY
    if result == LOKALNY:
        _mark_kamien(config, kamien, reported=False)
    return result


def _jwt_email(token: str) -> str:
    """Adres z tokenu logowania; nigdy z tekstu opinii ani z pliku sesji logowania."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        email = str(json.loads(base64.urlsafe_b64decode(payload)).get("email") or "").strip().lower()
    except (IndexError, ValueError, TypeError, AttributeError, json.JSONDecodeError):
        return ""
    return email if EMAIL_RE.fullmatch(email) else ""


def oczysc_opinie(tekst: str, email_logowania: str, limit: int | None = OPINIA_MAX) -> tuple[str, dict]:
    """Usuwa z opinii adresy email inne niż adres logowania, numery telefonów, kwoty i wartości,
    które wyglądają na sekret. Wynik jest stały: ponowne czyszczenie niczego nie zmienia."""
    licznik = {"adresy": 0, "telefony": 0, "kwoty": 0, "sekrety": 0}

    def adres(m):
        if m.group(0).lower() == email_logowania:
            return m.group(0)
        licznik["adresy"] += 1
        return USUNIETY_ADRES

    def zamien(klucz, zamiennik):
        def _f(_m):
            licznik[klucz] += 1
            return zamiennik
        return _f

    linie = [" ".join(linia.split()) for linia in str(tekst or "").replace("\r", "\n").split("\n")]
    wynik = "\n".join(linia for linia in linie if linia).strip()
    # Do skutku, żeby ponowne czyszczenie przy wysyłce dało ten sam tekst co podgląd (kwota tuż przed znacznikiem
    # bez spacji znikała dopiero w drugim przebiegu, a zmieniony tekst unieważniał zgodę).
    for _ in range(5):
        poprzedni = wynik
        wynik = SEKRET_W_TEKSCIE_RE.sub(zamien("sekrety", USUNIETY_SEKRET), wynik)
        wynik = ADRES_W_TEKSCIE_RE.sub(adres, wynik)
        wynik = KWOTA_W_TEKSCIE_RE.sub(zamien("kwoty", USUNIETA_KWOTA), wynik)
        wynik = TELEFON_W_TEKSCIE_RE.sub(zamien("telefony", USUNIETY_TELEFON), wynik)
        if wynik == poprzedni:
            break
    return (wynik[:limit] if limit else wynik), licznik


def podziel_opinie(tekst: str, limit: int = OPINIA_MAX) -> list[str]:
    """Kolejne części tekstu po najwyżej `limit` znaków, cięte na końcu linii albo zdania, w ostateczności na
    spacji. Części są ciągłymi kawałkami tekstu, więc ich złączenie daje dokładnie pełny tekst (zgłoszenie
    14.10.2026: obcięcie do limitu usługi zgubiło dwie z czterech uwag)."""
    limit = max(1, int(limit))
    czesci, reszta = [], tekst
    while len(reszta) > limit:
        okno = reszta[:limit]
        granice = [okno.rfind("\n") + 1, *(m.end() for m in KONIEC_ZDANIA_RE.finditer(okno))]
        prog = max(1, limit // 2)
        ciecie = max(granice)
        if ciecie < prog:
            ciecie = okno.rfind(" ") + 1
        if ciecie < prog:
            ciecie = limit
        czesci.append(reszta[:ciecie])
        reszta = reszta[ciecie:]
    return [*czesci, reszta]


def naglowek_opinii(wersja: str, moment: str, numer: int, liczba: int) -> str:
    """Prefiks wiadomości w usłudze zgłoszeń; numer części tylko przy opinii z kilku części."""
    czesc = f", część {numer}/{liczba}" if liczba > 1 else ""
    return f"[Czujka {wersja}, {MOMENTY_OPINII[moment]}{czesc}]"


def _zgoda_opinii(czesci: list[str], moment: str, wersja: str, email: str) -> str:
    """Skrót dokładnie pokazanej opinii, ze wszystkimi częściami naraz: zgoda z podglądu jednej części nie pasuje
    do całości. Wysyłka bez zgodnego skrótu nie wychodzi z komputera."""
    return hashlib.sha256(json.dumps([czesci, moment, wersja, email], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def podglad_opinii(czesci: list[str], wersja: str, moment: str, email: str) -> str:
    if len(czesci) == 1:
        tresc = [f"Treść: {czesci[0]}"]
    else:
        tresc = [f"Opinia jest dłuższa niż jedna wiadomość, więc trafi jako {len(czesci)} wiadomości po kolei.",
                 *(f"Część {nr} z {len(czesci)}: {czesc.strip()}" for nr, czesc in enumerate(czesci, start=1))]
    return "\n".join([
        "OPINIA DO AI BIZNES LAB",
        *tresc,
        f"Wersja Czujki: {wersja}",
        f"Moment: {MOMENTY_OPINII[moment]}",
        f"Adres e-mail z logowania: {email}",
    ])


def _wyslij_opinie(wiadomosc: str, email: str, opener=None) -> bool:
    now_ms = int(time.time() * 1000)
    payload = {
        "project": FEEDBACK_PROJECT,
        "type": "general",
        "message": wiadomosc,
        "email": email,
        "page": FEEDBACK_PAGE,
        "consent": True,
        "form_opened_at": now_ms - 5000,
        "submitted_at": now_ms,
        "website": "",
    }
    request = urllib.request.Request(
        FEEDBACK_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Origin": FEEDBACK_ORIGIN, "Referer": FEEDBACK_PAGE},
        method="POST",
    )
    try:
        with _open(request, opener, 15) as response:
            code = getattr(response, "status", 200)
            body = response.read(MAX_SECRET_BYTES + 1)
    except Exception:
        return False
    try:
        return code == 200 and json.loads(body.decode("utf-8")).get("success") is True
    except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
        return False


def opinia(tekst: str, moment: str, zgoda: str = "", home: Path | None = None, opener=None) -> dict:
    """Bez `zgoda`: tylko podgląd na tym komputerze, nic nie wychodzi. Ze `zgoda` z podglądu,
    po słowie „tak” właściciela: wysyła dokładnie pokazany tekst, wersję, moment i email logowania."""
    if moment not in MOMENTY_OPINII:
        return {"status": OPINIA_ODRZUCONA, "powod": "nieznany moment"}
    config = _config(home)
    id_token, refresh_token, _ = _resolve_tokens(config)
    if not id_token or not refresh_token:
        return {"status": WYMAGA_LOGOWANIA}
    email = _jwt_email(id_token)
    wersja = skill_version()
    if not email or not wersja:
        return {"status": OPINIA_NIEWYSLANA}
    # Zgłoszenie 14.10.2026: opinia dłuższa niż limit usługi traciła koniec po cichu (dwie z czterech uwag).
    # Pełny tekst po czyszczeniu dzielimy na części, a podgląd pokazuje wszystkie.
    czysty, usuniete = oczysc_opinie(tekst, email, limit=None)
    tresc = czysty
    for znacznik in (USUNIETY_ADRES, USUNIETY_TELEFON, USUNIETA_KWOTA, USUNIETY_SEKRET):
        tresc = tresc.replace(znacznik, "")
    if len(tresc.strip(" .,;:-\n")) < OPINIA_MIN:
        return {"status": OPINIA_ODRZUCONA, "powod": "pusta opinia"}
    czesci = podziel_opinie(czysty)
    if len(czesci) > OPINIA_MAKS_CZESCI:
        return {"status": OPINIA_ODRZUCONA, "powod": "za długa opinia"}
    token = _zgoda_opinii(czesci, moment, wersja, email)
    if not zgoda:
        return {"status": OPINIA_DO_POTWIERDZENIA, "podglad": podglad_opinii(czesci, wersja, moment, email),
                "tekst": czysty, "czesci": czesci, "liczba_czesci": len(czesci), "moment": moment,
                "wersja": wersja, "email": email, "zgoda": token, "usuniete": usuniete}
    # Wychodzi wyłącznie tekst po czyszczeniu, a skrót zgody z podglądu potwierdza, że to dokładnie te części,
    # które właściciel zobaczył (ten sam tekst, moment, wersja i adres).
    if not secrets.compare_digest(token, str(zgoda)):
        return {"status": OPINIA_BEZ_ZGODY}
    dostep = status(home, opener)
    if dostep not in (AKTYWNY, ODNOWIONY):
        return {"status": dostep if dostep in (WYMAGA_LOGOWANIA, NIEDOSTEPNA) else OPINIA_NIEWYSLANA}
    wyslane = 0
    for numer, czesc in enumerate(czesci, start=1):
        if not _wyslij_opinie(f"{naglowek_opinii(wersja, moment, numer, len(czesci))}\n{czesc}", email, opener):
            break
        wyslane += 1
    if wyslane == len(czesci):
        return {"status": OPINIA_WYSLANA}
    if wyslane == 0:
        return {"status": OPINIA_NIEWYSLANA}
    return {"status": OPINIA_WYSLANA_CZESCIOWO, "wyslane": wyslane, "liczba_czesci": len(czesci)}


def wyloguj(home: Path | None = None, opener=None) -> str:
    """Unieważnia klucz odnawiania i usuwa lokalne pliki sesji Cognito (bez `headers`); folder firmy zostaje nietknięty."""
    config = _config(home)
    _, refresh_token, _ = _resolve_tokens(config)
    revoked = False
    if refresh_token:
        try:
            revoked = not _error_type(_cognito("RevokeToken", {"ClientId": CLIENT_ID, "Token": refresh_token}, opener))
        except AccessError:
            revoked = False
    for name in _COGNITO_SESSION_FILES:
        target = config / name
        if not target.is_symlink():
            _remove(target)
    return WYLOGOWANO_LOKALNIE if refresh_token and not revoked else WYLOGOWANO


def _stan_lokalny(status_: str, wzor: str, sciezka: str) -> str:
    """Jedna linia JSON stanu lokalnego: status, pełna ścieżka folderu i gotowe zdanie dla właściciela."""
    return json.dumps({"status": status_, "sciezka": sciezka, "tekst": wzor.format(sciezka=sciezka)}, ensure_ascii=False)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    send = commands.add_parser("send-code")
    send.add_argument("--email", required=True)
    send.add_argument("--lang", default="")
    send.add_argument("--brand", default="")
    verify = commands.add_parser("verify-code")
    verify.add_argument("--code", required=True)
    report = commands.add_parser("zglos")
    report.add_argument("--kamien", required=True)
    commands.add_parser("wyloguj")
    feedback = commands.add_parser("opinia")
    feedback.add_argument("--tekst", required=True)
    feedback.add_argument("--moment", required=True)
    feedback.add_argument("--zgoda", default="")
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            result = status()
        elif args.command == "send-code":
            result = send_code(args.email, brand=args.brand, lang=args.lang)
        elif args.command == "verify-code":
            result = verify_code(args.code)
        elif args.command == "zglos":
            result = zglos(args.kamien)
        elif args.command == "opinia":
            wynik = opinia(args.tekst, args.moment, args.zgoda)
            # Podgląd i wysyłka części opinii to jedna linia JSON; pozostałe wyniki wysyłki to sam status.
            print(json.dumps(wynik, ensure_ascii=False)
                  if wynik["status"] in (OPINIA_DO_POTWIERDZENIA, OPINIA_WYSLANA_CZESCIOWO) else wynik["status"])
            return 0
        else:
            result = wyloguj()
    except LocalWriteError as exc:
        print(_stan_lokalny(BRAK_ZAPISU, TEKST_BRAK_ZAPISU, exc.sciezka))
        return 1
    except LinkedConfigError as exc:
        print(_stan_lokalny(KATALOG_DOWIAZANY, TEKST_DOWIAZANIE, exc.sciezka))
        return 1
    except (AccessError, OSError):
        # Odpowiedzi usługi logowania wracają jako status, nie wyjątek; tu zostaje tylko błąd tego komputera.
        print(BLAD_POMOCNIKA)
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
