#!/usr/bin/env python3
"""Czujka firmy: postęp mapy według ośmiu napędów Octalysis, wspólny dla mapy u nas i trybu klienta.

Decyzja Mirka 08.10.2026: „Ja bym dodał grywalizację, IMO to ważne, aby motywować (gamification
Octalysis) do ukończenia badania i znalezienia wszystkich procesów” oraz „Pamiętaj, cel to pokrycie
100% procesów w firmie, które się dzieją, bo to idealne mięsko dla agentów, aby automatyzować.”
Projekt: karta produktu `PROJEKTY/NEXT-LEVEL/docs/CZUJKA_FIRMY_PRODUKT_2026-10.md`, sekcja
„Grywalizacja, osiem napędów Octalysis”, oraz `_support/docs/CZUJKA_FIRMY.md` sekcja 13.

Jedyny cel postępu to 100% procesów firmy opisanych do końca. Zasady, sprawdzane testami:
1. Zero sztucznych punktów. Poziom, cel tygodnia i odznaki liczą się wyłącznie z procesów
   opisanych do końca na mapie (status „znany”), seria wyłącznie z tygodni, w których właściciel
   odpowiedział na krok Czujki albo przybył proces opisany do końca. Samo uruchomienie mapy
   (także przez automat) nie przedłuża serii.
2. Procent postępu to dokładnie procent mapy. Bramka odrzuca blok z procentem wyższym niż mapa,
   odznakę obszaru bez procesu opisanego do końca i serię dłuższą niż liczba tygodni pracy.
3. Bez kar i znikania postępu. Przerwana seria nie jest karą: najdłuższa seria zostaje w pamięci,
   a napęd 8 (unikanie straty) mówi łagodnie tylko „ten trop czeka od 2 tygodni”.
4. Bez porównań z innymi firmami. Nic nie trafia do nas, więc nie ma z czym porównywać; tekst
   z porównaniem, średnią albo rankingiem odpada w bramce.
5. Nigdy w środku pracy. Odświeżenie mapy po odpowiedzi na krok (`w_trakcie`) nie pokazuje bloku
   i nie zużywa odkryć.
6. Wyłączalne jednym zdaniem: „wyłącz grywalizację”. Wyłączona grywalizacja nic nie liczy,
   nic nie pokazuje i nie dopisuje celu do linii na start sesji.

Stan postępu leży w `postep.json` w folderze wyniku Czujki (u nas `DO_OCENY/CZUJKA/`, u klienta
`czujka/`): historia procentów, tygodnie pracy, cel tygodnia, daty pierwszego pokazania kroków,
statusy procesów z poprzedniej mapy. Nic z tego pliku nie trafia do nas.

Opowieść z pieskiem Czujka i Gami (`PROJEKTY/NEXT-LEVEL/docs/CZUJKA_OPOWIESC.md`): rozdział progu
(start, 25, 50, 75 i 100%) stoi w bloku zawsze, a w momencie zdarzenia blok pokazuje rozdział tego
zdarzenia: przekroczony próg, obszar domknięty, nowy trop albo seria tygodni. Najwyżej jeden rozdział
naraz, pierwszeństwo w tej kolejności; zdarzenie, które przegrało, wraca przy kolejnej mapie (poza
nowym tropem, który i tak stoi w zdaniu pod kaflami). Przekroczony próg pokazuje przenikanie CSS
z grafiki poprzedniego progu, odznaka obszaru efekt pieczątki; `prefers-reduced-motion` wyłącza ruch.
Grafiki mapa kopiuje do podfolderu `grafiki/` folderu wyniku; brak pliku daje sam tekst.

Ten plik ma kopię w pakiecie skilla Next Level (`czujka/skill/czujka_postep.py`), odświeżaną
narzędziem `czujka/narzedzia/odswiez_postep.py`; test zgodności pilnuje identyczności bajtów.
Źródłem jest plik w AUTOFIRMIE (`_support/scripts/`). Tylko biblioteka standardowa, bez sieci.

Użycie (asystent, nie właściciel):
    python3 czujka_postep.py wylacz --folder FOLDER_WYNIKU
    python3 czujka_postep.py wlacz --folder FOLDER_WYNIKU
    python3 czujka_postep.py pokaz --folder FOLDER_WYNIKU
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

KONTRAKT = "czujka_postep_v1"
PLIK_POSTEPU = "postep.json"
PROGI = (25, 50, 75, 100)
CEL_TYGODNIA = 3
DNI_CZEKANIA = 14
MAKS_HISTORII = 120
MAKS_TYGODNI = 260
ZNANY, SLAD, NIEZNANY = "znany", "tylko ślad", "nieznany"
# Statusy odpowiedzi z `ODPOWIEDZI.md`, które są pracą właściciela (jak w `czujka_nastepny_krok.py`).
ODPOWIEDZI_PRACY = {"potwierdzone", "poprawione", "odpowiedziane", "odrzucone", "nie dotyczy", "nadany"}
ODPOWIEDZI_ZALICZONE = {"potwierdzone", "poprawione", "odpowiedziane"}
WYLACZONA, WLACZONA = "wylaczona", "wlaczona"

MISJA = ("Czujka szuka wszystkich procesów Twojej firmy, żeby agenci AI mogli przejąć powtarzalną pracę. "
         "Cel to 100% procesów opisanych do końca.")
WLASNOSC = "To Twoja mapa firmy. Zostaje u Ciebie i rośnie z każdym opisanym procesem."
WYLACZENIE = "Nie chcesz celów i serii? Napisz „wyłącz grywalizację”."

# Opowieść z pieskiem Czujka i Gami: klucze, teksty i pliki grafik z `PROJEKTY/NEXT-LEVEL/docs/CZUJKA_OPOWIESC.md`
# (tabela „Rozdziały”). Klucz rozdziału jest nazwą pliku `czujka-<klucz>.webp`. Grafiki zaakceptował Mirek
# 08.10.2026 („działaj” po zestawie startowym). Brak pliku grafiki daje sam tekst, bez błędu.
GRAFIKI_ZAAKCEPTOWANE = True
FOLDER_GRAFIK = "grafiki"  # podfolder folderu wyniku, do którego mapa kopiuje potrzebne grafiki
PROG, OBSZAR, TROP, SERIA = "prog", "obszar", "trop", "seria"
PIERWSZENSTWO = (PROG, OBSZAR, TROP, SERIA)  # najwyżej jeden rozdział naraz, w tej kolejności
ROZDZIAL_POZIOMU = {0: "start", 1: "start", 2: "prog-25", 3: "prog-50", 4: "prog-75", 5: "prog-100"}
KOLEJNOSC_PROGOW = ("start", "prog-25", "prog-50", "prog-75", "prog-100")
POLE_OBSZARU = "{najslabszy_obszar}"
DALEJ_NA_KONCU = ("Dalej: wybierz pierwszy proces do automatyzacji, a Czujka co tydzień sprawdzi, "
                  "czy mapa nadąża za firmą.")
BEZ_KTO = ("Nowy trop od: {kto}.", "Czujka znalazła nowy trop.")  # trop bez wskazanej osoby ani roli
ROZDZIALY = {
    "start": {"rodzaj": PROG, "tytul": "Pierwsza mapa", "tekst": (
        "Czujka obwąchała Twoją firmę i przyniosła Gami pierwszą mapę, trochę pogniecioną, ale już widać, które "
        "procesy mają opis. Dalej: opisz pierwszy proces z następnego kroku, Czujka pójdzie jego tropem.")},
    "prog-25": {"rodzaj": PROG, "tytul": "Pierwsza ćwiartka", "tekst": (
        "Pierwsza ćwiartka mapy leży rozłożona, a Czujka już wsadza nos pod kolejną fałdę. Dalej: "
        "{najslabszy_obszar}, tam mapa jest jeszcze najbardziej zagięta.")},
    "prog-50": {"rodzaj": PROG, "tytul": "Połowa firmy na papierze", "tekst": (
        "Połowa firmy na papierze, Gami usiadł na środku mapy i pokazuje Czujce resztę. Druga połowa zwykle jest "
        "grubsza, niż wygląda, więc dalej: {najslabszy_obszar}.")},
    "prog-75": {"rodzaj": PROG, "tytul": "Ostatni zagięty róg", "tekst": (
        "Został ostatni zagięty róg i Czujka ciągnie już smycz prosto do niego. Dalej: procesy, o których nikt "
        "nie mówi na zebraniach, zacznij od obszaru: {najslabszy_obszar}.")},
    "prog-100": {"rodzaj": PROG, "tytul": "Cała mapa rozłożona", "tekst": (
        "Cała mapa rozłożona, Czujka zasnęła z dumy, a Gami pierwszy raz nie ma czego szukać. Agenci mają pełny "
        "opis firmy; dalej wybierz pierwszy proces do automatyzacji, a Czujka co tydzień sprawdzi, czy mapa "
        "nadąża za firmą.")},
    "obszar-marketing": {"rodzaj": OBSZAR, "tytul": "Obszar opisany do końca", "tekst": (
        "Czujka wywęszyła, skąd przychodzą klienci, zanim ktokolwiek zdążył napisać posta. Marketing opisany, "
        "następny trop: {najslabszy_obszar}.")},
    "obszar-sprzedaz": {"rodzaj": OBSZAR, "tytul": "Obszar opisany do końca", "tekst": (
        "Czujka przyniosła zapieczętowaną kopertę: sprzedaż od pierwszego kontaktu do podpisu jest opisana. "
        "Następny trop: {najslabszy_obszar}.")},
    "obszar-obsluga": {"rodzaj": OBSZAR, "tytul": "Obszar opisany do końca", "tekst": (
        "Czujka zna już każdą drogę, którą klient wraca z pytaniem. Obsługa klienta opisana, następny trop: "
        "{najslabszy_obszar}.")},
    "obszar-operacje": {"rodzaj": OBSZAR, "tytul": "Obszar opisany do końca", "tekst": (
        "Faktury, umowy, zamówienia, cały papierowy las, a Czujka przeszła go bez zgubienia tropu. Operacje "
        "opisane, następny trop: {najslabszy_obszar}.")},
    "obszar-produkt": {"rodzaj": OBSZAR, "tytul": "Obszar opisany do końca", "tekst": (
        "Czujka obeszła całą drogę od zamówienia do oddania pracy klientowi i nigdzie nie skręciła w krzaki. "
        "Produkt i dostawa opisane, następny trop: {najslabszy_obszar}.")},
    "obszar-finanse": {"rodzaj": OBSZAR, "tytul": "Obszar opisany do końca", "tekst": (
        "Czujka nie liczy pieniędzy, ale wie już, którędy płyną. Finanse opisane, następny trop: "
        "{najslabszy_obszar}.")},
    "obszar-hr": {"rodzaj": OBSZAR, "tytul": "Obszar opisany do końca", "tekst": (
        "Od ogłoszenia o pracę do pierwszego dnia nowej osoby: Czujka obwąchała każdy krok i nikogo nie "
        "wystraszyła. HR opisany, następny trop: {najslabszy_obszar}.")},
    "obszar-prawo": {"rodzaj": OBSZAR, "tytul": "Obszar opisany do końca", "tekst": (
        "Najnudniejszy trop i najważniejszy przy pierwszej kontroli, a Czujka przeszła go bez marudzenia. Prawo "
        "i zgodność opisane, następny trop: {najslabszy_obszar}.")},
    "nowy-trop": {"rodzaj": TROP, "tytul": "Nowy trop", "tekst": (
        "Nowy trop od: {kto}. Gami dorysował go na mapie. Dalej: sprawdź opis tego procesu i wskaż, kto za "
        "niego odpowiada.")},
    "seria-tygodni": {"rodzaj": SERIA, "tytul": "Seria tygodni", "tekst": (
        "{liczba_tygodni}. tydzień z rzędu Czujka wraca z obchodu, Gami przestał już sprawdzać, czy przyjdzie. "
        "Dalej: zobacz, co zmieniło się od zeszłego tygodnia.")},
}
for _klucz, _r in ROZDZIALY.items():
    _r["plik"] = f"czujka-{_klucz}.webp"
OBSZARY_OPOWIESCI = tuple(k.removeprefix("obszar-") for k in ROZDZIALY if k.startswith("obszar-"))
ODZNAKI_OBSZAROW = {kod: {"plik": ROZDZIALY[f"obszar-{kod}"]["plik"]} for kod in OBSZARY_OPOWIESCI}
PIERWSZY, DOMKNIETY = "pierwszy_proces", "obszar_domkniety"

POROWNANIE_RE = re.compile(
    r"inn(e|ych|ymi|ym) firm|średni|ranking|percentyl|lepiej niż|gorzej niż|na tle|w porównaniu|"
    r"wyprzedzasz|najlepsz\w* firm", re.IGNORECASE)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.IGNORECASE)


# ---------------------------------------------------------------- liczby

def _procent(czesc: int, calosc: int) -> float:
    return round(100 * czesc / calosc, 1) if calosc else 0.0


def _proc_tekst(p: float) -> str:
    return f"{p:g}%".replace(".", ",")


def _sufit(licznik: int, mianownik: int) -> int:
    return -(-licznik // mianownik)


def poziom(znane: int, wszystkie: int) -> int:
    """0 bez procesu opisanego do końca, 1 od pierwszego, potem progi 25, 50, 75 i 100%."""
    if not wszystkie or znane <= 0:
        return 0
    return 1 + sum(1 for p in PROGI if znane * 100 >= p * wszystkie)


def nastepny_prog(znane: int, wszystkie: int) -> tuple[int, int] | None:
    """(próg w procentach, ile procesów opisanych do końca brakuje) albo None przy 100%."""
    for p in PROGI:
        potrzeba = _sufit(p * wszystkie, 100)
        if znane < potrzeba:
            return p, potrzeba - znane
    return None


def odmiana(n: int, jeden: str, kilka: str, wiele: str) -> str:
    if n == 1:
        return f"{n} {jeden}"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} {kilka}"
    return f"{n} {wiele}"


def _data(tekst: Any) -> date | None:
    try:
        return datetime.strptime(str(tekst)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def tydzien(d: date) -> str:
    rok, nr, _ = d.isocalendar()
    return f"{rok}-W{nr:02d}"


def poniedzialek(t: str) -> date | None:
    try:
        return datetime.strptime(t + "-1", "%G-W%V-%u").date()
    except ValueError:
        return None


def data_pl(d: date) -> str:
    return d.strftime("%d.%m.%Y")


# ---------------------------------------------------------------- stan

def wczytaj(folder: Path | None) -> dict:
    if folder is None:
        return {}
    try:
        stan = json.loads((Path(folder) / PLIK_POSTEPU).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return stan if isinstance(stan, dict) and stan.get("kontrakt") == KONTRAKT else {}


def zapisz(folder: Path, stan: dict) -> Path:
    """Jedyny zapis modułu: `postep.json` w folderze wyniku Czujki."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    plik = folder / PLIK_POSTEPU
    plik.write_text(json.dumps({**stan, "kontrakt": KONTRAKT}, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return plik


def wlaczona(stan: dict) -> bool:
    return stan.get("grywalizacja") != WYLACZONA


def ustaw(folder: Path, wlacz: bool) -> dict:
    stan = wczytaj(folder)
    stan["grywalizacja"] = WLACZONA if wlacz else WYLACZONA
    zapisz(folder, stan)
    return {"status": "ZAPISANO", "grywalizacja": stan["grywalizacja"],
            "komunikat": "Cele, serie i odznaki są włączone." if wlacz
            else "Wyłączone. Mapa pokazuje tylko pokrycie i następny krok. Napisz „włącz grywalizację”, żeby wróciły."}


# ---------------------------------------------------------------- seria tygodni

def tygodnie_pracy(wpisy: list[dict], historia: list[dict]) -> set[str]:
    """Tygodnie, w których właściciel odpowiedział na krok Czujki albo przybył proces opisany
    do końca. Samo uruchomienie mapy nie jest powrotem."""
    tygodnie = set()
    for w in wpisy:
        d = _data(w.get("data"))
        if d and w.get("status") in ODPOWIEDZI_PRACY and w.get("bramka", True):
            tygodnie.add(tydzien(d))
    for poprzedni, biezacy in zip(historia, historia[1:]):
        d = _data(biezacy.get("data"))
        if d and int(biezacy.get("znane") or 0) > int(poprzedni.get("znane") or 0):
            tygodnie.add(tydzien(d))
    return tygodnie


def seria(tygodnie: set[str], dzis: date) -> dict:
    """Bieżąca seria trwa, gdy ostatni tydzień pracy to ten albo poprzedni tydzień."""
    poniedzialki = sorted({p for p in (poniedzialek(t) for t in tygodnie) if p and p <= dzis})
    najdluzsza, biegnaca, poprzedni = 0, 0, None
    for p in poniedzialki:
        biegnaca = biegnaca + 1 if poprzedni and (p - poprzedni).days == 7 else 1
        najdluzsza = max(najdluzsza, biegnaca)
        poprzedni = p
    ten = dzis - timedelta(days=dzis.weekday())
    trwa = bool(poprzedni) and (ten - poprzedni).days <= 7
    return {"biezaca": biegnaca if trwa else 0, "najdluzsza": najdluzsza,
            "ostatni_tydzien_pracy": tydzien(poprzedni) if poprzedni else "",
            "w_tym_tygodniu": bool(poprzedni) and poprzedni == ten,
            "tygodni_pracy": len(poniedzialki)}


# ---------------------------------------------------------------- obliczenie

def _historia(stan: dict, wpis: dict | None) -> list[dict]:
    historia = [h for h in (stan.get("historia") or []) if isinstance(h, dict) and _data(h.get("data"))]
    if wpis:
        historia = [h for h in historia if h["data"] != wpis["data"]] + [wpis]
    return sorted(historia, key=lambda h: h["data"])[-MAKS_HISTORII:]


def cel_tygodnia(stan: dict, historia: list[dict], znane: int, wszystkie: int, dzis: date) -> dict:
    """Cel ustawiony przy pierwszej mapie tygodnia: trzy kolejne procesy opisane do końca,
    liczone od stanu na koniec poprzedniego tygodnia."""
    t = tydzien(dzis)
    cel = stan.get("cel_tygodnia") if isinstance(stan.get("cel_tygodnia"), dict) else {}
    if cel.get("tydzien") != t:
        ten = dzis - timedelta(days=dzis.weekday())
        przed = [h for h in historia if _data(h["data"]) < ten]
        start = min(int(przed[-1]["znane"]) if przed else znane, znane)
        cel = {"tydzien": t, "znane_start": start}
    start = int(cel["znane_start"])
    ile = max(0, min(CEL_TYGODNIA, wszystkie - start))
    zrobione = max(0, znane - start)
    return {"tydzien": t, "znane_start": start, "cel": ile, "zrobione": zrobione,
            "procent_celu": _procent(start + ile, wszystkie), "osiagniety": ile > 0 and zrobione >= ile}


def tydzien_temu(historia: list[dict], dzis: date) -> dict | None:
    """Porównanie wyłącznie z własną mapą: tydzień temu albo pierwsza mapa, gdy młodsza."""
    dzisiejszy = [h for h in historia if h["data"] == dzis.isoformat()]
    wczesniej = [h for h in historia if _data(h["data"]) < dzis]
    if not wczesniej or not dzisiejszy:
        return None
    granica = dzis - timedelta(days=7)
    stare = [h for h in wczesniej if _data(h["data"]) <= granica]
    bazowy, etykieta = (stare[-1], "tydzien_temu") if stare else (wczesniej[0], "na_starcie")
    teraz = dzisiejszy[-1]
    return {"etykieta": etykieta, "data": bazowy["data"], "procent_wtedy": bazowy["procent"],
            "znane_wtedy": bazowy["znane"], "procent_dzis": teraz["procent"], "znane_dzis": teraz["znane"],
            "wszystkie_dzis": teraz["wszystkie"], "przybylo": int(teraz["znane"]) - int(bazowy["znane"])}


def odznaki(pokrycie: dict) -> list[dict]:
    """Odznaka obszaru wynika wyłącznie z procesów opisanych do końca w tym obszarze."""
    wynik = []
    for kod, o in (pokrycie.get("obszary") or {}).items():
        znane, wszystkie = int(o.get("znane") or 0), int(o.get("wszystkie") or 0)
        if not wszystkie or znane <= 0:
            continue
        rodzaj = DOMKNIETY if znane >= wszystkie else PIERWSZY
        wynik.append({"obszar": kod, "nazwa": o.get("nazwa", kod), "rodzaj": rodzaj, "znane": znane,
                      "wszystkie": wszystkie, "plik": (ODZNAKI_OBSZAROW.get(kod) or {}).get("plik", "")})
    return wynik


def odkrycia(procesy: list[dict], poprzednie: dict, szukane: set[str]) -> list[dict]:
    """Nowe tropy: proces, którego poprzednia mapa nie widziała albo był nieznany, a teraz ma
    ślad. Bez poprzedniej mapy nie ma odkryć, bo wszystko byłoby nowe."""
    if not poprzednie:
        return []
    wynik = []
    for p in procesy:
        przed = poprzednie.get(p.get("nazwa"))
        if (przed is None or przed == NIEZNANY) and p.get("status") in (SLAD, ZNANY):
            wynik.append({"proces": p["nazwa"], "obszar": p.get("obszar_nazwa") or p.get("obszar", ""),
                          "nieszukany": p["nazwa"] not in szukane, "kto": _kto(p)})
    return sorted(wynik, key=lambda o: (not o["nieszukany"], o["proces"]))


def _kto(proces: dict) -> str:
    """Od kogo trop: rola zespołu (`@rola`) albo imię i nazwisko ze śladów, bez adresów i cyfr.
    Tekst rozdziału ma formę bez rodzaju („Nowy trop od: Ania.”), więc imię nie wymaga odmiany."""
    owner = proces.get("owner") or proces.get("osoba") or ""
    pierwszy = str(owner[0] if isinstance(owner, list) and owner else owner if isinstance(owner, str) else "").strip()
    if re.fullmatch(r"@[a-z][a-z0-9_-]{1,30}", pierwszy) or re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+){0,3}", pierwszy):
        return pierwszy[:40]
    return ""


def _proc_obszaru(o: dict) -> float:
    return float(o["procent"]) if o.get("procent") is not None else _procent(int(o.get("znane") or 0),
                                                                             int(o.get("wszystkie") or 0))


def najslabszy_obszar(pokrycie: dict) -> str:
    """Nazwa obszaru z najniższym pokryciem poniżej 100%; pusta, gdy wszystkie są opisane do końca."""
    kandydaci = [o for o in (pokrycie.get("obszary") or {}).values()
                 if int(o.get("wszystkie") or 0) > 0 and int(o.get("znane") or 0) < int(o.get("wszystkie") or 0)]
    if not kandydaci:
        return ""
    return str(min(kandydaci, key=_proc_obszaru).get("nazwa") or "")


def _mala(nazwa: str) -> str:
    return nazwa if len(nazwa) > 1 and nazwa[1].isupper() else nazwa[:1].lower() + nazwa[1:]


def wypelnij(tekst: str, najslabszy: str, kto: str = "", liczba_tygodni: int = 0) -> str:
    """Pola tekstu rozdziału. Obszar zawsze w mianowniku, po dwukropku („Następny trop: finanse
    i księgowość”, „zacznij od obszaru: hr i rekrutacja”), żeby nazwa nie wymagała odmiany. Bez obszaru
    poniżej 100% zdanie z polem zastępuje zdanie końcowe rozdziału `prog-100` o wyborze procesu do
    automatyzacji. Trop bez osoby ani roli dostaje zdanie bez pola `{kto}`."""
    if najslabszy:
        tekst = tekst.replace(POLE_OBSZARU, _mala(najslabszy))
    elif POLE_OBSZARU in tekst:
        for wzor in (r",\s*(?:więc\s+)?(?:następny trop|dalej):\s*\{najslabszy_obszar\}[^.]*\.",
                     r"\.\s*(?:Następny trop|Dalej):[^.]*\{najslabszy_obszar\}[^.]*\."):
            tekst = re.sub(wzor, ". " + DALEJ_NA_KONCU, tekst)
    if not kto:
        tekst = tekst.replace(*BEZ_KTO)
    return tekst.replace("{kto}", kto).replace("{liczba_tygodni}", str(liczba_tygodni))


def _rozdzial(klucz: str, pokrycie: dict, **pola: Any) -> dict:
    r = ROZDZIALY[klucz]
    return {"klucz": klucz, "rodzaj": r["rodzaj"], "tytul": r["tytul"], "plik": r["plik"],
            "tekst": wypelnij(r["tekst"], najslabszy_obszar(pokrycie), pola.get("kto", ""),
                              int(pola.get("liczba_tygodni") or 0)),
            "obszar": pola.get("obszar", ""), "zdarzenie": False, "poprzedni_plik": ""}


def wybierz_rozdzial(stan: dict, pokrycie: dict, poz: int, odznaki_: list[dict], nowe_tropy: list[dict],
                     ser: dict, t: str) -> tuple[dict, dict]:
    """Jeden rozdział do pokazania i zmiany stanu opowieści. Zdarzenia według pierwszeństwa:
    przekroczony próg, obszar domknięty, nowy trop, seria tygodni. Bez zdarzenia stoi rozdział progu."""
    klucz_progu = ROZDZIAL_POZIOMU[poz]
    pokazany = stan.get("rozdzial_progu") if stan.get("rozdzial_progu") in KOLEJNOSC_PROGOW else ""
    pokazane_obszary = [o for o in (stan.get("obszary_pokazane") or []) if o in OBSZARY_OPOWIESCI]
    zmiany: dict = {}
    zdarzenia: list[tuple[str, dict]] = []
    if not pokazany or KOLEJNOSC_PROGOW.index(klucz_progu) > KOLEJNOSC_PROGOW.index(pokazany):
        r = _rozdzial(klucz_progu, pokrycie)
        if pokazany:
            r["poprzedni_plik"] = ROZDZIALY[pokazany]["plik"]
        zdarzenia.append((PROG, r))
    for o in odznaki_:
        if o["rodzaj"] == DOMKNIETY and o["obszar"] in OBSZARY_OPOWIESCI and o["obszar"] not in pokazane_obszary:
            zdarzenia.append((OBSZAR, _rozdzial(f"obszar-{o['obszar']}", pokrycie, obszar=o["obszar"])))
            break
    trop = next((o for o in nowe_tropy if o.get("nieszukany")), None)
    if trop:
        zdarzenia.append((TROP, _rozdzial("nowy-trop", pokrycie, kto=trop.get("kto"))))
    if ser.get("biezaca", 0) >= 2 and ser.get("w_tym_tygodniu") and stan.get("seria_pokazana") != t:
        zdarzenia.append((SERIA, _rozdzial("seria-tygodni", pokrycie, liczba_tygodni=ser["biezaca"])))
    zdarzenia.sort(key=lambda z: PIERWSZENSTWO.index(z[0]))
    if zdarzenia:
        rodzaj, r = zdarzenia[0]
        r["zdarzenie"] = True
        if rodzaj == OBSZAR:
            zmiany["obszary_pokazane"] = sorted(set(pokazane_obszary) | {r["obszar"]})
        if rodzaj == SERIA:
            zmiany["seria_pokazana"] = t
    else:
        r = _rozdzial(klucz_progu, pokrycie)
    # Próg ma najwyższe pierwszeństwo, więc wzrost zawsze jest pokazanym zdarzeniem; spadek pokrycia
    # nie jest zdarzeniem i rozdział progu idzie za mapą bez animacji.
    zmiany["rozdzial_progu"] = klucz_progu
    return r, zmiany


def oblicz(pokrycie: dict, procesy: list[dict], kroki: list[dict], wpisy: list[dict], stan: dict,
           dzis: date, *, w_trakcie: bool = False) -> tuple[dict, dict]:
    """Zwraca (postęp do pokazania, nowy stan). Wyłączona grywalizacja nie zmienia stanu."""
    stan = dict(stan or {})
    if not wlaczona(stan):
        return {"kontrakt": KONTRAKT, "wlaczona": False, "pokaz": False}, stan
    znane, wszystkie = int(pokrycie.get("znane") or 0), int(pokrycie.get("wszystkie") or 0)
    procent = float(pokrycie.get("procent") or 0.0)
    historia = _historia(stan, {"data": dzis.isoformat(), "znane": znane, "wszystkie": wszystkie,
                                "procent": procent})
    cel = cel_tygodnia(stan, historia, znane, wszystkie, dzis)
    tygodnie = set(stan.get("tygodnie_pracy") or []) | tygodnie_pracy(wpisy, historia)
    tygodnie = set(sorted(t for t in tygodnie if poniedzialek(t))[-MAKS_TYGODNI:])
    ser = seria(tygodnie, dzis)
    odpowiedzi_tygodnia = sum(1 for w in wpisy if w.get("status") in ODPOWIEDZI_ZALICZONE and w.get("bramka", True)
                              and _data(w.get("data")) and tydzien(_data(w.get("data"))) == cel["tydzien"])
    # Napęd 8 łagodnie: od kiedy krok czeka, liczone od pierwszego pokazania tego kroku.
    stare_czeka = stan.get("czeka_od") if isinstance(stan.get("czeka_od"), dict) else {}
    czeka_od = {k["id"]: stare_czeka.get(k["id"], dzis.isoformat()) for k in kroki if k.get("id")}
    najstarszy = None
    for k in kroki:
        d = _data(czeka_od.get(k.get("id")))
        if d and (dzis - d).days >= DNI_CZEKANIA and (najstarszy is None or d < najstarszy[1]):
            najstarszy = (k, d)
    szukane = {k.get("proces") for k in kroki} | {w.get("proces") for w in wpisy}
    poprzednie = stan.get("statusy") if isinstance(stan.get("statusy"), dict) else {}
    nowe = [] if w_trakcie else odkrycia(procesy, poprzednie, szukane)
    poz = poziom(znane, wszystkie)
    od = odznaki(pokrycie)
    rozdzial, zmiany_opowiesci = wybierz_rozdzial(stan, pokrycie, poz, od, nowe, ser, tydzien(dzis))
    prog = nastepny_prog(znane, wszystkie)
    osoba = next((k for k in kroki if k.get("typ") == "osoba"), None)
    postep = {
        "kontrakt": KONTRAKT, "wlaczona": True, "pokaz": not w_trakcie, "data": dzis.isoformat(),
        "procent": procent, "znane": znane, "wszystkie": wszystkie,
        "poziom": poz, "tytul_poziomu": ROZDZIALY[ROZDZIAL_POZIOMU[poz]]["tytul"], "rozdzial": rozdzial,
        "nowy_poziom": poz > int(stan.get("poziom_najwyzszy") or 0),
        "nastepny_prog": {"prog": prog[0], "brakuje": prog[1]} if prog else None,
        "cel_tygodnia": {**cel, "odpowiedzi_w_tygodniu": odpowiedzi_tygodnia},
        "seria": ser, "tydzien_temu": tydzien_temu(historia, dzis), "odznaki": od,
        "odkrycia": nowe,
        "czeka": ({"proces": najstarszy[0].get("proces", ""), "od": najstarszy[1].isoformat(),
                   "tygodnie": (dzis - najstarszy[1]).days // 7} if najstarszy else None),
        "osoba": ({"proces": osoba.get("proces", ""), "osoba": osoba.get("osoba", "")} if osoba else None),
        "wybor": len(kroki) > 1,
        "grafiki": [],
    }
    bledy = bramka_postepu(postep, pokrycie)
    if bledy:  # fail closed: blok z błędem nie pokazuje się wcale
        postep = {"kontrakt": KONTRAKT, "wlaczona": True, "pokaz": False, "bledy": bledy}
    nowy = {**stan, "grywalizacja": WLACZONA, "historia": historia, "tygodnie_pracy": sorted(tygodnie),
            "czeka_od": czeka_od, "cel_tygodnia": {"tydzien": cel["tydzien"], "znane_start": cel["znane_start"]},
            "poziom_najwyzszy": max(poz, int(stan.get("poziom_najwyzszy") or 0)),
            "najdluzsza_seria": max(ser["najdluzsza"], int(stan.get("najdluzsza_seria") or 0))}
    if not w_trakcie:
        # Nigdy w środku pracy: odświeżenie po odpowiedzi nie zużywa zdarzeń opowieści.
        nowy["statusy"] = {p["nazwa"]: p.get("status", "") for p in procesy if p.get("nazwa")}
        if postep.get("pokaz"):
            nowy.update(zmiany_opowiesci)
    return postep, nowy


# ---------------------------------------------------------------- bramka

def bramka_postepu(postep: dict, pokrycie: dict) -> list[str]:
    """Błędy, przy których blok postępu nie może się pokazać."""
    bledy = []
    if float(postep.get("procent") or 0) > float(pokrycie.get("procent") or 0):
        bledy.append("procent postępu wyższy niż procent mapy")
    if int(postep.get("znane") or 0) > int(pokrycie.get("znane") or 0):
        bledy.append("więcej procesów opisanych do końca niż na mapie")
    obszary = pokrycie.get("obszary") or {}
    for o in postep.get("odznaki") or []:
        z = obszary.get(o.get("obszar")) or {}
        if int(z.get("znane") or 0) <= 0:
            bledy.append(f"odznaka obszaru {o.get('obszar')} bez procesu opisanego do końca")
        if o.get("rodzaj") == DOMKNIETY and int(z.get("znane") or 0) < int(z.get("wszystkie") or 1):
            bledy.append(f"obszar {o.get('obszar')} oznaczony jako domknięty bez kompletu procesów")
    ser = postep.get("seria") or {}
    if int(ser.get("biezaca") or 0) > int(ser.get("tygodni_pracy") or 0):
        bledy.append("seria dłuższa niż liczba tygodni z powrotem")
    poz = poziom(int(pokrycie.get("znane") or 0), int(pokrycie.get("wszystkie") or 0))
    if postep.get("poziom") != poz:
        bledy.append("poziom niezgodny z mapą")
    if isinstance(postep.get("rozdzialy"), list) and len(postep["rozdzialy"]) > 1:
        bledy.append("dwa rozdziały opowieści naraz")
    r = postep.get("rozdzial") or {}
    if r.get("klucz") not in ROZDZIALY or r.get("rodzaj") != ROZDZIALY.get(r.get("klucz"), {}).get("rodzaj"):
        bledy.append("rozdział spoza opowieści")
    elif r["rodzaj"] == PROG and KOLEJNOSC_PROGOW.index(r["klucz"]) > KOLEJNOSC_PROGOW.index(ROZDZIAL_POZIOMU[poz]):
        bledy.append(f"rozdział {r['klucz']} bez osiągnięcia progu")
    elif r["rodzaj"] == OBSZAR:
        z = obszary.get(r.get("obszar")) or {}
        if not int(z.get("wszystkie") or 0) or int(z.get("znane") or 0) < int(z.get("wszystkie") or 0):
            bledy.append(f"rozdział obszaru {r.get('obszar')} bez kompletu procesów")
    if "{" in str(r.get("tekst") or "") or "}" in str(r.get("tekst") or ""):
        bledy.append("niewypełnione pole w tekście rozdziału")
    tekst = " ".join(zdania(postep)) if not bledy else ""
    if POROWNANIE_RE.search(tekst):
        bledy.append("porównanie z innymi firmami")
    if EMAIL_RE.search(tekst):
        bledy.append("adres e-mail w bloku postępu")
    return bledy


# ---------------------------------------------------------------- tekst

def zdania_kafli(postep: dict) -> list[dict]:
    """Cztery kafle bloku: cel tygodnia, tydzień temu i dziś, seria, następny próg."""
    cel = postep["cel_tygodnia"]
    if cel["cel"]:
        # Test czytelnika Czujki 0.1.27: procent celu liczy tylko procesy opisane do końca, więc mógł być niższy niż
        # mapa, która liczy też opisane częściowo; cel mówi teraz tylko, ile dowolnych procesów opisać.
        tekst_celu = f"Opisz do końca {odmiana(cel['cel'], 'dowolny proces', 'dowolne procesy', 'dowolnych procesów')}."
        if cel["osiagniety"]:
            tekst_celu = "Cel tygodnia osiągnięty. Każdy kolejny opisany proces to dalsza droga do 100%."
        wartosc = f"{cel['zrobione']} z {cel['cel']}"
    else:
        tekst_celu, wartosc = "Wszystkie procesy z mapy są opisane do końca.", "100%"
    kafle = [{"tytul": "Cel tygodnia", "wartosc": wartosc, "tekst": tekst_celu}]
    tt = postep.get("tydzien_temu")
    if tt:
        kiedy = "Tydzień temu" if tt["etykieta"] == "tydzien_temu" else f"Na starcie {data_pl(_data(tt['data']))}"
        przybylo = (f" Przybyło {odmiana(tt['przybylo'], 'proces opisany', 'procesy opisane', 'procesów opisanych')} do końca."
                    if tt["przybylo"] > 0 else " Kolejny opisany proces podniesie ten procent.")
        kafle.append({"tytul": "Tydzień temu i dziś",
                      "wartosc": f"{_proc_tekst(tt['procent_wtedy'])} i {_proc_tekst(tt['procent_dzis'])}",
                      "tekst": f"{kiedy}: {tt['znane_wtedy']} z {tt['wszystkie_dzis']}, dziś: {tt['znane_dzis']} "
                               f"z {tt['wszystkie_dzis']}.{przybylo}"})
    else:
        kafle.append({"tytul": "Tydzień temu i dziś", "wartosc": _proc_tekst(postep["procent"]),
                      "tekst": "To pierwsza mapa. Przy kolejnej zobaczysz tu, ile procesów przybyło."})
    ser = postep["seria"]
    if ser["biezaca"]:
        tekst = (f"{odmiana(ser['biezaca'], 'tydzień', 'tygodnie', 'tygodni')} z rzędu z odpowiedzią dla Czujki."
                 + ("" if ser["w_tym_tygodniu"] else " Jedna odpowiedź w tym tygodniu przedłuża serię."))
    elif ser["najdluzsza"]:
        tekst = (f"Najdłuższa seria: {odmiana(ser['najdluzsza'], 'tydzień', 'tygodnie', 'tygodni')}. "
                 "Jedna odpowiedź na krok w tym tygodniu zaczyna nową.")
    else:
        tekst = "Seria zaczyna się od pierwszej odpowiedzi na krok Czujki."
    kafle.append({"tytul": "Seria tygodni", "wartosc": str(ser["biezaca"]), "tekst": tekst})
    prog = postep.get("nastepny_prog")
    if prog:
        kafle.append({"tytul": "Następny próg", "wartosc": f"{prog['prog']}%",
                      "tekst": f"Brakuje {odmiana(prog['brakuje'], 'procesu', 'procesów', 'procesów')} opisanych do końca."})
    else:
        kafle.append({"tytul": "Następny próg", "wartosc": "100%", "tekst": "Mapa jest pełna."})
    return kafle


def zdania_dodatkowe(postep: dict) -> list[str]:
    """Najwyżej po jednym zdaniu na napęd 3, 5, 6 i 7 oraz 8, bez wypełniaczy."""
    out = []
    if postep.get("odkrycia"):
        o = postep["odkrycia"][0]
        out.append(f"Czujka sama znalazła nowy trop: {o['proces']}."
                   + (" Nie było go w Twoich krokach." if o["nieszukany"] else ""))
    if postep.get("czeka"):
        c = postep["czeka"]
        out.append(f"Ten trop czeka od {odmiana(c['tygodnie'], 'tygodnia', 'tygodni', 'tygodni')}: {c['proces']}. "
                   "Jedna odpowiedź wystarczy.")
    if postep.get("osoba") and postep["osoba"].get("osoba"):
        o = postep["osoba"]
        out.append(f"Ten proces zna {o['osoba']}: {o['proces']}. Dwie krótkie odpowiedzi tej osoby dołożą go do mapy.")
    if postep.get("wybor"):
        out.append("Ty wybierasz, od którego kroku zaczynasz dziś.")
    return out


def zdanie_odznak(postep: dict) -> str:
    od = postep.get("odznaki") or []
    domkniete = [o["nazwa"] for o in od if o["rodzaj"] == DOMKNIETY]
    pierwsze = [o["nazwa"] for o in od if o["rodzaj"] == PIERWSZY]
    czesci = []
    if domkniete:
        czesci.append("obszar domknięty: " + ", ".join(domkniete))
    if pierwsze:
        czesci.append("pierwszy proces opisany do końca: " + ", ".join(pierwsze))
    if not czesci:
        return "Odznaki obszarów: pierwsza przyjdzie z pierwszym procesem opisanym do końca w obszarze."
    return "Odznaki obszarów, " + "; ".join(czesci) + "."


def tekst_rozdzialu(postep: dict) -> str:
    """Rozdział opowieści jednym akapitem; rozdział zdarzenia innego niż próg dostaje tytuł."""
    r = postep.get("rozdzial") or {}
    if r.get("rodzaj") == PROG or not r.get("tytul"):
        return str(r.get("tekst") or "")
    return f"{r['tytul']}. {r.get('tekst') or ''}".strip()


def zdania(postep: dict) -> list[str]:
    """Cały tekst bloku w kolejności pokazania; pusta lista, gdy bloku nie pokazujemy."""
    if not postep.get("pokaz"):
        return []
    out = [f"Poziom {postep['poziom']} z 5: {postep['tytul_poziomu']}.", tekst_rozdzialu(postep), MISJA]
    out += [f"{k['tytul']}: {k['wartosc']}. {k['tekst']}" for k in zdania_kafli(postep)]
    out.append(zdanie_odznak(postep))
    out += zdania_dodatkowe(postep)
    out += [WLASNOSC, WYLACZENIE]
    return out


def linia_celu(postep_albo_stan: dict, pokrycie: dict | None = None, dzis: date | None = None) -> str:
    """Krótki dopisek do linii na start sesji: cel tygodnia. Pusty, gdy grywalizacja wyłączona."""
    if postep_albo_stan.get("kontrakt") == KONTRAKT and "cel_tygodnia" in postep_albo_stan \
            and "zrobione" in (postep_albo_stan.get("cel_tygodnia") or {}):
        cel = postep_albo_stan["cel_tygodnia"]
    else:
        if not wlaczona(postep_albo_stan) or not pokrycie or dzis is None:
            return ""
        historia = _historia(postep_albo_stan, None)
        cel = cel_tygodnia(postep_albo_stan, historia, int(pokrycie.get("znane") or 0),
                           int(pokrycie.get("wszystkie") or 0), dzis)
    if postep_albo_stan.get("wlaczona") is False or not cel.get("cel"):
        return ""
    if cel["osiagniety"]:
        return "Cel tygodnia osiągnięty."
    # Test czytelnika Czujki 0.1.27: „3 procesy opisane do końca, zrobione 0, pokrycie dojdzie do 12,3%” nie mówiło,
    # że to zadanie na ten tydzień i co się stanie po nim.
    return (f"Cel tygodnia: opisać do końca {odmiana(cel['cel'], 'dowolny proces', 'dowolne procesy', 'dowolnych procesów')}"
            f" (zrobione {cel['zrobione']} z {cel['cel']}).")


def linia_na_start(folder: Path, linia_kroku: str, dzis: date) -> str:
    """Linia kroku z ostatniej mapy uzupełniona o cel tygodnia. Pusta linia kroku daje pustą
    linię: jedna linijka na start tylko wtedy, gdy coś czeka."""
    if not linia_kroku:
        return ""
    stan = wczytaj(folder)
    if not stan or not wlaczona(stan):
        return linia_kroku
    try:
        mapa = json.loads((Path(folder) / "mapa.json").read_text(encoding="utf-8"))
        pokrycie = mapa.get("pokrycie") or {}
    except (OSError, ValueError, AttributeError):
        return linia_kroku
    cel = linia_celu(stan, pokrycie, dzis)
    return f"{linia_kroku} {cel}".strip()


def potrzebne_grafiki(postep: dict) -> list[str]:
    """Pliki grafik, które blok pokaże: rozdział, poprzedni próg do przenikania i odznaki
    domkniętych obszarów."""
    if not GRAFIKI_ZAAKCEPTOWANE or not postep.get("pokaz"):
        return []
    r = postep.get("rozdzial") or {}
    pliki = [r.get("plik"), r.get("poprzedni_plik")]
    pliki += [o.get("plik") for o in postep.get("odznaki") or [] if o.get("rodzaj") == DOMKNIETY]
    dozwolone = {x["plik"] for x in ROZDZIALY.values()}
    return list(dict.fromkeys(p for p in pliki if p in dozwolone))


def kopiuj_grafiki(postep: dict, zrodlo: Path | None, folder_wyniku: Path) -> list[str]:
    """Kopiuje do `grafiki/` w folderze wyniku tylko grafiki, których blok potrzebuje, i zapisuje
    ich listę w `postep["grafiki"]`. Brak źródła albo pliku daje sam tekst, bez błędu."""
    dostepne = []
    for plik in potrzebne_grafiki(postep):
        zr = Path(zrodlo) / plik if zrodlo else None
        if not zr or not zr.is_file() or zr.is_symlink():
            continue
        try:
            cel = Path(folder_wyniku) / FOLDER_GRAFIK
            cel.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(zr, cel / plik)
        except OSError:
            continue
        dostepne.append(plik)
    postep["grafiki"] = dostepne
    return dostepne


def _img(postep: dict, plik: str, alt: str, klasa: str, wymiar: tuple[int, int]) -> str:
    if not plik or plik not in (postep.get("grafiki") or []):
        return ""
    return (f"<img class=\"{klasa}\" src=\"{FOLDER_GRAFIK}/{_e(plik)}\" alt=\"{_e(alt)}\" "
            f"width=\"{wymiar[0]}\" height=\"{wymiar[1]}\" loading=\"lazy\">")


# ---------------------------------------------------------------- widok

CSS = """
.postep{border:2px solid var(--linia);background:var(--tlo-karty);padding:24px 32px;margin-top:16px}
.postep h2{margin:0 0 6px}
.postep .misja{font-size:15px;color:var(--szary);margin:0 0 16px}
.postep .kafle{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.postep .kafel{border:1px solid var(--linia);padding:14px;min-width:0}
.postep .kafel p{margin:0}
.postep .kafel .tytul-kafla{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--szary)}
.postep .kafel .wartosc{font-size:34px;font-weight:700;letter-spacing:-.02em;margin:6px 0}
.postep .kafel .wartosc span{color:var(--akcent)}
.postep .kafel .opis{font-size:14px}
.postep .odznaki{font-size:15px;margin:16px 0 0}
.postep ul.dalej{list-style:none;margin:12px 0 0;padding:0;display:grid;gap:6px}
.postep ul.dalej li{border-left:4px solid var(--akcent);background:var(--plotno);padding:6px 12px;font-size:14px}
.postep .stopka-postepu{font-size:13px;color:var(--szary);margin:16px 0 0;border-top:1px solid var(--linia);padding-top:10px}
.postep .rozdzial{display:grid;grid-template-columns:minmax(0,360px) minmax(0,1fr);gap:24px;align-items:center;margin:14px 0 18px}
.postep .rozdzial.bez-grafiki{grid-template-columns:minmax(0,1fr)}
.postep .obrazy{position:relative;aspect-ratio:3/2;border:1px solid var(--linia);background:var(--plotno);overflow:hidden}
.postep .obrazy.odznaka{aspect-ratio:1/1;max-width:220px}
.postep .obrazy img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
.postep .obrazy img.nowy{animation:czujka-przenikanie 1.2s ease-in-out .4s both}
.postep .obrazy.odznaka img.nowy{animation:czujka-pieczatka .5s ease-out .2s both}
.postep .opowiesc{font-size:18px;line-height:1.5;margin:0}
.postep .opowiesc b{display:block;font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--szary);margin-bottom:6px}
.postep .odznaki-obrazy{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 0}
.postep .odznaki-obrazy img{width:72px;height:72px;border:1px solid var(--linia)}
@keyframes czujka-przenikanie{from{opacity:0}to{opacity:1}}
@keyframes czujka-pieczatka{from{opacity:0;transform:scale(1.15)}to{opacity:1;transform:scale(1)}}
@media (prefers-reduced-motion:reduce){.postep .obrazy img.nowy{animation:none}.postep .obrazy img.stary{display:none}}
@media (max-width:820px){.postep{padding:20px}.postep .kafle{grid-template-columns:repeat(2,minmax(0,1fr))}
.postep .rozdzial{grid-template-columns:minmax(0,1fr)}.postep .obrazy{max-width:420px}}
@media (max-width:480px){.postep .kafle{grid-template-columns:minmax(0,1fr)}}
.postep,.postep .kafel{overflow-wrap:anywhere}
"""


def _e(tekst: Any) -> str:
    return html.escape(str(tekst), quote=True)


def render_rozdzial_html(postep: dict) -> str:
    """Karta rozdziału: grafika (przy przekroczonym progu dwie, nowa przenika starą; przy obszarze
    pieczątka) i tekst opowieści. Bez pliku grafiki sam tekst."""
    r = postep.get("rozdzial") or {}
    odznaka = r.get("rodzaj") == OBSZAR
    wymiar = (400, 400) if odznaka else (900, 600)
    alt = f"Czujka i Gami, {r.get('tytul', '')}".rstrip(", ")
    nowy = _img(postep, r.get("plik", ""), alt, "nowy" if r.get("zdarzenie") else "staly", wymiar)
    stary = _img(postep, r.get("poprzedni_plik", ""), "", "stary", wymiar) if r.get("zdarzenie") and nowy else ""
    if stary:
        stary = stary.replace(" alt=\"\"", " alt=\"\" aria-hidden=\"true\"")
    obrazy = (f"<div class=\"obrazy{' odznaka' if odznaka else ''}\">{stary}{nowy}</div>" if nowy else "")
    klasa = "rozdzial" + ("" if nowy else " bez-grafiki")
    tytul = f"<b>{_e(r['tytul'])}</b>" if r.get("rodzaj") != PROG and r.get("tytul") else ""
    return (f"<div class=\"{klasa}\" data-rozdzial=\"{_e(r.get('klucz', ''))}\">{obrazy}"
            f"<p class=\"opowiesc\">{tytul}{_e(r.get('tekst', ''))}</p></div>")


def render_html(postep: dict) -> str:
    """Blok „Twój postęp” w stylu mapy; pusty, gdy bloku nie pokazujemy."""
    if not zdania(postep):
        return ""
    out = ["<section class=\"postep\" aria-labelledby=\"postep\"><p class=\"etykieta\">Twój postęp</p>",
           f"<h2 id=\"postep\">Poziom {postep['poziom']} z 5: {_e(postep['tytul_poziomu'])}</h2>",
           render_rozdzial_html(postep), f"<p class=\"misja\">{_e(MISJA)}</p>", "<div class=\"kafle\">"]
    for k in zdania_kafli(postep):
        wartosc = _e(k["wartosc"]).replace("%", "<span>%</span>")
        out.append(f"<div class=\"kafel\"><p class=\"tytul-kafla\">{_e(k['tytul'])}</p>"
                   f"<p class=\"wartosc\">{wartosc}</p><p class=\"opis\">{_e(k['tekst'])}</p></div>")
    out.append("</div>")
    out.append(f"<p class=\"odznaki\">{_e(zdanie_odznak(postep))}</p>")
    znaki = "".join(_img(postep, o.get("plik", ""), f"Odznaka obszaru {o.get('nazwa', '')}", "znak", (400, 400))
                    for o in postep.get("odznaki") or [] if o.get("rodzaj") == DOMKNIETY)
    if znaki:
        out.append(f"<div class=\"odznaki-obrazy\">{znaki}</div>")
    dalej = zdania_dodatkowe(postep)
    if dalej:
        out.append("<ul class=\"dalej\">" + "".join(f"<li>{_e(z)}</li>" for z in dalej) + "</ul>")
    out.append(f"<p class=\"stopka-postepu\">{_e(WLASNOSC)} {_e(WYLACZENIE)}</p></section>")
    return "".join(out)


def render_md(postep: dict) -> list[str]:
    """Sekcja „Twój postęp” do `MAPA_FIRMY.md`; pusta lista, gdy bloku nie pokazujemy."""
    if not zdania(postep):
        return []
    out = ["## Twój postęp", "", f"**Poziom {postep['poziom']} z 5: {postep['tytul_poziomu']}.** "
           f"{tekst_rozdzialu(postep)}", "", MISJA, ""]
    out += [f"- **{k['tytul']}: {k['wartosc']}.** {k['tekst']}" for k in zdania_kafli(postep)]
    out += ["", zdanie_odznak(postep), ""]
    out += [f"- {z}" for z in zdania_dodatkowe(postep)]
    if zdania_dodatkowe(postep):
        out.append("")
    out += [f"{WLASNOSC} {WYLACZENIE}", ""]
    return out


def skrot(postep: dict) -> str:
    """Jedna linia do rozmowy po mapie: poziom i cel tygodnia. Pusta, gdy bloku nie pokazujemy."""
    if not zdania(postep):
        return ""
    cel = linia_celu(postep)
    return f"Poziom {postep['poziom']} z 5: {postep['tytul_poziomu']}." + (f" {cel}" if cel else "")


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Czujka firmy: postęp mapy, cele, serie i odznaki.")
    sub = parser.add_subparsers(dest="komenda", required=True)
    for nazwa, pomoc in (("wylacz", "Wyłącz grywalizację."), ("wlacz", "Włącz grywalizację."),
                         ("pokaz", "Pokaż tekst bloku postępu z ostatniej mapy.")):
        s = sub.add_parser(nazwa, help=pomoc)
        s.add_argument("--folder", required=True, help="Folder wyniku Czujki z mapa.json.")
    args = parser.parse_args(argv)
    folder = Path(args.folder)
    if args.komenda in ("wylacz", "wlacz"):
        print(json.dumps(ustaw(folder, args.komenda == "wlacz"), ensure_ascii=False, indent=2))
        return 0
    try:
        postep = json.loads((folder / "mapa.json").read_text(encoding="utf-8")).get("postep") or {}
    except (OSError, ValueError, AttributeError):
        postep = {}
    print("\n".join(zdania(postep)) or "Brak bloku postępu: grywalizacja wyłączona albo brak mapy.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
