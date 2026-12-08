#!/usr/bin/env python3
"""Czujka dla zespołu: wspólna mapa procesów firmy z kilku komputerów, bez wglądu AI Biznes Lab w treść.

Decyzja Mirka 22.10.2026 („nie wstrzymywalem, chcialem zrobic opcje czujki dal zepospolu - i najpierw
przetestowac u nas”, wpis `### 2026-10-22 | @produkt | Czujka dla zespołu: budujemy i najpierw testujemy u nas`).
Faza testu: tylko nasza firma. Zespół zakłada wyłącznie konto z listy usługi (`CZUJKA_ZESPOL_WLASCICIELE`);
konto spoza listy dostaje od usługi 403 `faza_testu`, a pomocnik zamienia je na `ZESPÓŁ_NIEDOSTĘPNY`.
Czujka Team w `/nextlevel` (decyzja Mirka 05.11.2026, projekt `docs/CZUJKA_TEAM_NEXTLEVEL_2026-11.md`): po wydaniu
stosu z tabelą członków programu zespół zakłada także konto z aktywnym dostępem do AI Biznes Lab - Next Level; inne
konto dostaje 403 `brak_dostepu_nextlevel` (`BRAK_DOSTĘPU_NEXT_LEVEL`), a po końcu dostępu właściciela zapisy zespołu
dostają 409 `dostep_zakonczony` (`DOSTĘP_WŁAŚCICIELA_ZAKOŃCZONY`). Skill `/nextlevel` woła ten pomocnik ze swoim
tokenem logowania przez `uzyj_tokenu`, bez drugiego logowania do Czujki. Bez zespołu
na tym komputerze żadna komenda poza `zaloz` i `dolacz` z poprawnym kodem nie łączy się z usługą, a pomocnik bez adresu
usługi (`ZESPOL_API` puste) odpowiada `ZESPÓŁ_NIEDOSTĘPNY` i nic nie wysyła.

Model prywatności (karta produktu, sekcja „Czujka dla zespołu”):
1. Klucz zespołu (32 losowe bajty) powstaje na komputerze właściciela i nigdy nie trafia do AI Biznes Lab.
   Osoba z zespołu dostaje go od właściciela poza nami, w kodzie zespołu, jak hasło do sieci Wi-Fi.
2. Z mapy osoby wychodzi wyłącznie skrót: nazwy procesów z listy Czujki, obszar, stan i procent, nowe procesy
   z nazwą i obszarem oraz podpis osoby wybrany przez nią samą. Bez plików, ścieżek, dowodów, osób i rozmowy.
3. Skrót jest szyfrowany na komputerze osoby (szyfr strumieniowy z HMAC-SHA256 w trybie licznika, potem podpis
   HMAC-SHA256 całości: szyfruj, potem podpisz), więc usługa przechowuje wyłącznie nieczytelne bajty.
4. Do odczytu usługa dostaje żeton odczytu wyprowadzony z klucza jednokierunkowo (HMAC). Z żetonu nie da się
   odtworzyć klucza szyfru ani klucza podpisu, a usługa trzyma tylko skrót SHA-256 żetonu.
5. Usługa widzi wyłącznie metadane z listy `METADANE_USLUGI`.

Tylko biblioteka standardowa. Pomocnik nie czyta folderu firmy poza `czujka/mapa.json` i nie zapisuje niczego
poza `czujka/zespol/` w folderze firmy oraz plikiem `~/.config/aibl/czujka-zespol.json` z prawami 0600.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import importlib.util
import json
import math
import re
import secrets
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Adres usługi zespołu: wyjście `AdresUslugi` stosu `czujka-zespol-prod` (wydany 22.10.2026, wpisany w wydaniu 0.1.30
# po OK Mirka na kartę 393). Faza testu: zespół zakłada tylko konto z listy usługi, inne konta dostają `ZESPÓŁ_NIEDOSTĘPNY`.
ZESPOL_API = "https://gyb1usi2y1.execute-api.eu-central-1.amazonaws.com"

WERSJA_KOPERTY = "czz1"
CONTRACT_SKROTU = "czujka_zespol_mapa_v1"
CONTRACT_LOKALNY = "czujka_zespol_lokalnie_v1"
PLIK_LOKALNY = "czujka-zespol.json"
FOLDER_ZESPOLU = "zespol"
PREFIKS_KODU = "CZZ1-"
NAGLOWEK_ODCZYTU = "X-Czujka-Odczyt"
SESJA_RE = re.compile(r"^[A-Za-z0-9_-]{43}$")
MAKS_KOPERTY = 65_536
MAKS_ODPOWIEDZI = 2_000_000
MAKS_ETYKIETY = 40
ZESPOL_ID_RE = re.compile(r"^[a-z2-7]{26}$")
CZLONEK_ID_RE = re.compile(r"^[0-9a-f]{16}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ETYKIETA_RE = re.compile(r"^[0-9A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż .]{1,40}$")

# Wszystko, co usługa AI Biznes Lab widzi o zespole. Ta lista stoi w karcie produktu i w informacji o prywatności.
METADANE_USLUGI = (
    "identyfikator zespołu (losowy)",
    "które konta z puli kont AI Biznes Lab są w którym zespole i które konto jest właścicielem",
    "skrót SHA-256 adresu e-mail zaproszonej osoby (bez soli, więc znany adres da się dopasować)",
    "daty: założenia zespołu, zaproszenia, dołączenia i ostatniego wysłania mapy",
    "rozmiar zaszyfrowanej mapy w bajtach",
    "numer wersji Czujki",
    "skrót SHA-256 żetonu odczytu",
    "skrót SHA-256 żetonu sesji panelu admina z datą wygaśnięcia (15 minut)",
    "data wstrzymania zespołu",
    "adres e-mail właściciela zespołu założonego z dostępem do AI Biznes Lab - Next Level, żeby sprawdzać, czy dostęp trwa",
)

# Statusy: jedyna linia wyniku komendy.
NIEDOSTEPNY = "ZESPÓŁ_NIEDOSTĘPNY"
WYMAGA_LOGOWANIA = "WYMAGA_LOGOWANIA"
ZALOZONY = "ZESPÓŁ_ZAŁOŻONY"
ZAPROSZONO = "ZAPROSZENIE_ZAPISANE"
DOLACZONO = "DOŁĄCZONO_DO_ZESPOŁU"
WYSLANO = "MAPA_WYSŁANA"
POBRANO = "MAPA_ZESPOŁU_GOTOWA"
BRAK_ZESPOLU = "BRAK_ZESPOŁU"
BRAK_MAPY = "BRAK_MAPY"
ZLY_KOD = "NIEPOPRAWNY_KOD_ZESPOŁU"
ZLA_ETYKIETA = "NIEPOPRAWNY_PODPIS"
ZLY_EMAIL = "NIEPOPRAWNY_EMAIL"
ODMOWA = "ODMOWA_USŁUGI"
BRAK_POLACZENIA = "BRAK_POŁĄCZENIA"
OPUSZCZONO = "ZESPÓŁ_OPUSZCZONY"
USUNIETO_ZESPOL = "ZESPÓŁ_USUNIĘTY"
USUNIETO_OSOBE = "OSOBA_USUNIĘTA"
NOWY_KLUCZ = "NOWY_KLUCZ_ZESPOŁU"
WLASCICIEL_ZOSTAJE = "WŁAŚCICIEL_ZOSTAJE"
TYLKO_WLASCICIEL = "TYLKO_WŁAŚCICIEL"
BRAK_ZAPISU = "BRAK_ZAPISU_LOKALNIE"
BLAD_POMOCNIKA = "BŁĄD_POMOCNIKA"
WSTRZYMANY = "ZESPÓŁ_WSTRZYMANY"
BRAK_ZAPROSZENIA = "BRAK_ZAPROSZENIA"
JEST_W_ZESPOLE = "OSOBA_JUŻ_W_ZESPOLE"
LIMIT_OSOB = "LIMIT_OSÓB"
LIMIT_ZESPOLOW = "LIMIT_ZESPOŁÓW"
NIEJEDNOZNACZNE = "ZNAKI_NIEJEDNOZNACZNE"
BRAK_OSOBY = "BRAK_OSOBY"
STARY_KOD = "KOD_NIEAKTUALNY"
WYLACZONY = "ZESPÓŁ_WYŁĄCZONY"
PANEL_GOTOWY = "PANEL_GOTOWY"
KOD = "KOD_ZESPOŁU"
BRAK_DOSTEPU_NL = "BRAK_DOSTĘPU_NEXT_LEVEL"
DOSTEP_ZAKONCZONY = "DOSTĘP_WŁAŚCICIELA_ZAKOŃCZONY"

TEKSTY = {
    NIEDOSTEPNY: "Czujka dla zespołu jest teraz w teście w AI Biznes Lab i jeszcze nie działa u innych firm. "
                 "Twoja mapa działa jak dotąd.",
    ZALOZONY: "Zespół jest założony. Klucz zespołu powstał na Twoim komputerze i zostaje u Ciebie.",
    ZAPROSZONO: "Zaproszenie jest zapisane. Przekaż tej osobie kod zespołu sam, na przykład w rozmowie albo w "
                "komunikatorze. My go nie dostajemy i nie wyślemy go za Ciebie.",
    DOLACZONO: "Jesteś w zespole. Twoja mapa zostanie wysłana w zaszyfrowanej postaci, której nie odczytamy.",
    WYSLANO: "Twoja mapa jest wysłana do zespołu w zaszyfrowanej postaci.",
    POBRANO: "Mapa zespołu jest gotowa. Pokazuje procesy z map wszystkich osób w zespole.",
    BRAK_ZESPOLU: "Na tym komputerze nie ma jeszcze zespołu. Właściciel firmy zakłada go zdaniem „załóż zespół”.",
    BRAK_MAPY: "Najpierw potrzebna jest Twoja mapa firmy. Uruchom Czujkę (w Claude Code /czujka, w Codex $czujka) i zrób "
               "mapę.",
    ZLY_KOD: "Ten kod zespołu jest niepełny. Poproś właściciela o kod jeszcze raz i wklej go w całości.",
    ZLA_ETYKIETA: "Podpis może mieć najwyżej 40 liter, cyfr albo spacji, na przykład imię albo dział.",
    ZLY_EMAIL: "Ten adres wygląda na niepełny. Sprawdź, czy jest w nim znak @ i domena.",
    ODMOWA: "Usługa zespołu nie przyjęła tej prośby. Twoja mapa na komputerze jest bez zmian.",
    BRAK_POLACZENIA: "Nie udało się połączyć z usługą zespołu. Spróbuj za chwilę. Twoja mapa jest bez zmian.",
    OPUSZCZONO: "Wyszedłeś z zespołu. Twoja zaszyfrowana mapa została usunięta z usługi, a klucz z tego komputera. "
                "Kto ma kod zespołu, nadal czyta mapy, dopóki właściciel nie zmieni klucza.",
    USUNIETO_ZESPOL: "Zespół jest usunięty. Usługa skasowała wszystkie zaszyfrowane mapy i listę osób.",
    USUNIETO_OSOBE: "Ta osoba nie jest już w zespole. Zmień teraz klucz zespołu zdaniem „zmień klucz zespołu”, "
                    "bo stary kod nadal otwiera mapy.",
    NOWY_KLUCZ: "Klucz zespołu jest nowy. Stare mapy zostały skasowane, a stary kod już nic nie otwiera. Przekaż nowy kod "
                "osobom, które zostają w zespole. Każda z nich pisze „dołącz do zespołu” z nowym kodem i wysyła mapę.",
    WLASCICIEL_ZOSTAJE: "Jesteś właścicielem tego zespołu. Żeby go zakończyć, napisz „usuń zespół”.",
    TYLKO_WLASCICIEL: "To może zrobić tylko właściciel zespołu.",
    BRAK_ZAPISU: "Czujka nie może zapisać klucza zespołu na tym komputerze. Usługa nic nie zachowała.",
    BLAD_POMOCNIKA: "Czujka nie mogła tego zrobić na tym komputerze. Twoja mapa jest bez zmian.",
    WYMAGA_LOGOWANIA: "Najpierw zaloguj się do Czujki: uruchom ją (w Claude Code /czujka, w Codex $czujka) i podaj "
                      "adres e-mail. Potem napisz to zdanie jeszcze raz.",
    NIEJEDNOZNACZNE: "Te znaki pasują do więcej niż jednej osoby. Podaj więcej znaków z nawiasu przy podpisie.",
    BRAK_OSOBY: "Nie ma w zespole osoby o tych znakach.",
    STARY_KOD: "Ten kod zespołu już nie otwiera map albo ten komputer nie jest już w zespole. Poproś właściciela o "
               "aktualny kod i napisz „dołącz do zespołu” z nowym kodem.",
    WYLACZONY: "Czujka dla zespołu jest teraz wyłączona w AI Biznes Lab. Twoja mapa działa jak dotąd.",
    BRAK_ZAPROSZENIA: "Ten kod nie otwiera zespołu dla tego konta. Poproś właściciela o zaproszenie na adres, którym "
                      "logujesz się do Czujki, i o aktualny kod zespołu.",
    JEST_W_ZESPOLE: "Ta osoba już jest w zespole.",
    LIMIT_OSOB: "W zespole jest już 10 osób i zaproszeń. Usuń kogoś albo cofnij zaproszenie, żeby zaprosić nową osobę.",
    LIMIT_ZESPOLOW: "Masz już 3 zespoły, więcej nie da się założyć.",
    WSTRZYMANY: "Zespół jest wstrzymany. Wznawia go właściciel w panelu zespołu. Mapa zespołu zostaje do odczytu, nowe "
                "mapy i osoby nie wchodzą. Twoja mapa na komputerze jest bez zmian.",
    PANEL_GOTOWY: "Panel zespołu otwiera się w przeglądarce. Działa 15 minut, potem otwórz go jeszcze raz zdaniem "
                  "„zarządzaj zespołem”.",
    KOD: "To jest kod Waszego zespołu. Przekaż go osobie z zespołu sam, na przykład w rozmowie. My go nie dostajemy.",
    BRAK_DOSTEPU_NL: "Zespół w Czujce zakłada osoba z aktywnym dostępem do AI Biznes Lab - Next Level. To konto go nie "
                     "ma. Jeśli jesteś w programie, zaloguj się adresem użytym przy zakupie. Twoja mapa działa jak dotąd.",
    DOSTEP_ZAKONCZONY: "Dostęp właściciela zespołu do AI Biznes Lab - Next Level się zakończył. Mapa zespołu zostaje do "
                       "odczytu, nowe mapy, zaproszenia i osoby nie wchodzą. Twoja mapa na komputerze jest bez zmian.",
}


class BladKoperty(ValueError):
    """Koperta uszkodzona, podmieniona albo zaszyfrowana innym kluczem."""


def _b64(dane: bytes) -> str:
    return base64.urlsafe_b64encode(dane).decode("ascii").rstrip("=")


def _z_b64(tekst: str) -> bytes:
    if not isinstance(tekst, str) or not re.fullmatch(r"[A-Za-z0-9_-]*", tekst):
        raise BladKoperty("znaki")
    return base64.urlsafe_b64decode(tekst + "=" * (-len(tekst) % 4))


def _hmac(klucz: bytes, dane: bytes) -> bytes:
    return hmac.new(klucz, dane, hashlib.sha256).digest()


def klucze(klucz_zespolu: bytes) -> dict:
    """Trzy klucze z jednego klucza zespołu. `odczyt` dostaje usługa, pozostałe nie wychodzą z komputera."""
    if len(klucz_zespolu) != 32:
        raise BladKoperty("klucz")
    return {
        "szyfr": _hmac(klucz_zespolu, b"czujka-zespol/v1/szyfr"),
        "podpis": _hmac(klucz_zespolu, b"czujka-zespol/v1/podpis"),
        "odczyt": _hmac(klucz_zespolu, b"czujka-zespol/v1/odczyt"),
    }


def weryfikator(klucz_zespolu: bytes) -> str:
    """Skrót SHA-256 żetonu odczytu, jedyna rzecz o kluczu, którą usługa przechowuje."""
    return hashlib.sha256(klucze(klucz_zespolu)["odczyt"]).hexdigest()


def _strumien(klucz_szyfru: bytes, nonce: bytes, dlugosc: int) -> bytes:
    bloki = [_hmac(klucz_szyfru, nonce + i.to_bytes(8, "big")) for i in range((dlugosc + 31) // 32)]
    return b"".join(bloki)[:dlugosc]


def _do_podpisu(aad: bytes, nonce: bytes, szyfrogram: bytes) -> bytes:
    return WERSJA_KOPERTY.encode() + len(aad).to_bytes(4, "big") + aad + nonce + szyfrogram


def szyfruj(klucz_zespolu: bytes, tresc: bytes, aad: str, nonce: bytes | None = None) -> dict:
    k = klucze(klucz_zespolu)
    nonce = nonce or secrets.token_bytes(16)
    szyfrogram = bytes(a ^ b for a, b in zip(tresc, _strumien(k["szyfr"], nonce, len(tresc))))
    tag = _hmac(k["podpis"], _do_podpisu(aad.encode("utf-8"), nonce, szyfrogram))
    return {"v": WERSJA_KOPERTY, "n": _b64(nonce), "c": _b64(szyfrogram), "t": _b64(tag)}


def odszyfruj(klucz_zespolu: bytes, koperta: dict, aad: str) -> bytes:
    """Najpierw podpis, potem odszyfrowanie. Zły klucz, podmiana bajtów albo inny zespół dają `BladKoperty`."""
    if not isinstance(koperta, dict) or koperta.get("v") != WERSJA_KOPERTY:
        raise BladKoperty("wersja")
    nonce, szyfrogram, tag = (_z_b64(str(koperta.get(x) or "")) for x in ("n", "c", "t"))
    if len(nonce) != 16 or len(tag) != 32:
        raise BladKoperty("format")
    k = klucze(klucz_zespolu)
    if not hmac.compare_digest(_hmac(k["podpis"], _do_podpisu(aad.encode("utf-8"), nonce, szyfrogram)), tag):
        raise BladKoperty("podpis")
    return bytes(a ^ b for a, b in zip(szyfrogram, _strumien(k["szyfr"], nonce, len(szyfrogram))))


def aad_mapy(zespol_id: str, czlonek_id: str) -> str:
    """Dane powiązane z kopertą: usługa nie przełoży mapy jednej osoby pod drugą ani do innego zespołu."""
    return f"czujka-zespol|{zespol_id}|{czlonek_id}"


def kod_zespolu(zespol_id: str, klucz_zespolu: bytes) -> str:
    """Kod do przekazania osobie z zespołu poza AI Biznes Lab: zespół, klucz i cztery bajty sumy kontrolnej."""
    surowe = zespol_id.encode("ascii") + klucz_zespolu
    surowe += hashlib.sha256(surowe).digest()[:4]
    return PREFIKS_KODU + base64.b32encode(surowe).decode("ascii").rstrip("=")


def czytaj_kod(kod: str) -> tuple[str, bytes]:
    tekst = re.sub(r"\s+", "", str(kod or "")).upper()
    if not tekst.startswith(PREFIKS_KODU):
        raise BladKoperty("prefiks")
    try:
        surowe = base64.b32decode(tekst[len(PREFIKS_KODU):] + "=" * (-len(tekst[len(PREFIKS_KODU):]) % 8))
    except (ValueError, TypeError) as exc:
        raise BladKoperty("kod") from exc
    if len(surowe) != 26 + 32 + 4 or hashlib.sha256(surowe[:-4]).digest()[:4] != surowe[-4:]:
        raise BladKoperty("suma")
    zespol_id = surowe[:26].decode("ascii")
    if not ZESPOL_ID_RE.fullmatch(zespol_id):
        raise BladKoperty("zespol")
    return zespol_id, surowe[26:58]


# Opis narzędzia AI zamiast nazwy procesu (test zespołu 04.11.2026: na mapie Magdy „Użyj, gdy użytkownik pyta o …”,
# „Lookup klienta w SalesCRM”, „Ghost, draft wiadomości”). Ta sama miara co `opis_narzedzia_ai` w czujka_klient.py;
# tutaj działa na mapie zbudowanej starszą wersją, zanim mapa wyjdzie do zespołu.
_OGONKI = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
_OPIS_AI_RE = re.compile(r"^(uzyj|use|uruchom|wywolaj)\b|uzytkowni\w*\s+(pyta|prosi|mowi|chce|wpisze)"
                         r"|\b(draft\w*|lookup|ghost)\b")
_NAZWA_PRODUKTU_RE = re.compile(r"\b[A-Z][a-z]+[A-Z]{2,}")
_MYSLNIK_OPISU_RE = re.compile(r"\s[—–]\s")
_URWANY_OPIS_RE = re.compile(r"\s(i|w|z|oraz|na|do|o|lub|albo|a)$")


def opis_narzedzia_ai(nazwa: str) -> bool:
    n = str(nazwa or "")
    proste = n.translate(_OGONKI).lower()
    return bool(_OPIS_AI_RE.search(proste) or _NAZWA_PRODUKTU_RE.search(n)
                or _URWANY_OPIS_RE.search(proste.rstrip(" ,:;.")))


def nazwa_spoza(nazwa: str) -> str:
    """Nazwa procesu spoza listy do wysłania zespołowi: część przed myślnikiem opisu, pusta dla opisu narzędzia AI."""
    n = _MYSLNIK_OPISU_RE.split(str(nazwa or ""), 1)[0].strip(" ,:;.")
    return "" if not n or opis_narzedzia_ai(n) else n


def skrot_mapy(mapa: dict, etykieta: str) -> dict:
    """Jedyna treść, która opuszcza komputer, i to wyłącznie zaszyfrowana. Bez plików, dowodów, osób i rozmowy."""
    pokrycie = mapa.get("pokrycie") or {}
    obszary = {
        str(oid): {"nazwa": str(o.get("nazwa") or ""), "procent": float(o.get("procent") or 0.0),
                   "znane": int(o.get("znane") or 0), "wszystkie": int(o.get("wszystkie") or 0)}
        for oid, o in (pokrycie.get("obszary") or {}).items() if isinstance(o, dict)
    }
    procesy = [
        {"id": str(p.get("id") or ""), "nazwa": str(p.get("nazwa") or ""), "obszar": str(p.get("obszar") or ""),
         "status": str(p.get("status") or ""), "udzial": float(p.get("udzial") or 0.0)}
        for p in (mapa.get("procesy") or []) if isinstance(p, dict) and p.get("id")
    ]
    spoza = [
        {"nazwa": n, "obszar": str(x.get("obszar") or "")}
        for x in (mapa.get("procesy_spoza_katalogu") or [])
        if isinstance(x, dict) and (n := nazwa_spoza(str(x.get("nazwa") or "")))
    ]
    return {
        "contract": CONTRACT_SKROTU, "etykieta": etykieta, "data": str(mapa.get("data") or date.today().isoformat()),
        "wersja_skilla": str(mapa.get("wersja_skilla") or ""),
        "pokrycie": {"procent": float(pokrycie.get("procent") or 0.0), "znane": int(pokrycie.get("znane") or 0),
                     "wszystkie": int(pokrycie.get("wszystkie") or 0)},
        "obszary": obszary, "procesy": procesy, "spoza": spoza,
    }


_RANGA = {"znany": 2, "tylko ślad": 1}
STATUSY = ("znany", "tylko ślad", "nieznany")


def _liczba(x, od: float = 0.0, do: float | None = None) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x >= od and (do is None or x <= do)


def sprawdz_skrot(s) -> dict:
    """Mapa od innej osoby to dane spoza tego komputera: zły kształt odrzuca tę jedną mapę, nie mapę zespołu."""
    if not isinstance(s, dict) or s.get("contract") != CONTRACT_SKROTU:
        raise BladKoperty("contract")
    if not isinstance(s.get("etykieta"), str) or not 0 < len(s["etykieta"]) <= MAKS_ETYKIETY:
        raise BladKoperty("etykieta")
    pokrycie = s.get("pokrycie")
    if not isinstance(pokrycie, dict) or not _liczba(pokrycie.get("procent"), 0, 100):
        raise BladKoperty("pokrycie")
    obszary = s.get("obszary")
    if not isinstance(obszary, dict) or not all(isinstance(k, str) and isinstance(o, dict)
                                                and isinstance(o.get("nazwa"), str) for k, o in obszary.items()):
        raise BladKoperty("obszary")
    procesy = s.get("procesy")
    if not isinstance(procesy, list) or not all(
            isinstance(p, dict) and isinstance(p.get("id"), str) and p["id"] and isinstance(p.get("nazwa"), str)
            and isinstance(p.get("obszar"), str) and p.get("status") in STATUSY and _liczba(p.get("udzial"), 0, 1)
            for p in procesy):
        raise BladKoperty("procesy")
    spoza = s.get("spoza")
    if not isinstance(spoza, list) or not all(isinstance(x, dict) and isinstance(x.get("nazwa"), str) and x["nazwa"]
                                              and isinstance(x.get("obszar"), str) for x in spoza):
        raise BladKoperty("spoza")
    if not isinstance(s.get("data"), str):
        raise BladKoperty("data")
    return s


def _zaokr(x: float) -> float:
    """Zaokrąglenie do jednego miejsca połówką w górę, tak samo jak `Math.round` na stronie zespołu."""
    return math.floor(x * 10 + 0.5) / 10


def _udzial(p: dict) -> float:
    return 1.0 if p.get("status") == "znany" else max(0.0, min(1.0, float(p.get("udzial") or 0.0)))


def scal(skroty: list[dict]) -> dict:
    """Mapa zespołu: każdy proces w najlepszym stanie spośród map osób, z listą podpisów osób, które go opisały."""
    procesy: dict[str, dict] = {}
    nazwy_obszarow: dict[str, str] = {}
    spoza: dict[str, dict] = {}
    osoby = []
    # Kolejność map z usługi zależy od losowych identyfikatorów, więc scalamy w kolejności podpisów osób.
    for s in sorted(skroty, key=lambda x: str(x.get("etykieta") or "")):
        etykieta = str(s.get("etykieta") or "osoba z zespołu")
        osoby.append({"etykieta": etykieta, "procent": float((s.get("pokrycie") or {}).get("procent") or 0.0),
                      "data": str(s.get("data") or "")})
        for oid, o in (s.get("obszary") or {}).items():
            nazwy_obszarow.setdefault(oid, str(o.get("nazwa") or oid))
        for p in s.get("procesy") or []:
            obecny = procesy.setdefault(p["id"], {"id": p["id"], "nazwa": p["nazwa"], "obszar": p["obszar"],
                                                  "status": "nieznany", "udzial": 0.0, "od": []})
            if _RANGA.get(p["status"], 0) > _RANGA.get(obecny["status"], 0) or (
                    p["status"] == obecny["status"] and _udzial(p) > obecny["udzial"]):
                obecny["status"] = p["status"]
            obecny["udzial"] = max(obecny["udzial"], _udzial(p))
            if _RANGA.get(p["status"], 0) > 0 or _udzial(p) > 0:
                obecny["od"].append(etykieta)
        for x in s.get("spoza") or []:
            klucz = x["nazwa"].strip().lower()
            spoza.setdefault(klucz, {"nazwa": x["nazwa"], "obszar": x["obszar"], "od": []})["od"].append(etykieta)
    lista = sorted(procesy.values(), key=lambda p: (p["obszar"], p["nazwa"]))
    obszary = {}
    for oid in sorted({p["obszar"] for p in lista}):
        w = [p for p in lista if p["obszar"] == oid]
        obszary[oid] = {"nazwa": nazwy_obszarow.get(oid, oid), "wszystkie": len(w),
                        "znane": sum(p["status"] == "znany" for p in w),
                        "procent": _zaokr(100.0 * sum(p["udzial"] for p in w) / len(w)) if w else 0.0}
    return {
        "osoby": osoby, "procesy": lista, "obszary": obszary,
        "spoza": sorted(spoza.values(), key=lambda x: x["nazwa"].lower()),
        "pokrycie": {"wszystkie": len(lista), "znane": sum(p["status"] == "znany" for p in lista),
                     "procent": _zaokr(100.0 * sum(p["udzial"] for p in lista) / len(lista)) if lista else 0.0},
    }


def wklad_osob(scalona: dict) -> dict[str, int]:
    """Ile procesów jest na mapie zespołu tylko dzięki tej osobie: proces z listy albo nowy proces, który opisała
    wyłącznie ona (test 04.11.2026: procent zespołu został 99,1, choć Magda dołożyła procesy, których Mirek nie miał)."""
    wynik = {o["etykieta"]: 0 for o in scalona["osoby"]}
    for x in list(scalona["procesy"]) + list(scalona["spoza"]):
        kto = set(x.get("od") or [])
        if len(kto) == 1 and (e := next(iter(kto))) in wynik:
            wynik[e] += 1
    return wynik


def _procesow(n: int) -> str:
    d, s = n % 10, n % 100
    slowo = "proces" if n == 1 else "procesy" if 2 <= d <= 4 and not 12 <= s <= 14 else "procesów"
    return f"{n} {slowo}"


def zdanie_wkladu(scalona: dict) -> str:
    """Jedno zdanie o tym, co dołożyła każda osoba; przy jednej osobie pusty tekst."""
    if len(scalona["osoby"]) < 2:
        return ""
    w = wklad_osob(scalona)
    czesci = [f"{e}: {_procesow(n)}" for e, n in sorted(w.items(), key=lambda x: (-x[1], x[0]))]
    return "Procesy, które opisała tylko jedna osoba, więc bez niej nie byłoby ich na mapie. " + ", ".join(czesci) + "."


def _procent(x: float) -> str:
    return (f"{_zaokr(x):.1f}".rstrip("0").rstrip(".")).replace(".", ",") + "%"


def mapa_zespolu_md(scalona: dict) -> str:
    p = scalona["pokrycie"]
    linie = ["# Mapa zespołu od Czujki", "",
             f"Mapa firmy z map {len(scalona['osoby'])} osób: {_procent(p['procent'])}, "
             f"{p['znane']} z {p['wszystkie']} procesów opisanych do końca.", "",
             "Ta mapa powstała na tym komputerze z zaszyfrowanych map osób z zespołu. AI Biznes Lab jej nie widzi.", ""]
    if (zdanie := zdanie_wkladu(scalona)):
        linie += [zdanie, ""]
    w = wklad_osob(scalona)
    dopisek = (lambda e: f", tylko od tej osoby {_procesow(w[e])}") if len(scalona["osoby"]) > 1 else (lambda e: "")
    linie += ["## Osoby w zespole", ""] + [f"- {o['etykieta']}: {_procent(o['procent'])}{dopisek(o['etykieta'])}"
                                           for o in scalona["osoby"]] + [""]
    for oid, o in scalona["obszary"].items():
        linie += [f"## {o['nazwa']}: {_procent(o['procent'])}", ""]
        for pr in (x for x in scalona["procesy"] if x["obszar"] == oid):
            stan = {"znany": "opisany do końca", "tylko ślad": "opisany częściowo"}.get(pr["status"], "jeszcze nieznany")
            kto = f", opisali: {', '.join(sorted(set(pr['od'])))}" if pr["od"] else ""
            linie.append(f"- {pr['nazwa']}: {stan}{kto}")
        linie.append("")
    if scalona["spoza"]:
        linie += ["## Nowe procesy, których Czujka wcześniej nie znała", ""]
        linie += [f"- {x['nazwa']}, znalazł: {', '.join(sorted(set(x['od'])))}" for x in scalona["spoza"]] + [""]
    return "\n".join(linie)


def mapa_zespolu_html(scalona: dict) -> str:
    """Strona mapy zespołu zapisana na tym komputerze: bez skryptów i bez sieci, więc nie zależy od AI Biznes Lab."""
    from html import escape

    p = scalona["pokrycie"]
    czesci = [
        "<!doctype html><html lang=\"pl\"><head><meta charset=\"utf-8\">",
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">",
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        "<title>Mapa zespołu, Czujka firmy</title><style>body{margin:0;background:#faf8f4;color:#1d1b18;"
        "font:16px/1.55 system-ui,sans-serif}main{max-width:860px;margin:0 auto;padding:32px 16px}"
        "h2{border-bottom:1px solid #e4dfd6;padding-bottom:6px;display:flex;justify-content:space-between}"
        "li{padding:6px 0;border-bottom:1px solid #e4dfd6;list-style:none}ul{padding:0}.k{color:#6b665e;font-size:.9rem}"
        ".p{font-size:3rem;font-weight:700;margin:8px 0}</style></head><body><main>",
        "<p class=\"k\">Czujka firmy, mapa zespołu</p><h1>Mapa procesów Waszej firmy</h1>",
        f"<p class=\"p\">{escape(_procent(p['procent']))}</p>",
        f"<p>Mapa z map {len(scalona['osoby'])} osób: {p['znane']} z {p['wszystkie']} procesów opisanych do końca. "
        "Powstała na tym komputerze z zaszyfrowanych map osób z zespołu. AI Biznes Lab jej nie widzi.</p>",
    ]
    if (zdanie := zdanie_wkladu(scalona)):
        czesci.append(f"<p><b>{escape(zdanie)}</b></p>")
    czesci.append("<h2><span>Osoby w zespole</span></h2><ul>")
    w = wklad_osob(scalona)
    for o in scalona["osoby"]:
        dopisek = (f"<div class=\"k\">Tylko od tej osoby: {escape(_procesow(w[o['etykieta']]))}</div>"
                   if len(scalona["osoby"]) > 1 else "")
        czesci.append(f"<li>{escape(o['etykieta'])}: {escape(_procent(o['procent']))}{dopisek}</li>")
    czesci.append("</ul>")
    for oid, o in scalona["obszary"].items():
        czesci.append(f"<h2><span>{escape(o['nazwa'])}</span><span>{escape(_procent(o['procent']))}</span></h2><ul>")
        for pr in (x for x in scalona["procesy"] if x["obszar"] == oid):
            stan = {"znany": "opisany do końca", "tylko ślad": "opisany częściowo"}.get(pr["status"], "jeszcze nieznany")
            kto = f"<div class=\"k\">Opisali: {escape(', '.join(sorted(set(pr['od']))))}</div>" if pr["od"] else ""
            czesci.append(f"<li>{escape(pr['nazwa'])}: {stan}{kto}</li>")
        czesci.append("</ul>")
    if scalona["spoza"]:
        czesci.append("<h2><span>Nowe procesy, których Czujka wcześniej nie znała</span></h2><ul>")
        czesci += [f"<li>{escape(x['nazwa'])}<div class=\"k\">Znalazł: {escape(', '.join(sorted(set(x['od']))))}</div></li>"
                   for x in scalona["spoza"]]
        czesci.append("</ul>")
    czesci.append("</main></body></html>\n")
    return "".join(czesci)


# Pamięć tego komputera i token logowania ze wspólnego pomocnika Czujki.

def _dostep():
    spec = importlib.util.spec_from_file_location("czujka_dostep_zespol", HERE / "czujka_dostep.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _plik_lokalny(home: Path | None) -> Path:
    return _dostep()._config(home) / PLIK_LOKALNY


def wczytaj_lokalnie(home: Path | None = None) -> dict:
    dane = _dostep()._read_json(_plik_lokalny(home))
    return dane if dane.get("contract") == CONTRACT_LOKALNY else {}


def zapisz_lokalnie(dane: dict, home: Path | None = None) -> None:
    _dostep()._write_secret(_plik_lokalny(home), json.dumps({"contract": CONTRACT_LOKALNY, **dane}, ensure_ascii=False))


# Token logowania podany przez inny skill AI Biznes Lab z tej samej puli kont (skill `/nextlevel`). Gdy jest ustawiony,
# pomocnik nie czyta ani nie zapisuje plików logowania Czujki.
_TOKEN_Z_ZEWNATRZ = ""


def uzyj_tokenu(token: str) -> None:
    """Komendy tego procesu używają podanego tokenu tożsamości zamiast logowania Czujki; pusty tekst wraca do Czujki."""
    global _TOKEN_Z_ZEWNATRZ
    _TOKEN_Z_ZEWNATRZ = str(token or "").strip()


def _token(home: Path | None, opener=None) -> str:
    d = _dostep()
    if _TOKEN_Z_ZEWNATRZ:
        return _TOKEN_Z_ZEWNATRZ if d._jwt_active(_TOKEN_Z_ZEWNATRZ) else ""
    try:
        config = d._config(home)
        token, _, _ = d._resolve_tokens(config)
        if token and d._jwt_active(token):
            return token
        return d._refresh(config, opener)
    except (d.AccessError, d.LocalWriteError, d.LinkedConfigError):
        return ""


def _zapytanie(api: str, metoda: str, sciezka: str, *, token: str = "", odczyt: bytes = b"", cialo: dict | None = None,
               opener=None) -> tuple[int, dict]:
    naglowki = {"Content-Type": "application/json"}
    if token:
        naglowki["Authorization"] = f"Bearer {token}"
    if odczyt:
        naglowki[NAGLOWEK_ODCZYTU] = _b64(odczyt)
    wersja = _dostep().skill_version()
    if wersja:
        naglowki["X-Czujka-Skill-Version"] = wersja
    dane = json.dumps(cialo, separators=(",", ":")).encode("utf-8") if cialo is not None else None
    req = urllib.request.Request(api.rstrip("/") + sciezka, data=dane, headers=naglowki, method=metoda)
    try:
        with (opener or urllib.request.urlopen)(req, timeout=20) as odp:
            kod, tresc = getattr(odp, "status", 200), odp.read(MAKS_ODPOWIEDZI + 1)
    except urllib.error.HTTPError as exc:
        kod, tresc = exc.code, exc.read(MAKS_ODPOWIEDZI + 1)
    except Exception:
        return 0, {}
    if len(tresc) > MAKS_ODPOWIEDZI:
        return 0, {}
    try:
        wynik = json.loads(tresc.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        wynik = {}
    return kod, wynik if isinstance(wynik, dict) else {}


POWODY_409 = {"zespol_wstrzymany": WSTRZYMANY, "jest_w_zespole": JEST_W_ZESPOLE, "limit_osob": LIMIT_OSOB,
              "limit_zespolow": LIMIT_ZESPOLOW, "niejednoznaczne": NIEJEDNOZNACZNE,
              "dostep_zakonczony": DOSTEP_ZAKONCZONY}


def _status_http(kod: int, odp: dict | None = None) -> str:
    powod = (odp or {}).get("powod")
    if kod == 409 and powod in POWODY_409:
        return POWODY_409[powod]
    if kod == 503 and powod == "wstrzymane":
        # Wyłącznik całej usługi może trwać długo: własne zdanie, nie „spróbuj za chwilę”.
        return WYLACZONY
    if kod == 0 or kod == 429 or kod >= 500:
        return BRAK_POLACZENIA
    if kod == 401:
        return WYMAGA_LOGOWANIA
    return ODMOWA


def _etykieta(tekst: str) -> str:
    tekst = re.sub(r"\s+", " ", str(tekst or "")).strip()
    return tekst if ETYKIETA_RE.fullmatch(tekst) else ""


def utworz(etykieta: str, home: Path | None = None, api: str | None = None, opener=None) -> dict:
    api = ZESPOL_API if api is None else api
    if not api:
        return {"status": NIEDOSTEPNY}
    if not (etykieta := _etykieta(etykieta)):
        return {"status": ZLA_ETYKIETA}
    if not (token := _token(home, opener)):
        return {"status": WYMAGA_LOGOWANIA}
    klucz = secrets.token_bytes(32)
    kod, odp = _zapytanie(api, "POST", "/zespoly", token=token, cialo={"weryfikator": weryfikator(klucz)}, opener=opener)
    if kod == 403 and odp.get("powod") == "faza_testu":
        # Konto spoza fazy testu: to samo zdanie co bez adresu usługi, nie „usługa nie przyjęła”.
        return {"status": NIEDOSTEPNY}
    if kod == 403 and odp.get("powod") == "brak_dostepu_nextlevel":
        return {"status": BRAK_DOSTEPU_NL}
    if kod != 201 or not ZESPOL_ID_RE.fullmatch(str(odp.get("zespol") or "")) \
            or not CZLONEK_ID_RE.fullmatch(str(odp.get("czlonek") or "")):
        return {"status": _status_http(kod, odp)}
    try:
        zapisz_lokalnie({"zespol": odp["zespol"], "czlonek": odp["czlonek"], "klucz": _b64(klucz), "rola": "wlasciciel",
                         "etykieta": etykieta}, home)
    except Exception:
        _zapytanie(api, "DELETE", f"/zespoly/{odp['zespol']}", token=token, opener=opener)
        return {"status": BRAK_ZAPISU}
    return {"status": ZALOZONY, "kod_zespolu": kod_zespolu(odp["zespol"], klucz)}


def zapros(email: str, home: Path | None = None, api: str | None = None, opener=None) -> dict:
    api = ZESPOL_API if api is None else api
    if not api:
        return {"status": NIEDOSTEPNY}
    lokalnie = wczytaj_lokalnie(home)
    if lokalnie.get("rola") != "wlasciciel":
        return {"status": BRAK_ZESPOLU}
    if not EMAIL_RE.fullmatch(email := str(email or "").strip().lower()):
        return {"status": ZLY_EMAIL}
    if not (token := _token(home, opener)):
        return {"status": WYMAGA_LOGOWANIA}
    kod, odp = _zapytanie(api, "POST", f"/zespoly/{lokalnie['zespol']}/zaproszenia", token=token,
                          cialo={"email_skrot": hashlib.sha256(email.encode("utf-8")).hexdigest()}, opener=opener)
    if kod != 201:
        return {"status": _status_http(kod, odp)}
    return {"status": ZAPROSZONO, "kod_zespolu": kod_zespolu(lokalnie["zespol"], _z_b64(lokalnie["klucz"]))}


def dolacz(kod: str, etykieta: str, home: Path | None = None, api: str | None = None, opener=None) -> dict:
    api = ZESPOL_API if api is None else api
    if not api:
        return {"status": NIEDOSTEPNY}
    try:
        zespol_id, klucz = czytaj_kod(kod)
    except BladKoperty:
        return {"status": ZLY_KOD}
    if not (etykieta := _etykieta(etykieta)):
        return {"status": ZLA_ETYKIETA}
    if not (token := _token(home, opener)):
        return {"status": WYMAGA_LOGOWANIA}
    # Ten sam weryfikator co u właściciela dowodzi usłudze, że osoba ma prawdziwy kod, bez ujawnienia klucza.
    status_http, odp = _zapytanie(api, "POST", f"/zespoly/{zespol_id}/dolacz", token=token,
                                  cialo={"weryfikator": weryfikator(klucz)}, opener=opener)
    if status_http == 403:
        # Brak zaproszenia na adres logowania albo stary kod po zmianie klucza: usługa nie mówi, które, celowo.
        return {"status": BRAK_ZAPROSZENIA}
    if status_http != 200 or not CZLONEK_ID_RE.fullmatch(str(odp.get("czlonek") or "")):
        return {"status": _status_http(status_http, odp)}
    zapisz_lokalnie({"zespol": zespol_id, "czlonek": odp["czlonek"], "klucz": _b64(klucz), "rola": "czlonek",
                     "etykieta": etykieta}, home)
    return {"status": DOLACZONO}


def wyslij(folder: Path, home: Path | None = None, api: str | None = None, opener=None) -> dict:
    api = ZESPOL_API if api is None else api
    if not api:
        return {"status": NIEDOSTEPNY}
    lokalnie = wczytaj_lokalnie(home)
    if not lokalnie:
        return {"status": BRAK_ZESPOLU}
    try:
        mapa = json.loads((Path(folder) / "czujka" / "mapa.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": BRAK_MAPY}
    if not (token := _token(home, opener)):
        return {"status": WYMAGA_LOGOWANIA}
    tresc = json.dumps(skrot_mapy(mapa, lokalnie["etykieta"]), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    koperta = szyfruj(_z_b64(lokalnie["klucz"]), tresc, aad_mapy(lokalnie["zespol"], lokalnie["czlonek"]))
    if len(json.dumps(koperta)) > MAKS_KOPERTY:
        return {"status": ODMOWA}
    kod, odp = _zapytanie(api, "PUT", f"/zespoly/{lokalnie['zespol']}/mapy/moja", token=token, cialo={"koperta": koperta},
                          opener=opener)
    if kod == 403:
        return {"status": STARY_KOD}
    return {"status": WYSLANO if kod == 200 else _status_http(kod, odp)}


def pobierz(folder: Path, home: Path | None = None, api: str | None = None, opener=None) -> dict:
    """Zaszyfrowane mapy zespołu z usługi, odszyfrowanie i scalenie na tym komputerze."""
    api = ZESPOL_API if api is None else api
    if not api:
        return {"status": NIEDOSTEPNY}
    lokalnie = wczytaj_lokalnie(home)
    if not lokalnie:
        return {"status": BRAK_ZESPOLU}
    klucz = _z_b64(lokalnie["klucz"])
    kod, odp = _zapytanie(api, "GET", f"/zespoly/{lokalnie['zespol']}/mapy", odczyt=klucze(klucz)["odczyt"], opener=opener)
    if kod == 403:
        return {"status": STARY_KOD}
    if kod != 200:
        return {"status": _status_http(kod, odp)}
    skroty, odrzucone, widziane = [], 0, set()
    for wpis in odp.get("mapy") or []:
        try:
            czlonek = str(wpis.get("czlonek") or "")
            if not CZLONEK_ID_RE.fullmatch(czlonek) or czlonek in widziane:
                raise BladKoperty("czlonek")
            widziane.add(czlonek)
            s = sprawdz_skrot(json.loads(odszyfruj(klucz, wpis.get("koperta") or {},
                                                   aad_mapy(lokalnie["zespol"], czlonek))))
            # Klucz jest wspólny, więc podpis wybiera sama osoba; skrót jej konta obok podpisu pokazuje, kto naprawdę pisał.
            s["etykieta"] = f"{s['etykieta']} ({czlonek[:4]})"
            skroty.append(s)
        except (BladKoperty, ValueError, TypeError, AttributeError):
            odrzucone += 1
    scalona = scal(skroty)
    cel = Path(folder) / "czujka" / FOLDER_ZESPOLU
    cel.mkdir(parents=True, exist_ok=True)
    (cel / "MAPA_ZESPOLU.md").write_text(mapa_zespolu_md(scalona), encoding="utf-8")
    (cel / "mapa_zespolu.json").write_text(json.dumps(scalona, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (cel / "MAPA_ZESPOLU.html").write_text(mapa_zespolu_html(scalona), encoding="utf-8")
    return {"status": POBRANO, "osoby": len(skroty), "odrzucone": odrzucone, "procent": scalona["pokrycie"]["procent"],
            "tylko_od_osoby": wklad_osob(scalona)}


def link_portalu(home: Path | None = None, api: str | None = None) -> dict:
    """Adres strony zespołu z kluczem po znaku #: przeglądarka nie wysyła tej części adresu do usługi."""
    api = ZESPOL_API if api is None else api
    if not api:
        return {"status": NIEDOSTEPNY}
    lokalnie = wczytaj_lokalnie(home)
    if not lokalnie:
        return {"status": BRAK_ZESPOLU}
    return {"status": "LINK_GOTOWY", "link": f"{api.rstrip('/')}/#z={lokalnie['zespol']}&k={lokalnie['klucz']}"}


def _wlasciciel(home, api, opener):
    """Wspólny początek komend właściciela: adres usługi, zespół na tym komputerze, rola i token."""
    api = ZESPOL_API if api is None else api
    if not api:
        return None, {"status": NIEDOSTEPNY}
    lokalnie = wczytaj_lokalnie(home)
    if not lokalnie:
        return None, {"status": BRAK_ZESPOLU}
    if lokalnie.get("rola") != "wlasciciel":
        return None, {"status": TYLKO_WLASCICIEL}
    if not (token := _token(home, opener)):
        return None, {"status": WYMAGA_LOGOWANIA}
    return (api, lokalnie, token), None


def usun_zespol(home: Path | None = None, api: str | None = None, opener=None) -> dict:
    gotowe, blad = _wlasciciel(home, api, opener)
    if blad:
        return blad
    api, lokalnie, token = gotowe
    kod, odp = _zapytanie(api, "DELETE", f"/zespoly/{lokalnie['zespol']}", token=token, opener=opener)
    if kod != 200:
        return {"status": _status_http(kod, odp)}
    _dostep()._remove(_plik_lokalny(home))
    return {"status": USUNIETO_ZESPOL}


def usun_osobe(czlonek: str, home: Path | None = None, api: str | None = None, opener=None) -> dict:
    gotowe, blad = _wlasciciel(home, api, opener)
    if blad:
        return blad
    api, lokalnie, token = gotowe
    czlonek = str(czlonek or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{4,16}", czlonek):
        return {"status": ODMOWA}
    kod, odp = _zapytanie(api, "DELETE", f"/zespoly/{lokalnie['zespol']}/czlonkowie/{czlonek}", token=token, opener=opener)
    if kod == 404:
        return {"status": BRAK_OSOBY}
    return {"status": USUNIETO_OSOBE if kod == 200 else _status_http(kod, odp)}


def nowy_klucz(home: Path | None = None, api: str | None = None, opener=None) -> dict:
    """Nowy klucz u właściciela: usługa kasuje stare koperty, więc stary kod i stary link nic już nie otwierają."""
    gotowe, blad = _wlasciciel(home, api, opener)
    if blad:
        return blad
    api, lokalnie, token = gotowe
    klucz = secrets.token_bytes(32)
    kod, odp = _zapytanie(api, "PUT", f"/zespoly/{lokalnie['zespol']}/klucz", token=token,
                        cialo={"weryfikator": weryfikator(klucz)}, opener=opener)
    if kod != 200:
        return {"status": _status_http(kod, odp)}
    zapisz_lokalnie({**{k: v for k, v in lokalnie.items() if k != "contract"}, "klucz": _b64(klucz)}, home)
    return {"status": NOWY_KLUCZ, "kod_zespolu": kod_zespolu(lokalnie["zespol"], klucz)}


def zarzadzaj(home: Path | None = None, api: str | None = None, opener=None) -> dict:
    """Panel admina zespołu: żeton sesji na 15 minut z logowania właściciela, klucz zespołu po znaku #.

    Usługa dostaje tylko prośbę o żeton (token logowania), nigdy klucz. Adres panelu tylko otwieramy w przeglądarce.
    """
    gotowe, blad = _wlasciciel(home, api, opener)
    if blad:
        return blad
    api, lokalnie, token = gotowe
    if not ZESPOL_ID_RE.fullmatch(str(lokalnie.get("zespol") or "")) or not SESJA_RE.fullmatch(str(lokalnie.get("klucz") or "")):
        return {"status": BLAD_POMOCNIKA}
    kod, odp = _zapytanie(api, "POST", f"/zespoly/{lokalnie['zespol']}/sesja", token=token, opener=opener)
    sesja = str(odp.get("sesja") or "")
    if kod != 201 or not SESJA_RE.fullmatch(sesja):
        return {"status": _status_http(kod, odp) if kod != 201 else ODMOWA}
    return {"status": PANEL_GOTOWY,
            "link": f"{api.rstrip('/')}/zespol#z={lokalnie['zespol']}&k={lokalnie['klucz']}&s={sesja}"}


def pokaz_kod(home: Path | None = None) -> dict:
    """Kod zespołu z pliku na komputerze właściciela, bez sieci. Panel admina go nie składa i nie kopiuje."""
    lokalnie = wczytaj_lokalnie(home)
    if not lokalnie:
        return {"status": BRAK_ZESPOLU}
    if lokalnie.get("rola") != "wlasciciel":
        return {"status": TYLKO_WLASCICIEL}
    return {"status": KOD, "kod_zespolu": kod_zespolu(lokalnie["zespol"], _z_b64(lokalnie["klucz"]))}


def opusc(home: Path | None = None, api: str | None = None, opener=None) -> dict:
    api = ZESPOL_API if api is None else api
    lokalnie = wczytaj_lokalnie(home)
    if not lokalnie:
        return {"status": BRAK_ZESPOLU}
    if lokalnie.get("rola") == "wlasciciel":
        return {"status": WLASCICIEL_ZOSTAJE}
    if api and (token := _token(home, opener)):
        kod, odp = _zapytanie(api, "DELETE", f"/zespoly/{lokalnie['zespol']}/mapy/moja", token=token, opener=opener)
        if kod not in (200, 404):
            return {"status": _status_http(kod, odp)}
    _dostep()._remove(_plik_lokalny(home))
    return {"status": OPUSZCZONO}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Czujka dla zespołu, faza testu w AI Biznes Lab")
    sub = parser.add_subparsers(dest="komenda", required=True)
    s = sub.add_parser("zaloz"); s.add_argument("--podpis", required=True)
    s = sub.add_parser("zapros"); s.add_argument("--email", required=True)
    s = sub.add_parser("dolacz"); s.add_argument("--kod", required=True); s.add_argument("--podpis", required=True)
    s = sub.add_parser("wyslij"); s.add_argument("--folder", default=".")
    s = sub.add_parser("pobierz"); s.add_argument("--folder", default=".")
    sub.add_parser("link")
    sub.add_parser("opusc")
    sub.add_parser("usun-zespol")
    s = sub.add_parser("usun-osobe"); s.add_argument("--czlonek", required=True)
    sub.add_parser("nowy-klucz")
    sub.add_parser("zarzadzaj")
    sub.add_parser("kod")
    sub.add_parser("metadane")
    a = parser.parse_args(argv)
    try:
        wynik = _wykonaj(a)
    except Exception:
        # Błąd tego komputera (prawa zapisu, uszkodzony plik): jedna linia wyniku, bez śladu stosu.
        wynik = {"status": BLAD_POMOCNIKA}
    if wynik["status"] in TEKSTY:
        wynik["tekst"] = TEKSTY[wynik["status"]]
    sys.stdout.write(json.dumps(wynik, ensure_ascii=False) + "\n")
    return 0


def _wykonaj(a) -> dict:
    if a.komenda == "zaloz":
        wynik = utworz(a.podpis)
    elif a.komenda == "zapros":
        wynik = zapros(a.email)
    elif a.komenda == "dolacz":
        wynik = dolacz(a.kod, a.podpis)
    elif a.komenda == "wyslij":
        wynik = wyslij(Path(a.folder))
    elif a.komenda == "pobierz":
        wynik = pobierz(Path(a.folder))
    elif a.komenda == "link":
        wynik = link_portalu()
    elif a.komenda == "opusc":
        wynik = opusc()
    elif a.komenda == "usun-zespol":
        wynik = usun_zespol()
    elif a.komenda == "usun-osobe":
        wynik = usun_osobe(a.czlonek)
    elif a.komenda == "nowy-klucz":
        wynik = nowy_klucz()
    elif a.komenda == "zarzadzaj":
        wynik = zarzadzaj()
    elif a.komenda == "kod":
        wynik = pokaz_kod()
    else:
        wynik = {"status": "METADANE", "lista": list(METADANE_USLUGI)}
    return wynik


if __name__ == "__main__":
    sys.exit(main())
