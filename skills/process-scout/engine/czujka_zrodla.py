#!/usr/bin/env python3
"""Czujka firmy: źródła spoza złączy aplikacji, etap 1 bez kluczy API (kierunek Mirka 13.10.2026 „super”).

Czujka czyta więcej źródeł prawdy u klienta, także narzędzia spoza złączy aplikacji (Fakturownia, iFirma, wFirma,
HubSpot, Pipedrive, Asana, ClickUp, Trello, BaseLinker, Shopify, MailerLite), wyłącznie do odczytu. Katalog tropów
od wersji 1.5.0 mówi przy narzędziu, czy ma oficjalne złącze w aplikacji Claude albo Codex (`zlacze_aplikacji`)
i jaki eksport daje jego panel (`eksporty`), a lista `eksporty_ogolne` rozpoznaje eksport nieznanego narzędzia
po słowach w nagłówkach. Opis: `PROJEKTY/AUTOFIRMA/_support/docs/CZUJKA_KATALOG_TROPOW.md`, sekcja 5.1.

Ten moduł daje silnikowi (`czujka_klient.py`):
1. Rozpoznanie eksportów w folderze firmy i w folderze `czujka/zrodla/` (CSV, TSV, JSON, XML, XLSX): z pliku
   wychodzą wyłącznie nagłówki kolumn i liczba wierszy. Do mapy trafiają tylko nazwy kolumn z katalogu, które
   pasują do nagłówków, liczba kolumn i liczba wierszy, nigdy wartości z wierszy ani nagłówki spoza katalogu.
2. Ślad procesu z rozpoznanego eksportu („eksport z Shopify (lista zamówień, 120 wierszy), plik …”).
3. Propozycję konkretnego źródła na szczeblu „dostęp” drabiny braków, tylko dla procesu, którego mapa nie zna
   i dla którego nie ma jeszcze eksportu: oficjalne złącze narzędzia, z którego firma korzysta, eksport z jego
   panelu albo, gdy narzędzia nie znamy, eksport z programów, w których ten proces zwykle się dzieje.

Granice: tylko biblioteka standardowa, bez sieci, bez zapisu. Plik większy niż limit, XML z deklaracją typu
dokumentu albo encjami i XLSX z podejrzanym stopniem kompresji są pomijane. Wiersz nagłówka, który wygląda
na dane (adres e-mail, telefon, liczby, daty), nie jest nagłówkiem: z takiego pliku zostaje sama liczba wierszy.
"""
from __future__ import annotations

import csv
import io
import json
import re
import time
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath
from typing import Callable
from xml.etree import ElementTree as ET

CONTRACT = "czujka_zrodla_v1"
FOLDER_ZRODEL = "zrodla"
ROZSZERZENIA_EKSPORTU = {".csv", ".tsv", ".json", ".xml", ".xlsx"}
MAKS_KANDYDATOW = 400
MAKS_SEKUND = 20.0
MAKS_BAJTOW = 50 * 1024 * 1024
MAKS_BAJTOW_JSON = 20 * 1024 * 1024
MAKS_ROZPAKOWANE_XLSX = 200 * 1024 * 1024
MAKS_KOMPRESJA_XLSX = 100
MAKS_KOLUMN = 300
MAKS_DLUGOSC_NAGLOWKA = 60
MAKS_W_FOLDERZE_ZRODEL = 50

EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[a-z]{2,}", re.IGNORECASE)
TELEFON_RE = re.compile(r"(?<!\d)(?:\+?\d[\d \-]{7,}\d)(?!\d)")
LICZBA_RE = re.compile(r"^[\s\d.,:/\-+zł$€%]*$", re.IGNORECASE)
NIEBEZPIECZNY_XML_RE = re.compile(rb"<!DOCTYPE|<!ENTITY", re.IGNORECASE)
NAZWA_W_SLADZIE = re.compile(r"[^\w./ -]")


def bez_ogonkow(tekst: str) -> str:
    tekst = str(tekst).replace("ł", "l").replace("Ł", "L")
    return "".join(c for c in unicodedata.normalize("NFKD", tekst) if not unicodedata.combining(c)).lower().strip()


def odmiana(n: int, jeden: str, kilka: str, wiele: str) -> str:
    if n == 1:
        return f"{n} {jeden}"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} {kilka}"
    return f"{n} {wiele}"


# Odczyt nagłówków ----------------------------------------------------------------------------------

def komorka_jak_dane(tekst: str) -> bool:
    """Komórka pierwszego wiersza, która wygląda na wartość, nie na nazwę kolumny."""
    t = str(tekst or "").strip()
    return bool(len(t) > MAKS_DLUGOSC_NAGLOWKA or EMAIL_RE.search(t) or TELEFON_RE.search(t)
                or (t and LICZBA_RE.match(t)))


def czyste_naglowki(komorki: list[str]) -> list[str]:
    """Nagłówki albo pusta lista, gdy pierwszy wiersz wygląda na dane (plik bez wiersza nagłówka)."""
    niepuste = [str(k).strip() for k in komorki[:MAKS_KOLUMN] if str(k or "").strip()]
    if not niepuste:
        return []
    jak_dane = sum(1 for k in niepuste if komorka_jak_dane(k))
    if jak_dane * 3 > len(niepuste):
        return []
    return [k for k in niepuste if not komorka_jak_dane(k)]


def _csv(sciezka: Path, rozszerzenie: str) -> tuple[list[str], int]:
    with open(sciezka, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
        probka = f.read(64 * 1024)
        f.seek(0)
        if rozszerzenie == ".tsv":
            separator = "\t"
        else:
            pierwsza = probka.split("\n", 1)[0]
            separator = max((",", ";", "\t", "|"), key=pierwsza.count)
        czytnik = csv.reader(f, delimiter=separator)
        naglowek = next(czytnik, [])
        wiersze = 0
        for _ in czytnik:  # wartości z wierszy nie są nigdzie zapisywane, liczymy tylko wiersze
            wiersze += 1
    return list(naglowek), wiersze


def _json(sciezka: Path) -> tuple[list[str], int]:
    if sciezka.stat().st_size > MAKS_BAJTOW_JSON:
        raise ValueError("za duży JSON")
    dane = json.loads(sciezka.read_text(encoding="utf-8-sig", errors="replace"))
    if isinstance(dane, list):
        pierwszy = next((x for x in dane if isinstance(x, dict)), {})
        return list(pierwszy.keys()), len(dane)
    if isinstance(dane, dict):
        # Eksport tablicy (Trello): klucze najwyższego poziomu, liczba wierszy to najdłuższa lista.
        listy = [len(v) for v in dane.values() if isinstance(v, list)]
        return list(dane.keys()), max(listy or [0])
    return [], 0


def _nazwa_tagu(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xml(sciezka: Path) -> tuple[list[str], int]:
    with open(sciezka, "rb") as f:
        if NIEBEZPIECZNY_XML_RE.search(f.read(8192)):
            raise ValueError("XML z deklaracją typu dokumentu albo encjami")
    glebokosc, licznik, rekord, pola = 0, {}, None, []
    for zdarzenie, el in ET.iterparse(str(sciezka), events=("start", "end")):
        if zdarzenie == "start":
            glebokosc += 1
            if glebokosc == 2:
                tag = _nazwa_tagu(el.tag)
                licznik[tag] = licznik.get(tag, 0) + 1
                if rekord is None and licznik[tag] >= 2:
                    rekord = tag
            elif glebokosc == 3 and len(pola) < MAKS_KOLUMN:
                pola.append(_nazwa_tagu(el.tag))
        else:
            glebokosc -= 1
            el.clear()
    if not licznik:
        return [], 0
    rekord = rekord or max(licznik, key=licznik.get)
    return list(dict.fromkeys(pola)) or list(licznik), licznik.get(rekord, 0)


def _xlsx(sciezka: Path) -> tuple[list[str], int]:
    with zipfile.ZipFile(sciezka) as z:
        nazwy = {i.filename: i for i in z.infolist()}
        arkusz = next((n for n in ("xl/worksheets/sheet1.xml",) if n in nazwy),
                      next((n for n in sorted(nazwy) if n.startswith("xl/worksheets/sheet")), None))
        if not arkusz:
            return [], 0
        for n in (arkusz, "xl/sharedStrings.xml"):
            info = nazwy.get(n)
            if info and (info.file_size > MAKS_ROZPAKOWANE_XLSX
                         or info.file_size > MAKS_KOMPRESJA_XLSX * max(info.compress_size, 1)):
                raise ValueError("podejrzany plik XLSX")
        komorki: list[tuple[str, str]] = []  # (typ, wartość) pierwszego wiersza
        wiersze = 0
        with z.open(arkusz) as f:
            w_pierwszym = False
            for zdarzenie, el in ET.iterparse(f, events=("start", "end")):
                tag = _nazwa_tagu(el.tag)
                if zdarzenie == "start" and tag == "row":
                    wiersze += 1
                    w_pierwszym = wiersze == 1
                elif zdarzenie == "end" and tag == "c" and w_pierwszym and len(komorki) < MAKS_KOLUMN:
                    v = next((c.text or "" for c in el if _nazwa_tagu(c.tag) in ("v", "is")), "")
                    if el.get("t") == "inlineStr":
                        v = "".join(t.text or "" for t in el.iter() if _nazwa_tagu(t.tag) == "t")
                    komorki.append((el.get("t") or "", v))
                if zdarzenie == "end" and tag in ("c", "row"):
                    el.clear()
        potrzebne = {int(v) for t, v in komorki if t == "s" and v.isdigit()}
        teksty: dict[int, str] = {}
        if potrzebne and "xl/sharedStrings.xml" in nazwy:
            with z.open("xl/sharedStrings.xml") as f:
                i = -1
                for zdarzenie, el in ET.iterparse(f, events=("end",)):
                    if _nazwa_tagu(el.tag) == "si":
                        i += 1
                        if i in potrzebne:
                            teksty[i] = "".join(t.text or "" for t in el.iter() if _nazwa_tagu(t.tag) == "t")
                        el.clear()
                        if i >= max(potrzebne):
                            break
        naglowek = [teksty.get(int(v), "") if t == "s" and v.isdigit() else v for t, v in komorki]
    return naglowek, max(0, wiersze - 1)


def naglowki_pliku(sciezka: Path) -> tuple[list[str], int, str] | None:
    """(nagłówki, liczba wierszy danych, format) albo None, gdy pliku nie da się bezpiecznie odczytać.
    Wartości z wierszy nie wychodzą z tej funkcji."""
    rozszerzenie = sciezka.suffix.lower()
    try:
        if sciezka.is_symlink() or not sciezka.is_file() or sciezka.stat().st_size > MAKS_BAJTOW:
            return None
        if rozszerzenie in (".csv", ".tsv"):
            surowe, wiersze = _csv(sciezka, rozszerzenie)
        elif rozszerzenie == ".json":
            surowe, wiersze = _json(sciezka)
        elif rozszerzenie == ".xml":
            surowe, wiersze = _xml(sciezka)
        elif rozszerzenie == ".xlsx":
            surowe, wiersze = _xlsx(sciezka)
        else:
            return None
    except (OSError, ValueError, csv.Error, ET.ParseError, zipfile.BadZipFile, RecursionError, KeyError):
        return None
    naglowki = czyste_naglowki(surowe)
    if not naglowki and surowe and rozszerzenie in (".csv", ".tsv", ".xlsx"):
        wiersze += 1  # pierwszy wiersz to dane, nie nagłówek
    return naglowki, wiersze, rozszerzenie.lstrip(".")


# Rozpoznanie ---------------------------------------------------------------------------------------

def _slowo_w(slowo: str, naglowki: list[str]) -> bool:
    wzor = re.compile(r"(?<![a-z0-9])" + re.escape(bez_ogonkow(slowo)))
    return any(wzor.search(h) for h in naglowki)


def _narzedzie_z_nazwy(nazwa_pliku: str, katalog: dict) -> dict | None:
    nazwa = bez_ogonkow(nazwa_pliku)
    for n in katalog.get("narzedzia") or []:
        if not n.get("eksporty"):
            continue
        klucz = bez_ogonkow(n["nazwa"]).split(" (")[0]
        if len(klucz) >= 4 and re.search(r"(?<![a-z])" + re.escape(klucz.replace(" ", "")), nazwa.replace(" ", "")):
            return n
    return None


def rozpoznaj(naglowki: list[str], nazwa_pliku: str, katalog: dict) -> dict | None:
    """Rodzaj eksportu z nagłówków: najpierw eksport narzędzia z nagłówkami z dokumentacji, potem eksport
    ogólny po słowach. Nazwa narzędzia z nagłówków albo z nazwy pliku. None, gdy nagłówki nic nie mówią."""
    norm = [bez_ogonkow(h) for h in naglowki]
    zbior = set(norm)
    znane_procesy = {p["id"] for p in katalog.get("procesy") or []}
    najlepszy = None
    for n in katalog.get("narzedzia") or []:
        for e in n.get("eksporty") or []:
            kolumny = [k for k in e.get("kolumny") or [] if bez_ogonkow(k) in zbior]
            if e.get("kolumny") and len(kolumny) >= int(e.get("min_kolumn") or 1):
                wynik = (100 + len(kolumny), n, e, kolumny)
                najlepszy = max(najlepszy or wynik, wynik, key=lambda x: x[0])
    if najlepszy:
        _, n, e, kolumny = najlepszy
        procesy = list(e["procesy"])
        for pid, kol in (e.get("procesy_gdy_kolumna") or {}).items():
            if any(bez_ogonkow(k) in zbior for k in kol):
                procesy.append(pid)
        return {"narzedzie": n["nazwa"], "eksport": e["id"], "co": e.get("nazwa") or e["co"], "rozpoznane_kolumny": kolumny,
                "procesy": [p for p in dict.fromkeys(procesy) if p in znane_procesy], "po_czym": "nagłówki z dokumentacji"}
    ogolny = None
    for g in katalog.get("eksporty_ogolne") or []:
        kluczowe = [s for s in g.get("kluczowe") or [] if _slowo_w(s, norm)]
        slowa = [s for s in g.get("slowa") or [] if _slowo_w(s, norm)]
        if kluczowe and len(kluczowe) + len(slowa) >= int(g.get("min_slow") or 2):
            wynik = (len(kluczowe) * 2 + len(slowa), g, kluczowe + slowa)
            ogolny = max(ogolny or wynik, wynik, key=lambda x: x[0])
    if not ogolny:
        return None
    _, g, slowa = ogolny
    procesy = list(g["procesy"])
    zamiast = g.get("zamiast_gdy") or {}
    if zamiast and any(_slowo_w(s, norm) for s in zamiast.get("slowa") or []):
        procesy = list(zamiast.get("procesy") or [])
    else:
        for pid, lista in (g.get("procesy_gdy") or {}).items():
            if any(_slowo_w(s, norm) for s in lista):
                procesy.append(pid)
    n = _narzedzie_z_nazwy(nazwa_pliku, katalog)
    e = None
    if n:
        e = next((x for x in n["eksporty"] if set(x["procesy"]) & set(procesy)), None)
    return {"narzedzie": n["nazwa"] if n and e else "", "eksport": e["id"] if e else g["id"], "co": g["co"],
            "rozpoznane_kolumny": slowa, "procesy": [p for p in dict.fromkeys(procesy) if p in znane_procesy],
            "po_czym": "słowa w nagłówkach"}


def _kandydaci_zrodel(folder_wyniku: Path | None) -> list[tuple[str, Path]]:
    """Pliki w `czujka/zrodla/` (bez podkatalogów ukrytych i dowiązań): miejsce na eksporty od właściciela."""
    if folder_wyniku is None:
        return []
    katalog = folder_wyniku / FOLDER_ZRODEL
    if not katalog.is_dir() or katalog.is_symlink():
        return []
    wynik = []
    for sciezka in sorted(katalog.rglob("*")):
        rel = sciezka.relative_to(katalog)
        if any(c.startswith(".") for c in rel.parts) or sciezka.is_symlink() or not sciezka.is_file():
            continue
        wynik.append((f"{folder_wyniku.name}/{FOLDER_ZRODEL}/{rel.as_posix()}", sciezka))
        if len(wynik) >= MAKS_W_FOLDERZE_ZRODEL:
            break
    return wynik


def rozpoznaj_eksporty(folder: Path, folder_wyniku: Path | None, katalog: dict, kandydaci: list[str], *,
                       bezpieczna: Callable[[str], str] = lambda x: x,
                       sekret: Callable[[str], object] = lambda x: None) -> dict:
    """Eksporty narzędzi w folderze firmy i w `czujka/zrodla/`. Wynik: rozpoznane eksporty (narzędzie, co,
    procesy, nazwy kolumn z katalogu, liczby), pliki z folderu źródeł, których Czujka nie rozpoznała, oraz
    ścieżki rozpoznanych plików folderu firmy (`_pliki`), których wierszy przegląd nie używa."""
    start = time.monotonic()
    rozpoznane, nierozpoznane, pliki_firmy = [], [], []
    lista = [(rel, folder / rel, False) for rel in kandydaci[:MAKS_KANDYDATOW]]
    lista += [(rel, s, True) for rel, s in _kandydaci_zrodel(folder_wyniku)]
    for rel, sciezka, z_folderu_zrodel in lista:
        if time.monotonic() - start > MAKS_SEKUND:
            break
        nazwa = PurePosixPath(rel).name
        if sekret(nazwa):
            continue
        if sciezka.suffix.lower() not in ROZSZERZENIA_EKSPORTU:
            if z_folderu_zrodel:
                nierozpoznane.append({"plik": bezpieczna(rel), "powod": "format, którego Czujka nie czyta: zapisz plik jako CSV"})
            continue
        odczyt = naglowki_pliku(sciezka)
        wynik = rozpoznaj(odczyt[0], nazwa, katalog) if odczyt else None
        if not wynik or not wynik["procesy"]:
            if z_folderu_zrodel:
                powod = ("nie udało się bezpiecznie odczytać pliku" if not odczyt
                         else "pierwszy wiersz nie wygląda na nagłówki kolumn" if not odczyt[0]
                         else "nagłówki nie pasują do żadnego eksportu z katalogu")
                nierozpoznane.append({"plik": bezpieczna(rel), "powod": powod})
            continue
        naglowki, wiersze, fmt = odczyt
        rozpoznane.append({**wynik, "plik": bezpieczna(rel), "format": fmt, "liczba_kolumn": len(naglowki),
                           "liczba_wierszy": wiersze, "z_folderu_zrodel": z_folderu_zrodel})
        if not z_folderu_zrodel:
            pliki_firmy.append(bezpieczna(rel))
    return {"contract": CONTRACT, "folder": f"{folder_wyniku.name if folder_wyniku else 'czujka'}/{FOLDER_ZRODEL}",
            "rozpoznane": rozpoznane, "nierozpoznane": nierozpoznane, "_pliki": pliki_firmy}


def dowod_eksportu(e: dict) -> str:
    kto = f"z {e['narzedzie']} " if e.get("narzedzie") else ""
    return (f"eksport {kto}({e['co']}, {odmiana(int(e.get('liczba_wierszy') or 0), 'wiersz', 'wiersze', 'wierszy')}), "
            f"plik {e['plik']}")


def oznacz_eksporty(procesy: list[dict], eksporty: dict, *, nieznany: str, slad: str, maks_dowodow: int) -> None:
    """Ślad procesu z rozpoznanego eksportu: proces bez śladu dostaje status „tylko ślad”, nigdy „znany”,
    bo eksport mówi, że praca dzieje się w narzędziu, a nie kto ją prowadzi i jak."""
    for p in procesy:
        z = [e for e in eksporty.get("rozpoznane") or [] if p["id"] in e["procesy"]]
        if not z:
            continue
        p["z_eksportow"] = [{"narzedzie": e["narzedzie"], "co": e["co"], "eksport": e["eksport"], "plik": e["plik"],
                             "liczba_wierszy": e["liczba_wierszy"]} for e in z]
        dodatkowe = [dowod_eksportu(e) for e in z]
        p["dowody"] = (list(p.get("dowody") or []) + dodatkowe)[: maks_dowodow + len(dodatkowe)]
        if p["status"] == nieznany:
            p["status"], p["poziom_dojrzalosci"] = slad, 1


# Propozycja źródła na szczeblu „dostęp” -------------------------------------------------------------

ODMOWA_EKSPORTU = "eksport:{proces}"
NAZWY_PANELU = "W programie {narzedzie}: {gdzie}. Gdzie zwykle jest plik: {laduje}."


def _formaty(e: dict) -> str:
    return " albo ".join(f.upper() for f in e.get("formaty") or ["csv"])


def zrodlo_dla_braku(braki: list[dict], katalog: dict, *, narzedzia_firmy: list[str], zdecydowane: set[str],
                     rozpoznane_eksporty: set[str], co_w_zdaniu: Callable[[dict], str], ogolne: bool = True,
                     zlacze_aplikacji: Callable[[dict], tuple[str, dict] | None] = lambda b: None) -> dict | None:
    """Jedno konkretne źródło dla braków mapy, od najbardziej konkretnego, w kolejności wagi braków:
    (1) program, z którego firma korzysta: jego oficjalne złącze w aplikacji, a bez złącza eksport z panelu,
    (2) złącze aplikacji z wiedzą firmy (Dysk Google, Notion, Gmail, Kalendarz Google) przez `zlacze_aplikacji`,
    (3) eksport z programów, w których ten proces zwykle się dzieje. Brak z eksportem już w folderze nie dostaje
    propozycji: kolejnym szczeblem jest pytanie."""
    narzedzia = katalog.get("narzedzia") or []
    po_nazwie = {n["nazwa"]: n for n in narzedzia}
    firmy = [po_nazwie[x] for x in narzedzia_firmy if x in po_nazwie]
    zostale = [b for b in braki if not b.get("z_eksportow")]
    # Najpierw brak, który program firmy pokazuje w swoim eksporcie, potem brak tylko tego samego rodzaju programu.
    pary = [(b, n) for scisle in (True, False) for b in zostale for n in firmy
            if scisle == any(b["id"] in e["procesy"] for e in n.get("eksporty") or [])]
    for b, n in pary:
        co = co_w_zdaniu(b)
        if n["nazwa"] in zdecydowane:
            continue
        z = n.get("zlacze_aplikacji")
        eksport = next((e for e in n.get("eksporty") or [] if b["id"] in e["procesy"]
                        and e["id"] not in rozpoznane_eksporty), None)
        pasuje = eksport or (z and n["rodzaj"] in (b.get("rodzaje_tropow") or []))
        if not pasuje:
            continue
        if z:
            return {"typ": "zlacze_narzedzia", "narzedzie": n["nazwa"], "zlacze": z["nazwa"], "proces": b["nazwa"],
                    "co": co, "aplikacje": list(z["gdzie"]), "uwaga": z.get("uwaga", ""), "eksport": eksport,
                    "tekst": (f"Pracujesz w programie {n['nazwa']}. Podłącz jego złącze w aplikacji i pozwól mi "
                              f"tylko czytać. W plikach nie znalazłem, jak wygląda {co}, a to widać właśnie tam. "
                              f"{z.get('uwaga', '')}").strip()}
        return {"typ": "eksport", "narzedzie": n["nazwa"], "proces": b["nazwa"], "co": co, "eksport": eksport,
                "klucz_odmowy": n["nazwa"],
                "tekst": (f"Pracujesz w programie {n['nazwa']}. Wyeksportuj z niego {eksport['co']} do pliku "
                          f"{_formaty(eksport)} i wrzuć go do folderu czujka/zrodla w folderze firmy. Przeczytam "
                          f"tylko nagłówki kolumn i liczbę wierszy. W plikach nie znalazłem, jak wygląda {co}."),
                "jak": NAZWY_PANELU.format(narzedzie=n["nazwa"], gdzie=eksport["gdzie_w_panelu"],
                                           laduje=eksport["gdzie_laduje"])}
    for b in zostale:
        aplikacji = zlacze_aplikacji(b)
        if aplikacji:
            return {"typ": "zlacze_aplikacji", "zlacze": aplikacji[0], "brak": aplikacji[1]}
    for b in zostale if ogolne else []:
        if ODMOWA_EKSPORTU.format(proces=b["id"]) in zdecydowane:
            continue
        mozliwe = list({n["nazwa"]: (n, e) for n in narzedzia for e in reversed(n.get("eksporty") or [])
                        if b["id"] in e["procesy"] and n["nazwa"] not in zdecydowane}.values())
        if not mozliwe:
            continue
        co = co_w_zdaniu(b)
        nazwy = list(dict.fromkeys(n["nazwa"] for n, _ in mozliwe))[:3]
        lista = nazwy[0] if len(nazwy) == 1 else ", ".join(nazwy[:-1]) + " albo " + nazwy[-1]
        eksport = min((e for _, e in mozliwe), key=lambda e: len(e["co"]))
        return {"typ": "eksport_ogolny", "narzedzie": "", "proces": b["nazwa"], "co": co, "eksport": eksport,
                "programy": nazwy, "klucz_odmowy": ODMOWA_EKSPORTU.format(proces=b["id"]),
                "tekst": (f"W plikach nie znalazłem, jak wygląda {co}. Jeśli robisz to w programie {lista}, "
                          f"wyeksportuj z niego {eksport['co']} do pliku i wrzuć go do folderu czujka/zrodla w folderze "
                          "firmy. Przeczytam tylko nagłówki kolumn i liczbę wierszy."),
                "jak": " ".join(NAZWY_PANELU.format(narzedzie=n["nazwa"], gdzie=e["gdzie_w_panelu"], laduje=e["gdzie_laduje"])
                                for n, e in mozliwe if n["nazwa"] in nazwy[:3])}
    return None
