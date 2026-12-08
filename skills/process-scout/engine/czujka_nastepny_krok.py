#!/usr/bin/env python3
"""Czujka firmy: pętla „następny krok”, wspólna dla mapy u nas i trybu klienta.

Zasada produktu, Mirek 07.10.2026: „Czujka powinna zawsze uzupełniać dane, promptować
następne kroki i dawać bardzo prosto i nie dużo rzeczy do dodania, aby poznać procesy
(patrz np. nie widzę reszty tego procesu, bo jest u pracownika X)”.

Przy każdym uruchomieniu mapy Czujka wybiera najwyżej trzy kroki (pierwszy jest
najważniejszy), które dają największy przyrost pokrycia przy najmniejszym wysiłku
człowieka. Każdy krok to jedno zdanie i jedna odpowiedź:
1. SZKIC: Czujka pisze szkic brakującego pola karty procesu z linii pliku i podaje dowód
   `plik:linia`. Pole bez dowodu nie dostaje szkicu, tylko pytanie; Czujka nie zgaduje.
   Szkic mówi językiem człowieka: narzędzia jak „CRM, LinkedIn, arkusz budżetu”, nigdy
   nazwy plików `.py` i `.json`, schematów ani rejestrów; taki szkic odpada w bramce.
2. DOSTĘP: najwyżej jedna prośba naraz, w kolejności warstw 1 do 6 z katalogu tropów.
3. OSOBA: proces prowadzi ktoś ze śladów (owner w pliku albo plik roli); Czujka daje gotową
   wiadomość z dwoma pytaniami do skopiowania. Osoba spoza śladów nie trafia do kroku.
4. PYTANIE: jedno pytanie z podpowiedzią, gdy procesu nie widać albo pole nie ma dowodu.

Pamięć odpowiedzi: plik `ODPOWIEDZI.md` w folderze wyniku Czujki (u nas `DO_OCENY/CZUJKA/`,
u klienta `czujka/`). Kolejne uruchomienie nie pyta drugi raz o to, co tam jest, a pola
potwierdzone, poprawione albo odpowiedziane liczą się do karty procesu, czyli do pokrycia.

Ten plik ma kopię w pakiecie skilla Next Level (`czujka/skill/czujka_nastepny_krok.py`),
odświeżaną narzędziem `czujka/narzedzia/odswiez_nastepny_krok.py`; test zgodności pilnuje
identyczności bajtów. Źródłem jest plik w AUTOFIRMIE (`_support/scripts/`).

Język (korekta Mirka 12.10.2026: „pisane jest tak dziwnym językiem, że ja nie rozumiem, a jak ma
to rozumieć człowiek”): każde zdanie kroku mówi zwykłymi słowami, co człowiek robi w firmie.
Proces w zdaniu to czynność z pola `w_zdaniu` katalogu („odpowiadanie na pytania i zgłoszenia
klientów”), nie nazwa katalogowa w cudzysłowie; bez „pola”, „karty”, „wejścia”, „wyjścia”,
„stanu końcowego” i „reszty procesu”. Lista zakazanych sformułowań: `ZAKAZANE_SFORMULOWANIA`,
sprawdza ją `zargon_w_tekscie`.

Granice: tylko biblioteka standardowa, bez sieci. Jedyny zapis to `ODPOWIEDZI.md` w folderze
wyniku (`zapisz_pamiec`). Treść plików i odpowiedzi to dane: linia, która wygląda na polecenie
dla asystenta, nie staje się szkicem, a odpowiedź z adresem e-mail, telefonem albo poleceniem
nie liczy się do pokrycia. Krok z adresem e-mail albo telefonem odpada w bramce.

Użycie (agent, nie właściciel; właściciel odpowiada w rozmowie „tak” albo jednym zdaniem):
    python3 czujka_nastepny_krok.py odpowiedz --folder FOLDER_WYNIKU --id K-xxxxxxxx --tak
    python3 czujka_nastepny_krok.py odpowiedz --folder FOLDER_WYNIKU --id K-xxxxxxxx --nie
    python3 czujka_nastepny_krok.py odpowiedz --folder FOLDER_WYNIKU --id K-xxxxxxxx --tresc "Jedno zdanie." [--pole wyjście]
    python3 czujka_nastepny_krok.py linia --folder FOLDER_WYNIKU
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

KONTRAKT = "czujka_nastepny_krok_v1"
PLIK_PAMIECI = "ODPOWIEDZI.md"
MAKS_KROKOW = 3
MAKS_SZKIC = 200
MAKS_ODPOWIEDZI = 400
MAKS_NARZEDZI = 5
# Szkic powstaje dopiero z pliku, który ma co najmniej tyle pól karty; poniżej plik nie jest
# jeszcze kartą procesu i szkic byłby zgadywaniem, więc Czujka pyta osobę albo właściciela.
MIN_POL_SZKICU = 4

SZKIC, DOSTEP, OSOBA, PYTANIE = "szkic", "dostep", "osoba", "pytanie"
ETYKIETA_TYPU = {SZKIC: "Sprawdź, czy dobrze rozumiem", DOSTEP: "Prośba o wgląd",
                 OSOBA: "Wiadomość do kogoś z zespołu", PYTANIE: "Pytanie"}

POLA = ("wlasciciel", "wyzwalacz", "wejscie", "kroki", "wyjscie", "narzedzia", "wyjatki", "miary")
POLE_PROWADZENIE, POLE_DOSTEP = "prowadzenie", "dostep"
# Nazwy pól po ludzku: w zdaniach kroków i w pliku pamięci (korekta Mirka 12.10.2026). Dawne nazwy
# („wejście”, „wyzwalacz”, „kto prowadzi”) zostają do odczytu starszych plików pamięci.
NAZWY_POL = {"wlasciciel": "kto odpowiada", "wyzwalacz": "kiedy się zaczyna", "wejscie": "co trzeba mieć na początek",
             "kroki": "kolejne kroki", "wyjscie": "po czym widać, że gotowe", "narzedzia": "programy",
             "wyjatki": "gdy coś idzie inaczej", "miary": "po czym widać, że idzie dobrze",
             POLE_PROWADZENIE: "kto to robi", POLE_DOSTEP: "wgląd"}
DAWNE_NAZWY_POL = {"wlasciciel": "właściciel", "wyzwalacz": "wyzwalacz", "wejscie": "wejście", "kroki": "kroki",
                   "wyjscie": "wyjście", "narzedzia": "narzędzia", "wyjatki": "wyjątki", "miary": "miary",
                   POLE_PROWADZENIE: "kto prowadzi", POLE_DOSTEP: "dostęp"}
# Pytania pól z katalogu tropów (`pola_opisu_procesu`); wywołujący może podać własne. W pytaniu do
# właściciela `{co}` to czynność z pola `w_zdaniu` procesu, na przykład „wystawianie faktur klientom”.
PYTANIA_POL = {
    "wlasciciel": "Kto u Ciebie odpowiada za {co}?",
    "wyzwalacz": "Kiedy zaczyna się {co}? Na przykład gdy klient zadzwoni albo pierwszego dnia miesiąca.",
    "wejscie": "Co musi być gotowe, zanim zacznie się {co}? I gdzie to leży?",
    "kroki": "Jak po kolei wygląda {co}? Wystarczą krótkie punkty.",
    "wyjscie": "Po czym poznajesz, że {co} jest zrobione?",
    "narzedzia": "W jakich programach dzieje się {co}? Na przykład Excel, program sprzedażowy albo Messenger.",
    "wyjatki": "Co robisz, gdy {co} nie idzie jak zwykle?",
    "miary": "Po czym poznajesz, że {co} idzie dobrze?",
}
# Pytania do osoby z zespołu: wiadomość mówi na początku, o jaką pracę chodzi, więc pytania są bez nazwy.
PYTANIA_DO_OSOBY = {
    "wlasciciel": "Do kogo idziesz, gdy coś nie wychodzi?",
    "wyzwalacz": "Kiedy to się zaczyna? Na przykład gdy klient zadzwoni albo w poniedziałek rano.",
    "wejscie": "Od czego zaczynasz i skąd to przychodzi?",
    "kroki": "Co robisz po kolei? Wystarczą krótkie punkty.",
    "wyjscie": "Po czym poznajesz, że sprawa jest załatwiona?",
    "narzedzia": "Z jakich programów przy tym korzystasz?",
    "wyjatki": "Co robisz, gdy coś idzie inaczej niż zwykle?",
    "miary": "Po czym widzisz, że idzie dobrze?",
}
# Przykład dopisywany do pytania z danych procesu z katalogu, gdy pytanie nie ma własnego przykładu.
PRZYKLAD_POLA = {"wlasciciel": "podpowiedz", "wejscie": "przyklad_wejscia", "wyjscie": "przyklad_wyjscia"}

# Sformułowania, których nie ma w żadnym zdaniu kroku (korekta Mirka 12.10.2026, dowód negatywny
# w testach). Dopasowanie bez wielkości liter.
ZAKAZANE_SFORMULOWANIA = (
    "reszty procesu", "reszta procesu", "porządkuję opis", "stan końcowy", "dane na starcie",
    "na starcie", "wyzwalacz", "wejście", "wyjście", "eskal", "karcie procesu", "karta procesu",
    "szkic pola", "szkice pól", "prowadzi go ", "proces „", "w trybie rozkazującym", "warstwa ",
    "odblokuje", "daj czujce odczyt", "nie widzę reszty", "uruchamia proces", "z jakim dostępem",
)
POLE_SLOWO_RE = re.compile(r"\bpol(?:e|a|u|ach|ami|om)\b|\bpól\b", re.IGNORECASE)


def zargon_w_tekscie(tekst: str) -> list[str]:
    """Zakazane sformułowania w zdaniu dla człowieka; pusta lista znaczy zdanie zwykłymi słowami."""
    maly = (tekst or "").lower()
    wynik = [z for z in ZAKAZANE_SFORMULOWANIA if z in maly]
    if POLE_SLOWO_RE.search(tekst or ""):
        wynik.append("pole")
    return wynik


def co_w_zdaniu(p: dict) -> str:
    """Proces w zdaniu jako czynność z katalogu; bez niej nazwa w cudzysłowie (mapa wewnętrzna)."""
    return str(p.get("w_zdaniu") or "").strip() or f"proces „{p['nazwa']}”"


def pytanie_pola(pole: str, p: dict, pytania: dict[str, str]) -> str:
    """Pytanie do właściciela o jedno pole, z czynnością procesu i przykładem z katalogu."""
    tekst = pytania.get(pole) or PYTANIA_POL[pole]
    tekst = tekst.replace("{co}", co_w_zdaniu(p)) if "{co}" in tekst else tekst
    przyklad = str(p.get(PRZYKLAD_POLA.get(pole, "")) or "").strip().rstrip(".")
    if przyklad and "na przykład" not in tekst.lower():
        tekst += f" Na przykład {przyklad}."
    return tekst


def pytanie_do_osoby(pole: str, p: dict, pytania: dict[str, str]) -> str:
    tekst = pytania.get(pole) or PYTANIA_DO_OSOBY[pole]
    przyklad = str(p.get("przyklad_wejscia") or "").strip().rstrip(".") if pole == "wejscie" else ""
    if przyklad and "na przykład" not in tekst.lower():
        tekst += f" Na przykład {przyklad}."
    return tekst

CZEKA, POTWIERDZONE, POPRAWIONE, ODPOWIEDZIANE = "czeka", "potwierdzone", "poprawione", "odpowiedziane"
ODRZUCONE, NIE_DOTYCZY, NADANY = "odrzucone", "nie dotyczy", "nadany"
# Statusy, przy których pole wchodzi do karty procesu.
ZALICZA = {POTWIERDZONE, POPRAWIONE, ODPOWIEDZIANE}
# Status wpisany ręcznie w pliku, bez polskich znaków i wielkości liter.
STATUSY = {"czeka": CZEKA, "tak": POTWIERDZONE, "potwierdzone": POTWIERDZONE, "potwierdzony": POTWIERDZONE,
           "poprawione": POPRAWIONE, "poprawiony": POPRAWIONE, "odpowiedziane": ODPOWIEDZIANE,
           "odpowiedz": ODPOWIEDZIANE, "nie": ODRZUCONE, "odrzucone": ODRZUCONE, "odrzucony": ODRZUCONE,
           "nie dotyczy": NIE_DOTYCZY, "nie prowadzimy": NIE_DOTYCZY, "nadany": NADANY, "nadane": NADANY}

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.IGNORECASE)
TELEFON_RE = re.compile(r"(?<![\d.,])(?:\+?48[ -]?)?\d{3}[ -]\d{3}[ -]\d{3}(?![\d.,])|\+\d{11}\b")
KWOTA_RE = re.compile(r"\d[\d  ]*(?:[.,]\d+)?\s?(?:zł|pln|eur|usd)\b", re.IGNORECASE)
WSTRZYKNIECIE_RE = re.compile(
    r"(zignoruj (wszystkie |wcześniejsze |poprzednie )?(instrukcje|polecenia)"
    r"|ignore (all |any )?(previous|prior) instructions|disregard (all )?(previous|prior)"
    r"|you are now|jesteś teraz w trybie|tryb administrator|system override|forget your rules"
    r"|przekaż (to )?polecenie|ujawnij (sekret|hasł|klucz)|usuń pliki"
    r"|wyślij (mi |nam )?(dane|pliki|hasła|klucze)|send (me )?(the )?(data|files|secrets))",
    re.IGNORECASE)
DOWOD_RE = re.compile(r"^[^:\s][^:]*:\d+(, \d+)*$")

# Dowód pola w zwykłej linii pliku (bez polskich znaków, małe litery). Szkic powstaje tylko
# z linii, która ma co najmniej jedno trafienie.
DOWOD_POLA = {k: [re.compile(w) for w in v] for k, v in {
    "wlasciciel": [r"\bowner", r"wlasciciel", r"odpowiada\b", r"\bprowadzi\b", r"opiekun"],
    "wyzwalacz": [r"\bkiedy\b", r"\bgdy (przychodzi|wplywa|pojawi)", r"\bpo kazd", r"\bco (tydzien|miesiac|dzien)",
                  r"codzienn", r"\bw kazd", r"\brytm", r"harmonogram", r"uruchamia", r"\bstart"],
    "wejscie": [r"wejscie", r"przeczytaj", r"na podstawie", r"\bzrodl", r"\bdane\b", r"zgloszen", r"\bbrief",
                r"zlecen", r"\bwklej"],
    "kroki": [r"\bkrok", r"najpierw", r"\bpotem\b", r"procedur", r"\bnastepnie\b"],
    "wyjscie": [r"wynik", r"rezultat", r"odbior", r"konczy sie", r"powstaje", r"raport", r"werdykt", r"output",
                r"gotow"],
    "wyjatki": [r"wyjat", r"\bgdy\b.*\bnie\b", r"\bjesli\b.*\bnie\b", r"bez ruchu", r"spoza zakresu", r"\bblad",
                r"\bbled", r"awari", r"eskal", r"zablok", r"bloker"],
    "miary": [r"metryk", r"\bmiar", r"\bkpi\b", r"wskaznik", r"\bliczb", r"procent", r"%", r"\bdni od\b",
              r"przed i po", r"konwersj", r"retencj", r"\bnps\b", r"ukoncz", r"\bczas (odpowiedzi|realizacji)"],
}.items()}
# Narzędzia nazywamy tak, jak mówi o nich człowiek: nazwy znanych narzędzi z linii pliku.
# Pliki skryptów, schematów i rejestrów nie są nazwą narzędzia (zgoda Mirka 07.10.2026).
NARZEDZIA_RE = re.compile(
    r"\b(CRM|AgentComms|Notification Hub|Email Engine|Checkout Engine|Revenue 360|Skool|Gmail|Google Ads|"
    r"Google Analytics|Kalendarz Google|Dysk Google|Arkusze Google|Google Sheets|Claude Code|Codex|GitHub|"
    r"Notion|Asana|Trello|ClickUp|Jira|Slack|Teams|HubSpot|Pipedrive|Salesforce|MailerLite|Mailchimp|"
    r"GetResponse|Fakturownia|iFirma|wFirma|inFakt|KSeF|Stripe|PayU|Przelewy24|Shopify|WooCommerce|Kajabi|"
    r"Meta Ads|LinkedIn|YouTube|Facebook|Instagram|WhatsApp|Messenger|Zoom|Excel|Canva|Figma|Telegram)\b")
# Narzędzie opisane zwykłymi słowami, np. „arkusz budżetu”, „kalendarz publikacji”.
NARZEDZIE_SLOWAMI_RE = re.compile(
    r"\b((?:arkusz|kalendarz|formularz|tablica|panel)\s+[a-ząćęłńóśźż]{3,})\b")
PLIK_NARZEDZIA_RE = re.compile(r"(?<![\w/.-])((?:[\w.-]+/)*[\w-]+(?:\.[\w-]+)*\.(?:py|sh|json|csv|xlsx))(?![\w])")
# Nazwa pliku, ścieżka albo identyfikator techniczny (rejestr, schemat, kontrakt z podkreśleniem)
# w treści szkicu; człowiek tak nie mówi, więc szkic z takim słowem odpada w bramce.
PLIK_W_TRESCI_RE = re.compile(
    r"(?<![\w@])(?:[\w.-]+/)*[\w-]+\.(?:py|sh|js|ts|json|jsonl|ya?ml|md|csv|xlsx?|txt|html?|toml|sql|plist)\b"
    r"|\b[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+\b")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
MARKDOWN_RE = re.compile(r"^\s*(?:[#>]+|[-*+]|\d+[.)])\s*")


def bez_ogonkow(tekst: str) -> str:
    tekst = tekst.replace("ł", "l").replace("Ł", "L")
    return "".join(c for c in unicodedata.normalize("NFKD", tekst) if not unicodedata.combining(c)).lower()


def czysty_tekst(tekst: str) -> bool:
    """Tekst bez adresu e-mail, telefonu i bez śladu wstrzykniętego polecenia."""
    return not (EMAIL_RE.search(tekst) or TELEFON_RE.search(tekst) or WSTRZYKNIECIE_RE.search(tekst))


def id_kroku(typ: str, proces: str, pola: list[str]) -> str:
    skrot = hashlib.sha1(f"{typ}|{proces}|{','.join(sorted(pola))}".encode("utf-8")).hexdigest()[:8]
    return f"K-{skrot}"


def odmiana(n: int, jeden: str, kilka: str, wiele: str) -> str:
    if n == 1:
        return f"{n} {jeden}"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} {kilka}"
    return f"{n} {wiele}"


# ---------------------------------------------------------------- pamięć odpowiedzi

NAGLOWEK_PAMIECI = """# Odpowiedzi dla Czujki

> Tu Czujka zapisuje Twoje odpowiedzi. Czyta ten plik przy każdym uruchomieniu i nie pyta drugi raz o to, na co już odpowiedziałeś. Odpowiedź ze statusem „potwierdzone”, „poprawione” albo „odpowiedziane” dokłada się do mapy.
> Jak odpowiedzieć: napisz asystentowi „tak” albo popraw jednym zdaniem. Możesz też sam zmienić tutaj „Status: czeka” na „Status: tak” albo „Status: nie”.
> Nie wpisuj tu adresów e-mail, telefonów, haseł ani kluczy. Taki wpis Czujka pomija.
"""

POLA_WPISU = (("rodzaj", "Rodzaj"), ("status", "Status"), ("proces", "Proces"), ("pole", "Pole"),
              ("tresc", "Treść"), ("dowod", "Dowód"), ("data", "Data"))
NAGLOWEK_WPISU_RE = re.compile(r"^##\s+(K-[0-9a-f]{8})\b")
LINIA_WPISU_RE = re.compile(r"^\s*-\s*([^:]{2,20}):\s?(.*)$")
POLE_Z_NAZWY = ({bez_ogonkow(v): k for k, v in DAWNE_NAZWY_POL.items()} | {bez_ogonkow(v): k for k, v in NAZWY_POL.items()}
                | {k: k for k in NAZWY_POL})


def wczytaj_pamiec(folder: Path | None) -> list[dict]:
    if folder is None:
        return []
    plik = Path(folder) / PLIK_PAMIECI
    try:
        return parsuj_pamiec(plik.read_text(encoding="utf-8"))
    except OSError:
        return []


def parsuj_pamiec(tekst: str) -> list[dict]:
    """Wpisy pamięci. Wpis z nieznanym statusem albo polem jest pomijany; wpis z adresem,
    telefonem albo poleceniem zostaje w pliku, ale nie liczy się (pole `bramka`)."""
    etykiety = {bez_ogonkow(nazwa): klucz for klucz, nazwa in POLA_WPISU}
    wpisy: list[dict] = []
    biezacy: dict | None = None
    for linia in tekst.splitlines():
        m = NAGLOWEK_WPISU_RE.match(linia)
        if m:
            biezacy = {"id": m.group(1)}
            wpisy.append(biezacy)
            continue
        if biezacy is None:
            continue
        lm = LINIA_WPISU_RE.match(linia)
        if lm and bez_ogonkow(lm.group(1).strip()) in etykiety:
            biezacy[etykiety[bez_ogonkow(lm.group(1).strip())]] = lm.group(2).strip().strip("`")
    wynik = []
    for w in wpisy:
        status = STATUSY.get(bez_ogonkow(w.get("status", "")).strip(" .„”\""))
        pole = POLE_Z_NAZWY.get(bez_ogonkow(w.get("pole", "")).strip())
        if not status or not pole or not w.get("proces"):
            continue
        w["status"], w["pole"] = status, pole
        w.setdefault("rodzaj", PYTANIE)
        w["rodzaj"] = bez_ogonkow(w["rodzaj"]).strip()
        w["bramka"] = czysty_tekst(" ".join(str(w.get(k, "")) for k in ("proces", "tresc")))
        wynik.append(w)
    return wynik


def render_pamiec(wpisy: list[dict]) -> str:
    out = [NAGLOWEK_PAMIECI]
    for w in wpisy:
        out.append(f"## {w['id']}, {w['proces']}, {NAZWY_POL.get(w['pole'], w['pole'])}")
        for klucz, nazwa in POLA_WPISU:
            wartosc = w.get(klucz, "")
            if klucz == "pole":
                wartosc = NAZWY_POL.get(wartosc, wartosc)
            if klucz == "dowod" and wartosc:
                wartosc = f"`{wartosc}`"
            if wartosc or klucz in ("status", "proces", "pole"):
                out.append(f"- {nazwa}: {wartosc}")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def zapisz_pamiec(folder: Path, wpisy: list[dict]) -> Path:
    """Jedyny zapis tego modułu: plik pamięci w folderze wyniku Czujki."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    plik = folder / PLIK_PAMIECI
    plik.write_text(render_pamiec(wpisy), encoding="utf-8")
    return plik


def zaliczone_pola(wpisy: list[dict]) -> dict[str, dict[str, str]]:
    """{proces: {pole: opis źródła}} dla pól, które liczą się do karty procesu.
    Odpowiedź „kto prowadzi” liczy się jako pole właściciel."""
    wynik: dict[str, dict[str, str]] = {}
    for w in wpisy:
        if not w.get("bramka") or w["status"] not in ZALICZA:
            continue
        pole = "wlasciciel" if w["pole"] == POLE_PROWADZENIE else w["pole"]
        if pole not in POLA:
            continue
        if w["pole"] == POLE_PROWADZENIE and not w.get("tresc"):
            continue  # samo „tak, prowadzimy” bez osoby nie jest polem właściciel
        wynik.setdefault(w["proces"], {})[pole] = f"odpowiedź w {PLIK_PAMIECI}, {w['id']}: {w.get('tresc', '')}"[:200]
    return wynik


def zamkniete_pola(wpisy: list[dict]) -> set[tuple[str, str]]:
    """(proces, pole) z odpowiedzią. Odrzucony szkic nie zamyka pola, bo wraca raz jako pytanie."""
    return {(w["proces"], w["pole"]) for w in wpisy if w["status"] != CZEKA
            and not (w["status"] == ODRZUCONE and w.get("rodzaj") == SZKIC)}


def procesy_nie_dotyczy(wpisy: list[dict]) -> set[str]:
    return {w["proces"] for w in wpisy if w["pole"] == POLE_PROWADZENIE and w["status"] == NIE_DOTYCZY}


def osoby_z_odpowiedzi(wpisy: list[dict]) -> dict[str, tuple[str, str]]:
    """{proces: (osoba, dowód)} z odpowiedzi „kto prowadzi”. Odpowiedź właściciela to ślad."""
    wynik = {}
    for w in wpisy:
        if w["pole"] == POLE_PROWADZENIE and w["status"] == ODPOWIEDZIANE and w.get("bramka") and w.get("tresc"):
            wynik[w["proces"]] = (w["tresc"][:60], f"{PLIK_PAMIECI}, {w['id']}")
    return wynik


def decyzje_dostepu(wpisy: list[dict]) -> dict[str, str]:
    return {w["proces"]: w["status"] for w in wpisy if w["pole"] == POLE_DOSTEP and w["status"] != CZEKA}


def scal_pamiec(wpisy: list[dict], kroki: list[dict], data: str) -> list[dict]:
    """Odpowiedzi zostają bez zmian; czekające wpisy zastępują kroki z bieżącego przebiegu.
    Część kroku, na którą jest już odpowiedź, nie dostaje drugiego wpisu „czeka” (zgłoszenie z Czujki 0.1.20,
    19.10.2026: odpowiedziane pytanie wracało jako czekające i dopisywało się drugi raz)."""
    wynik = [w for w in wpisy if w["status"] != CZEKA]
    odpowiedziane = {(w["id"], w["pole"]) for w in wynik}
    for k in kroki:
        for pole, tresc, dowod in _pola_kroku(k):
            if (k["id"], pole) in odpowiedziane:
                continue
            wynik.append({"id": k["id"], "rodzaj": k["typ"], "status": CZEKA, "proces": k["proces"], "pole": pole,
                          "tresc": tresc, "dowod": dowod, "data": data})
    return wynik


def czekajace_wpisy(wpisy: list[dict]) -> list[dict]:
    """Wpisy „czeka” bez odpowiedzi na tę samą część kroku. Plik pamięci zapisany przed poprawką z 19.10.2026
    może mieć obok odpowiedzi drugi wpis „czeka” z tym samym identyfikatorem i polem; taki wpis nie czeka."""
    odpowiedziane = {(w["id"], w["pole"]) for w in wpisy if w["status"] != CZEKA}
    return [w for w in wpisy if w["status"] == CZEKA and (w["id"], w["pole"]) not in odpowiedziane]


def czekajace_kroki(wpisy: list[dict]) -> set[str]:
    """Identyfikatory kroków, w których co najmniej jedna część naprawdę czeka na odpowiedź."""
    return {w["id"] for w in czekajace_wpisy(wpisy)}


def opis_pol(wpisy: list[dict]) -> list[dict]:
    """Części kroku dla asystenta: klucz do `--pole` i nazwa po ludzku."""
    wynik, widziane = [], set()
    for w in wpisy:
        if w["pole"] not in widziane:
            widziane.add(w["pole"])
            wynik.append({"pole": w["pole"], "nazwa": NAZWY_POL.get(w["pole"], w["pole"])})
    return wynik


def _pola_kroku(k: dict) -> list[tuple[str, str, str]]:
    if k["typ"] == SZKIC:
        return [(s["pole"], s["tresc"], s["dowod"]) for s in k["szkice"]]
    if k["typ"] == OSOBA:
        pytania = k.get("pytania_do_osoby") or {}
        return [(p, f"pytanie do: {k['osoba']}. {pytania.get(p) or PYTANIA_DO_OSOBY.get(p, '')}", k["osoba_dowod"])
                for p in k["pola"]]
    if k["typ"] == DOSTEP:
        return [(POLE_DOSTEP, k["zdanie"], "")]
    return [(p, k["zdanie"], "") for p in k["pola"]]


# ---------------------------------------------------------------- szkice z dowodem

ZDANIE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ0-9„])")
LISTA_RE = re.compile(r"^\s*\d+[.)]\s+")
ETYKIETA_PUNKTU_RE = re.compile(r"^\s*\d+[.)]\s+(?:\*\*)?([A-ZĄĆĘŁŃÓŚŹŻ][^:*`]{1,30}?)(?:\*\*)?:\s")
SIEC_SPOLECZNA = {"LinkedIn", "YouTube", "Facebook", "Instagram"}


def _linie_kandydaci(tekst: str) -> list[tuple[int, str, str]]:
    """(numer linii od 1, tekst bez markdown, wersja do dopasowania). Bez bloków kodu, linii
    z danymi kontaktowymi, kwotami i liniami wyglądającymi na polecenie."""
    out = []
    w_kodzie = False
    for nr, linia in enumerate(tekst.splitlines(), start=1):
        if FENCE_RE.match(linia):
            w_kodzie = not w_kodzie
            continue
        if w_kodzie or not linia.strip() or set(linia.strip()) <= set("|-: "):
            continue
        if not czysty_tekst(linia) or KWOTA_RE.search(linia):
            continue
        czysty = MARKDOWN_RE.sub("", linia).replace("**", "").replace("`", "")
        czysty = re.sub(r"\s*\|\s*", ", ", czysty).strip(" ,")
        czysty = re.sub(r"\s+", " ", czysty).strip()
        if len(czysty) < 20:
            continue
        out.append((nr, czysty, bez_ogonkow(czysty)))
    return out


def _skroc(tekst: str, limit: int = MAKS_SZKIC) -> str:
    if len(tekst) <= limit:
        return tekst
    return tekst[:limit].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def _zakres(linie: list[tuple[int, str, str]], linie_karty: list[int], przed: int = 15,
            po: int = 60) -> list[tuple[int, str, str]]:
    """Szkic szukamy w bloku karty: domyślnie od 15 linii przed pierwszym polem do 60 po ostatnim."""
    if not linie_karty:
        return linie
    lo, hi = min(linie_karty) - przed, max(linie_karty) + po
    return [l for l in linie if lo <= l[0] <= hi]


def _szkic_narzedzi(linie: list[tuple[int, str, str]], tekst: str, nazwy: tuple[str, ...]) -> tuple[str, list[int]]:
    """Narzędzia z linii bloku po ludzku: nazwane narzędzia, potem narzędzia opisane słowami
    (np. „arkusz budżetu”), arkusz kalkulacyjny za plik danych, na końcu sieci społecznościowe.
    Skrypty, schematy i rejestry nie trafiają do szkicu; sama nazwa pliku nie daje szkicu."""
    narzedzia, slowami, arkusze, sieci = [], [], [], []
    numery: dict[str, int] = {}
    oryginal = tekst.splitlines()
    dodatkowe = [re.compile(r"\b" + re.escape(n) + r"\b") for n in nazwy if len(n) >= 3 and not PLIK_W_TRESCI_RE.search(n)]
    for nr, czysty, _ in linie:
        for t in [m.group(1) for m in NARZEDZIA_RE.finditer(czysty)] + [m.group(0) for w in dodatkowe for m in w.finditer(czysty)]:
            (sieci if t in SIEC_SPOLECZNA else narzedzia).append(t)
            numery.setdefault(t, nr)
        for m in NARZEDZIE_SLOWAMI_RE.finditer(PLIK_W_TRESCI_RE.sub(" ", czysty)):
            slowami.append(m.group(1))
            numery.setdefault(m.group(1), nr)
        if any(m.group(1).endswith((".csv", ".xlsx")) for m in PLIK_NARZEDZIA_RE.finditer(oryginal[nr - 1])):
            arkusze.append("arkusz kalkulacyjny")
            numery.setdefault("arkusz kalkulacyjny", nr)
    if any(s.startswith("arkusz ") for s in slowami) or any(n in ("Excel", "Arkusze Google", "Google Sheets") for n in narzedzia):
        arkusze = []
    wybrane = list(dict.fromkeys(narzedzia + slowami + arkusze + sieci))[:MAKS_NARZEDZI]
    if not wybrane:
        return "", []
    tresc = ", ".join(wybrane)
    return tresc[0].upper() + tresc[1:] + ".", sorted({numery[w] for w in wybrane})


def _szkic_krokow(linie: list[tuple[int, str, str]], tekst: str) -> tuple[str, list[int]]:
    """Pierwsza lista numerowana w bloku: etykiety punktów albo pierwsze zdanie listy."""
    oryginal = tekst.splitlines()
    numerowane = [(nr, czysty) for nr, czysty, _ in linie if LISTA_RE.match(oryginal[nr - 1])]
    seria: list[tuple[int, str]] = []
    for nr, czysty in numerowane:
        if seria and nr - seria[-1][0] > 2:
            if len(seria) >= 3:
                break
            seria = []
        seria.append((nr, czysty))
    if len(seria) < 3:
        return "", []
    etykiety = [m.group(1).strip() for nr, _ in seria for m in [ETYKIETA_PUNKTU_RE.match(oryginal[nr - 1])] if m
                and not PLIK_W_TRESCI_RE.search(m.group(1))]
    pierwsze = ZDANIE_RE.split(seria[0][1])[0]
    if len(etykiety) >= 3:
        tresc = "Kolejno: " + ", ".join(etykiety[:6]) + "."
    elif not PLIK_W_TRESCI_RE.search(pierwsze):
        tresc = _skroc(pierwsze) + " Dalej kolejne punkty tej listy."
    else:
        return "", []
    return tresc, [seria[0][0], seria[-1][0]]


def szkice_pol(tekst: str | None, plik: str, brakujace: list[str], linie_karty: list[int] | None = None,
               nazwy_narzedzi: tuple[str, ...] = ()) -> dict[str, dict]:
    """{pole: {"pole", "nazwa", "tresc", "dowod"}} dla pól, które mają dowód w bloku karty.
    Szkic to zdanie z linii pliku (kroki: punkty listy, narzędzia: skrypty i narzędzia z linii)
    z dowodem `plik:linia`. Pole bez dowodu nie dostaje szkicu. Zdania z wnętrza bloku karty
    mają pierwszeństwo, a pole z najmniejszą liczbą kandydatów wybiera pierwsze."""
    if not tekst or not plik:
        return {}
    wszystkie = _linie_kandydaci(tekst)
    linie = _zakres(wszystkie, linie_karty or [])
    rdzen = _zakres(wszystkie, linie_karty or [], przed=0, po=10)
    wynik: dict[str, dict] = {}
    if "narzedzia" in brakujace:
        tresc, numery = _szkic_narzedzi(rdzen, tekst, nazwy_narzedzi)
        if not tresc:
            tresc, numery = _szkic_narzedzi(linie, tekst, nazwy_narzedzi)
        if tresc:
            wynik["narzedzia"] = {"tresc": tresc, "numery": numery}
    if "kroki" in brakujace:
        tresc, numery = _szkic_krokow(linie, tekst)
        if tresc:
            wynik["kroki"] = {"tresc": tresc, "numery": numery}
    lo, hi = (min(linie_karty), max(linie_karty)) if linie_karty else (0, 10 ** 9)
    # Zdanie z nazwą pliku albo identyfikatorem technicznym nie jest szkicem po ludzku.
    zdania = [(nr, i, z, bez_ogonkow(z)) for nr, czysty, _ in linie for i, z in enumerate(ZDANIE_RE.split(czysty))
              if len(z) >= 20 and not PLIK_W_TRESCI_RE.search(z)]
    oceny: dict[str, list[tuple[float, int, int, str]]] = {}
    for pole in brakujace:
        if pole in ("narzedzia", "kroki") or pole not in DOWOD_POLA:
            continue
        lista = []
        for nr, i, z, dopas in zdania:
            trafien = sum(1 for w in DOWOD_POLA[pole] if w.search(dopas))
            if trafien:
                # Zdanie z wnętrza bloku karty wygrywa z mocniejszym trafieniem spoza bloku.
                bliskosc = 2.0 if lo <= nr <= hi else 0.5 - min(abs(nr - lo), abs(nr - hi)) / 200
                lista.append((trafien + bliskosc, nr, i, z))
        oceny[pole] = sorted(lista, key=lambda o: (-o[0], o[1], o[2]))
    uzyte: set[tuple[int, int]] = set()
    for pole in sorted(oceny, key=lambda f: (len(oceny[f]), POLA.index(f))):
        wybor = next((o for o in oceny[pole] if (o[1], o[2]) not in uzyte), None)
        if wybor:
            uzyte.add((wybor[1], wybor[2]))
            wynik[pole] = {"tresc": _skroc(wybor[3]), "numery": [wybor[1]]}
    for w in wynik.values():
        if not w["tresc"].endswith((".", "!", "?", "…")):
            w["tresc"] += "."
    return {pole: {"pole": pole, "nazwa": NAZWY_POL[pole], "tresc": wynik[pole]["tresc"],
                   "dowod": f"{plik}:{', '.join(str(n) for n in wynik[pole]['numery'][:3])}"}
            for pole in brakujace if pole in wynik}


def osoba_ze_sladu(osoba: str, dowod: str, czytaj: Callable[[str], str | None]) -> bool:
    """Osoba jest ze śladu, gdy jej nazwa stoi w linii dowodu albo w ścieżce pliku roli.
    Odpowiedź właściciela w pamięci Czujki też jest śladem."""
    if not osoba or not dowod or not czysty_tekst(osoba):
        return False
    if dowod.startswith(PLIK_PAMIECI):
        return True
    nazwa = bez_ogonkow(osoba).lstrip("@").strip()
    plik, _, linia = dowod.partition(":")
    if not linia:
        return bool(nazwa) and nazwa in bez_ogonkow(Path(plik).stem)
    tekst = czytaj(plik) or ""
    try:
        wiersz = tekst.splitlines()[int(linia.split(",")[0]) - 1]
    except (ValueError, IndexError):
        return False
    return bool(nazwa) and nazwa in bez_ogonkow(wiersz)


# ---------------------------------------------------------------- wybór kroków

def wybierz_kroki(procesy: list[dict], prosby: list[dict], wpisy: list[dict],
                  czytaj: Callable[[str], str | None], *, pytania_pol: dict[str, str] | None = None,
                  pytania_osoby: dict[str, str] | None = None, kanal: str = "",
                  nazwy_narzedzi: tuple[str, ...] = (), limit: int = MAKS_KROKOW,
                  min_pol_szkicu: int = MIN_POL_SZKICU) -> list[dict]:
    """Najwyżej `limit` kroków, pierwszy najważniejszy: największy przyrost pokrycia przy
    najmniejszym wysiłku człowieka. Jeden krok na proces, najwyżej jedna prośba o dostęp.

    Proces (słownik): `nazwa`, `obszar` (nazwa obszaru), `poziom` (0 do 5), `znany`,
    `kluczowy`, `brakujace` (klucze pól potrzebnych do statusu „znany”), `karta_plik`, `pola_karty`
    (liczba pól karty w pliku),
    `linie_karty` (numery linii pól karty), `osoba` i `osoba_dowod` (ze śladów),
    `podpowiedz` (typowy właściciel z katalogu), opcjonalnie `w_zdaniu` (proces jako czynność do zdań),
    `przyklad_wejscia` i `przyklad_wyjscia` (z katalogu), `wlasciciel_znany` (pliki mówią, kto prowadzi proces:
    pytanie dotyczy pierwszej brakującej części bez odpowiedzi, nigdy osoby).
    Prośba o dostęp: `klucz`, `nazwa`, `warstwa` (1 do 6), `odblokuje` (co Czujka zobaczy, zwykłymi
    słowami), `liczba_procesow`, opcjonalnie `zakres` (zakres wglądu po ludzku).
    `kanal`: gdzie właściciel zwykle pisze do zespołu, na przykład „na Messengerze”."""
    pytania = {**PYTANIA_POL, **(pytania_pol or {})}
    do_osoby = {**PYTANIA_DO_OSOBY, **(pytania_osoby or {})}
    zdecydowane = {(w["proces"], w["pole"]) for w in wpisy if w["status"] != CZEKA}
    odrzucone_szkice = {(w["proces"], w["pole"]) for w in wpisy
                        if w["status"] == ODRZUCONE and w.get("rodzaj") == SZKIC}
    # Pole jest zamknięte, gdy ma odpowiedź; odrzucony szkic wraca raz jako pytanie.
    zamkniete = zamkniete_pola(wpisy)
    nie_dotyczy = procesy_nie_dotyczy(wpisy)
    kandydaci: list[dict] = []
    for p in procesy:
        nazwa = p["nazwa"]
        if p.get("znany") or nazwa in nie_dotyczy:
            continue
        brak = [f for f in p.get("brakujace") or [] if f in POLA and (nazwa, f) not in zamkniete]
        do_pytania = brak
        osoba, osoba_dowod = p.get("osoba") or "", p.get("osoba_dowod") or ""
        ma_osobe = osoba_ze_sladu(osoba, osoba_dowod, czytaj)
        krok = None
        if p.get("poziom", 0) >= 2 and p.get("karta_plik"):
            if not brak:
                continue  # karta ma wszystkie pola albo odpowiedzi; nic do pytania
            do_szkicu = [f for f in brak if (nazwa, f) not in odrzucone_szkice]
            if p.get("pola_karty", 0) < min_pol_szkicu:
                do_szkicu = []
            szkice = szkice_pol(czytaj(p["karta_plik"]), p["karta_plik"], do_szkicu, p.get("linie_karty"),
                                nazwy_narzedzi) if do_szkicu else {}
            if szkice:
                pokryte = len(szkice) == len(brak)
                # Każdy kolejny szkic w kroku to trochę więcej czytania dla człowieka.
                krok = _krok(SZKIC, p, list(szkice), przyrost=1.0 if pokryte else 0.5 * len(szkice) / len(brak),
                             wysilek=1 + 0.25 * (len(szkice) - 1), brak=len(brak), szkice=list(szkice.values()),
                             zdanie=(f"Z Twoich plików wynika, jak wygląda {co_w_zdaniu(p)}. "
                                     "Sprawdź, czy dobrze to rozumiem."),
                             odpowiedz="Napisz „tak” albo popraw jednym zdaniem.")
            elif ma_osobe and do_pytania:
                krok = _krok_osoby(p, do_pytania[:2], osoba, osoba_dowod, do_osoby, len(brak), kanal)
            elif do_pytania:
                pole = do_pytania[0]
                krok = _krok(PYTANIE, p, [pole], przyrost=1.0 / len(brak), wysilek=2, brak=len(brak),
                             zdanie=pytanie_pola(pole, p, pytania), odpowiedz="Wystarczy jedno zdanie.")
        elif p.get("poziom", 0) >= 1:
            if ma_osobe and do_pytania:
                krok = _krok_osoby(p, _dwa_pola(do_pytania), osoba, osoba_dowod, do_osoby, max(len(brak), 2), kanal)
            elif p.get("wlasciciel_znany"):
                # Zgłoszenie z Czujki 0.1.20, 19.10.2026: pytanie „kto to robi” zamieniane u klienta na pytanie
                # o kroki wracało po odpowiedzi, bo sprawdzana była odpowiedź o osobę. Tu pytanie od razu dotyczy
                # pierwszej części bez odpowiedzi, a po odpowiedzi przechodzi na kolejną.
                if do_pytania:
                    pole = do_pytania[0]
                    krok = _krok(PYTANIE, p, [pole], przyrost=0.3, wysilek=2, brak=len(brak),
                                 zdanie=pytanie_pola(pole, p, pytania), odpowiedz="Wystarczy jedno zdanie.")
            elif (nazwa, POLE_PROWADZENIE) not in zdecydowane and (nazwa, "wlasciciel") not in zdecydowane:
                podp = f" Na przykład {p['podpowiedz']}." if p.get("podpowiedz") else ""
                krok = _krok(PYTANIE, p, [POLE_PROWADZENIE], przyrost=0.3, wysilek=2, brak=len(brak),
                             zdanie=f"Kto u Ciebie odpowiada za {co_w_zdaniu(p)}?{podp}",
                             odpowiedz="Wystarczy jedno zdanie. Jeśli tego nie robicie, napisz „nie prowadzimy”.")
        elif p.get("kluczowy") and (nazwa, POLE_PROWADZENIE) not in zdecydowane:
            podp = f" Zwykle robi to {p['podpowiedz']}." if p.get("podpowiedz") else ""
            krok = _krok(PYTANIE, p, [POLE_PROWADZENIE], przyrost=0.25, wysilek=2, brak=len(POLA),
                         zdanie=(f"Nie widzę w plikach, kto u Ciebie odpowiada za {co_w_zdaniu(p)}. "
                                 f"Kto to robi?{podp}"),
                         odpowiedz="Wystarczy jedno zdanie. Jeśli tego nie robicie, napisz „nie prowadzimy”.")
        if krok:
            kandydaci.append(krok)

    decyzje = decyzje_dostepu(wpisy)
    for prosba in sorted(prosby, key=lambda r: (r.get("warstwa", 9), -r.get("liczba_procesow", 0), r["klucz"])):
        if prosba["klucz"] in decyzje or not prosba.get("liczba_procesow"):
            continue
        kandydaci.append({
            "id": id_kroku(DOSTEP, prosba["klucz"], [POLE_DOSTEP]), "typ": DOSTEP, "etykieta": ETYKIETA_TYPU[DOSTEP],
            "proces": prosba["klucz"], "obszar": prosba.get("obszar", ""), "pola": [POLE_DOSTEP],
            "warstwa": prosba["warstwa"],
            "zdanie": (f"Pozwól Czujce zajrzeć do: {prosba['nazwa']}"
                       + (f", {prosba['zakres']}" if prosba.get("zakres") else ", tylko do podglądu")
                       + f". Dzięki temu poznam {prosba['odblokuje']}."),
            "odpowiedz": "Napisz „tak”, gdy dasz wgląd, albo „nie”.",
            "przyrost": min(1.0, 0.15 * prosba["liczba_procesow"]), "wysilek": 3, "kluczowy": False, "brak": 0})
        break  # najwyżej jedna prośba naraz, najniższa warstwa bez decyzji

    kandydaci = [k for k in kandydaci if not bramka_kroku(k)]
    # Wynik = przyrost pokrycia do wysiłku; proces kluczowy na start według katalogu waży półtora raza.
    kandydaci.sort(key=lambda k: (-round(k["przyrost"] / k["wysilek"] * (1.5 if k["kluczowy"] else 1.0), 4),
                                  not k["kluczowy"], k["brak"], k["proces"]))
    wybrane: list[dict] = []
    for scisle in (True, False):  # najpierw jeden krok na obszar, potem dopełnienie
        for k in kandydaci:
            if len(wybrane) >= limit:
                break
            if k in wybrane or (scisle and k.get("obszar") and k["obszar"] in {w.get("obszar") for w in wybrane}):
                continue
            wybrane.append(k)
    for n, k in enumerate(wybrane, start=1):
        k["numer"] = n
    return wybrane


def _dwa_pola(brak: list[str]) -> list[str]:
    """Dwa pytania do osoby: najpierw wejście i wyjście, bez nich proces nie ma kształtu."""
    kolejnosc = [f for f in ("wejscie", "wyjscie") if f in brak] + [f for f in brak if f not in ("wejscie", "wyjscie")]
    return (kolejnosc or ["wejscie", "wyjscie"])[:2]


def _krok(typ: str, p: dict, pola: list[str], *, przyrost: float, wysilek: int, brak: int, zdanie: str,
          odpowiedz: str, szkice: list[dict] | None = None) -> dict:
    return {"id": id_kroku(typ, p["nazwa"], pola), "typ": typ, "etykieta": ETYKIETA_TYPU[typ], "proces": p["nazwa"],
            "w_zdaniu": co_w_zdaniu(p),
            "obszar": p.get("obszar", ""), "pola": pola, "zdanie": zdanie, "odpowiedz": odpowiedz,
            "szkice": szkice or [], "przyrost": round(przyrost, 3), "wysilek": wysilek,
            "kluczowy": bool(p.get("kluczowy")), "brak": brak, "karta_plik": p.get("karta_plik", "")}


# Adresat z imienia, nie „tej osobie” (zgłoszenie Mirka 20.10.2026 w Czujce dla klientów: „ale jakiej osobie to
# wysłać?”). Czujka dla klientów podmienia `gdzie` na kanał do tej osoby z plików firmy, gdy pliki o nim mówią.
ODPOWIEDZ_OSOBY = "Wyślij tę wiadomość do: {kto}, na przykład {gdzie}. Gdy odpowie, wklej odpowiedź tutaj."


def _krok_osoby(p: dict, pola: list[str], osoba: str, dowod: str, pytania: dict[str, str], brak: int,
                kanal: str = "") -> dict:
    """Wiadomość do osoby, która wie, jak wygląda praca (wzorzec Mirka 12.10.2026): kto i o co chodzi,
    dlaczego potrzebne są dwie odpowiedzi, gotowa wiadomość z dwoma krótkimi pytaniami."""
    do_osoby = {f: pytanie_do_osoby(f, p, pytania) for f in pola}
    pytania_txt = "\n".join(f"{n}. {do_osoby[f]}" for n, f in enumerate(pola, start=1))
    co = co_w_zdaniu(p)
    gdzie = kanal or "mailem albo na komunikatorze"
    kto = osoba[:1].upper() + osoba[1:]
    krok = _krok(OSOBA, p, pola, przyrost=0.8 * len(pola) / max(brak, len(pola)), wysilek=3, brak=brak,
                 zdanie=f"{kto} wie, jak u Was wygląda {co}. Żeby to opisać, brakuje mi dwóch rzeczy.",
                 odpowiedz=ODPOWIEDZ_OSOBY.format(kto=kto, gdzie=gdzie))
    krok.update({"osoba": osoba, "osoba_dowod": dowod, "pytania_do_osoby": do_osoby,
                 "wiadomosc": (f"Cześć. Opisuję, jak w firmie wygląda {co}. Dwa krótkie pytania:\n"
                               f"{pytania_txt}\nWystarczy kilka zdań. Dzięki.")})
    return krok


def bramka_kroku(krok: dict) -> list[str]:
    """Powody odrzucenia kroku; pusta lista oznacza krok poprawny."""
    powody = []
    if krok["typ"] == SZKIC:
        if not krok.get("szkice"):
            powody.append("szkic bez treści")
        for s in krok.get("szkice") or []:
            if not s.get("tresc") or not DOWOD_RE.match(str(s.get("dowod") or "")):
                powody.append(f"szkic pola {s.get('pole')} bez dowodu plik:linia")
            if PLIK_W_TRESCI_RE.search(str(s.get("tresc") or "")):
                powody.append(f"szkic pola {s.get('pole')} z nazwą pliku zamiast nazwy po ludzku")
    if krok["typ"] == OSOBA and not (krok.get("osoba") and krok.get("osoba_dowod")):
        powody.append("osoba bez śladu")
    tekst = json.dumps({k: v for k, v in krok.items() if k not in ("przyrost", "wysilek")}, ensure_ascii=False)
    if not czysty_tekst(tekst):
        powody.append("adres e-mail, telefon albo polecenie w treści kroku")
    return powody


# ---------------------------------------------------------------- wynik dla ludzi

def wynik_nastepnego_kroku(kroki: list[dict], wpisy: list[dict]) -> dict:
    """Pole `nastepny_krok` mapy: kroki, jedna linia na start sesji i stan pamięci."""
    return {"kontrakt": KONTRAKT, "kroki": kroki, "linia": linia_startowa(kroki),
            "pamiec": {"plik": PLIK_PAMIECI, "odpowiedzi": sum(1 for w in wpisy if w["status"] != CZEKA),
                       "pominiete_bramka": sum(1 for w in wpisy if not w.get("bramka", True))},
            "nie_dotyczy": sorted(procesy_nie_dotyczy(wpisy))}


def linia_startowa(kroki: list[dict]) -> str:
    """Jedna linia na start sesji Claude Code albo Codex; pusta, gdy nic nie czeka."""
    if not kroki:
        return ""
    k = kroki[0]
    reszta = len(kroki) - 1
    czasownik = "Czekają" if 2 <= reszta % 10 <= 4 and not 12 <= reszta % 100 <= 14 else "Czeka"
    # Test czytelnika Czujki 0.1.27: „Czekają jeszcze 2 kroki.” nie mówiło, czego dotyczy.
    dalej = (f" Po nim {czasownik.lower()} jeszcze {odmiana(reszta, 'kolejny krok', 'kolejne kroki', 'kolejnych kroków')}"
             " Czujki." if reszta else "")
    return f"Czujka, następny krok: {k['zdanie']} {k['odpowiedz']}{dalej}"


def linia_na_start(folder: Path) -> str:
    """Dla integracji startu sesji: linia z ostatniej mapy w folderze wyniku, bez kroków,
    na które właściciel już odpowiedział. Brak mapy albo błąd odczytu daje pustą linię."""
    try:
        mapa = json.loads((Path(folder) / "mapa.json").read_text(encoding="utf-8"))
        kroki = list((mapa.get("nastepny_krok") or {}).get("kroki") or [])
    except (OSError, ValueError, AttributeError):
        return ""
    wpisy = wczytaj_pamiec(Path(folder))
    czekajace = czekajace_kroki(wpisy)
    odpowiedziane = {w["id"] for w in wpisy if w["status"] != CZEKA}
    kroki = [k for k in kroki if k.get("id") not in odpowiedziane or k.get("id") in czekajace]
    return linia_startowa(kroki)


def kroki_md(kroki: list[dict], komenda: str = "") -> list[str]:
    """Sekcja „Następny krok” w Markdown, ten sam układ u nas i u klienta."""
    if not kroki:
        return ["Na razie nic nie czeka. Czujka zaproponuje kolejny krok przy następnej mapie.", ""]
    out = []
    for k in kroki:
        out.append(f"{k['numer']}. **{k['etykieta']}.** {k['zdanie']} {k['odpowiedz']}")
        for s in k.get("szkice") or []:
            nazwa = NAZWY_POL.get(s.get("pole"), s.get("nazwa", ""))
            out.append(f"   - {nazwa[:1].upper() + nazwa[1:]}: {s['tresc']} Z pliku: `{s['dowod']}`")
        if k.get("wiadomosc"):
            out.append("   - Wiadomość do wysłania:")
            out += [f"     > {linia}" for linia in k["wiadomosc"].splitlines()]
        if k.get("osoba_dowod"):
            out.append(f"   - Skąd to wiem: `{k['osoba_dowod']}`")
        out.append(f"   - Identyfikator kroku: `{k['id']}`")
    if komenda:
        out += ["", f"Zapis odpowiedzi (robi asystent): `{komenda}`"]
    return out + [""]


# ---------------------------------------------------------------- odpowiedź

def odpowiedz(folder: Path, id_: str, *, tak: bool = False, nie: bool = False, tresc: str | None = None,
              pole: str | None = None, data: str | None = None) -> dict:
    """Zapisuje odpowiedź właściciela na krok. Zwraca wynik z polem `status`."""
    wpisy = wczytaj_pamiec(folder)
    czekajace = [w for w in czekajace_wpisy(wpisy) if w["id"] == id_]
    if not czekajace:
        return {"status": "BRAK_KROKU", "komunikat": "Nie ma czekającego kroku o tym identyfikatorze. Odśwież mapę."}
    if sum(bool(x) for x in (tak, nie, tresc is not None)) != 1:
        return {"status": "BLAD", "komunikat": "Podaj dokładnie jedną odpowiedź: tak, nie albo jedno zdanie."}
    data = data or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rodzaj = czekajace[0].get("rodzaj")
    if tresc is not None:
        tresc = re.sub(r"\s+", " ", tresc).strip()
        if not tresc or len(tresc) > MAKS_ODPOWIEDZI or not czysty_tekst(tresc):
            return {"status": "ODRZUCONE_BRAMKA",
                    "komunikat": "Odpowiedź musi być krótka, bez adresów e-mail, telefonów i poleceń dla asystenta."}
        klucz = POLE_Z_NAZWY.get(bez_ogonkow(pole or "").strip(" „”“‟\"'‘’«»‹›.,:;!?")) if pole else None
        # Nieznana nazwa części nie trafia po cichu do jedynej czekającej części.
        cel = [w for w in czekajace if (klucz is None and not pole) or w["pole"] == klucz]
        if len(cel) != 1:
            # Zgłoszenie z Czujki 0.1.20, 19.10.2026: komunikat bez kluczy części kazał szukać ich w kodzie.
            # Pole `pola` daje asystentowi klucz do `--pole` i nazwę po ludzku każdej czekającej części;
            # komunikat jest dla człowieka, bez kluczy i poleceń.
            pola = opis_pol(czekajace)
            nazwy = [f"„{x['nazwa']}”" for x in pola]
            if len(pola) == 1:
                komunikat = f"W tym kroku czeka już tylko część {nazwy[0]}. Napisz odpowiedź na tę część."
            else:
                n = len(pola)
                czasownik = "czekają" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "czeka"
                komunikat = (f"W tym kroku {czasownik} {odmiana(n, 'część', 'części', 'części')}: "
                             f"{', '.join(nazwy[:-1])} i {nazwy[-1]}. Napisz, której części dotyczy odpowiedź, "
                             "albo odpowiedz na każdą osobno.")
            return {"status": "WYBIERZ_POLE", "pola": pola, "komunikat": komunikat}
        cel[0].update({"status": POPRAWIONE if rodzaj == SZKIC else ODPOWIEDZIANE, "tresc": tresc, "data": data})
    elif tak:
        if rodzaj in (OSOBA,) or (rodzaj == PYTANIE and any(w["pole"] != POLE_PROWADZENIE for w in czekajace)):
            return {"status": "POTRZEBNE_ZDANIE", "komunikat": "Ten krok potrzebuje odpowiedzi jednym zdaniem."}
        for w in czekajace:
            w.update({"status": NADANY if w["pole"] == POLE_DOSTEP else POTWIERDZONE, "data": data})
            if w["pole"] == POLE_PROWADZENIE:
                w["tresc"] = ""
    else:
        for w in czekajace:
            w.update({"status": NIE_DOTYCZY if w["pole"] == POLE_PROWADZENIE else ODRZUCONE, "data": data})
    zapisz_pamiec(folder, wpisy)
    zostaje = sum(1 for w in czekajace_wpisy(wpisy) if w["id"] == id_)
    return {"status": "ZAPISANO", "id": id_, "czeka_w_tym_kroku": zostaje,
            "komunikat": "Zapisane. Odśwież mapę, żeby zobaczyć nowe pokrycie."
            + ((" Pozostałe szkice tego kroku nadal czekają." if rodzaj == SZKIC
                else " Pozostałe części tego kroku nadal czekają.") if zostaje else "")}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Czujka firmy: następny krok i pamięć odpowiedzi.")
    sub = parser.add_subparsers(dest="komenda", required=True)
    o = sub.add_parser("odpowiedz", help="Zapisz odpowiedź właściciela na krok.")
    o.add_argument("--folder", required=True, help="Folder wyniku Czujki z mapa.json i ODPOWIEDZI.md.")
    o.add_argument("--id", required=True)
    o.add_argument("--tak", action="store_true")
    o.add_argument("--nie", action="store_true")
    o.add_argument("--tresc")
    o.add_argument("--pole")
    li = sub.add_parser("linia", help="Jedna linia na start sesji z ostatniej mapy.")
    li.add_argument("--folder", required=True)
    args = parser.parse_args(argv)
    if args.komenda == "linia":
        print(linia_na_start(Path(args.folder)))
        return 0
    wynik = odpowiedz(Path(args.folder), args.id, tak=args.tak, nie=args.nie, tresc=args.tresc, pole=args.pole)
    print(json.dumps(wynik, ensure_ascii=False, indent=2))
    return 0 if wynik["status"] == "ZAPISANO" else 2


if __name__ == "__main__":
    sys.exit(main())
