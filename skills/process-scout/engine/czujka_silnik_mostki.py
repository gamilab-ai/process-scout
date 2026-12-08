"""Silnik Czujki firmy, mostek do Akademia.pl i portfela, odpowiedź po mapie, ekrany i jedno wejście.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
import czujka_przeglad as cpz  # przegląd dużego folderu, konfiguracja asystenta, obszary
from czujka_silnik_podstawy import (
    bez_ogonkow, MAKS_BAJTOW, MAKS_DOWODOW, procent_pl, tresc_z_sekretami, wczytaj_i18n, WSTRZYKNIECIE_RE, ZNANY,
)
from czujka_silnik_wspolne import (
    AUTOMAT, LINIA_DALEJ, LINIA_KONTA, LINIA_ZLACZA, MAKS_OPCJI, menu, NAGLOWEK_OPCJI, opisane_lacznie, PUNKT_LISTY,
    rozbicie_lacznie, _tygodnie, _wielka, WYSTARCZY_NUMER, ZDANIE_PO_CO, ZDANIE_ZA_TYDZIEN, ZRODLO,
)
from czujka_silnik_folder import _bezpieczna_sciezka, jest_pominiety, pliki_folderu, Przeglad
from czujka_silnik_rozmowa import (
    MAKS_PRZEBIEGOW, MOMENT_CZTERY_TYGODNIE, MOMENT_PIERWSZA_MAPA, pytania_wywiadu, pytanie_teraz, WYLACZENIE_ZDANIA,
    zacheta_do_karty, ZDANIA_MOMENTOW,
)
from czujka_silnik_wzorce import (
    braki_mapy, OPCJA_INNE_KROTKO, tekst_na_koniec, zdanie_automatu, zdanie_poprzedniego_dzis, zdanie_z_rozmowy,
)


def zdanie_o_zespole(stan: dict, znane: int, data: str, *, w_trakcie: bool, tylko_licz: bool = False,
                     licz_dzien: bool = True) -> tuple[dict | None, dict]:
    """Jedno zdanie w momencie wartości, najwyżej raz na moment. W środku pracy (odświeżenie
    po odpowiedzi na krok) nic nie pokazuje i nic nie zużywa. Wyłączone podpowiedzi to zero zdań.
    `tylko_licz`: przebieg mapy zapisuje dzień i start, ale nie zużywa momentu, bo od 0.1.7 zdanie
    nie stoi razem z blokiem wyboru (uwaga Mirka 12.10.2026), tylko w odpowiedzi po wybranej opcji.
    Moment zespołowy nie idzie tędy, tylko `moment_zespolowy` pod gotową wiadomością do osoby z zespołu."""
    stan = dict(stan)
    przebiegi = list(stan.get("przebiegi") or [])
    if licz_dzien and not w_trakcie and data not in przebiegi:
        przebiegi = (przebiegi + [data])[-MAKS_PRZEBIEGOW:]
    stan["przebiegi"] = przebiegi
    stan.setdefault("pierwsza_mapa", data)
    stan.setdefault("znane_na_starcie", znane)
    pokazane = dict(stan.get("momenty_pokazane") or {})
    if w_trakcie or tylko_licz or stan.get("podpowiedzi_o_zespole") == "wylaczone":
        stan["momenty_pokazane"] = pokazane
        return None, stan
    moment = None
    if MOMENT_PIERWSZA_MAPA not in pokazane:
        moment = MOMENT_PIERWSZA_MAPA
    elif MOMENT_CZTERY_TYGODNIE not in pokazane and _tygodnie(przebiegi) >= 4 and data not in pokazane.values():
        # Kandydat 0.1.35: nie w dniu momentu zespołowego, żeby zdanie kontaktu nie padło dwa razy w jednej rozmowie.
        moment = MOMENT_CZTERY_TYGODNIE
    if moment:
        pokazane[moment] = data
    stan["momenty_pokazane"] = pokazane
    if not moment:
        return None, stan
    return {"moment": moment, "tekst": ZDANIA_MOMENTOW[moment], "wylaczenie": WYLACZENIE_ZDANIA}, stan
# Mostek A28: Czujka firmy -> Akademia.pl (darmowi asystenci zawodów, decyzja Mirka 26.11.2026) ---------
#
# W runtime aktywne są WYŁĄCZNIE zawody z `published=True` i niepustym `url` (dziś 3 opublikowane zawody LIVE).
# Pozycje etapu 2 (`published=False`, pusty `url`) są gotowe do odblokowania dopiero po zakończeniu pomiaru A17
# i decyzji A18. Podpowiedź działa wyłącznie dla map i rozmów po polsku (`jezyk == "pl"`), wyłącznie dla realnej
# luki (poziom 0 „brak śladu” albo poziom 1 „tylko ślad”), z wykrywaniem istniejącego asystenta klienta po funkcji
# i plikach w folderze firmy (reguła portfelowa, Mirek 15.11.2026).

MOSTEK_AKADEMIA_SZABLON_PL = (
    "Dla tej roli działa darmowy {nazwa_asystenta} na Akademia.pl, "
    "z którym pracownik uporządkuje ten proces w zwykłym czacie."
)

KATALOGI_ASYSTENTOW_PORTFEL = frozenset({
    "roles", "role", "asystenci", "asystent", "agents", "agent",
    "prompts", "prompty", "zespol ai", "zespol-ai", "zespol_ai",
})

MOSTEK_AKADEMIA_REJESTR: tuple[dict, ...] = (
    {
        "slug": "ksiegowa",
        "published": True,
        "obszar": "finanse",
        "nazwa_asystenta": "Asystent AI dla księgowej",
        "url": "https://akademia.pl/asystent-ksiegowej/",
        # Katalog 1.8.0 (obszar finanse, część księgowo-podatkowa; kontroling/marże czekają na etap 2).
        "procesy": (
            "fin_fakturowanie",
            "fin_koszty",
            "fin_ksef",
            "fin_podatki",
            "fin_zus",
            "fin_ksiegowosc",
            "fin_bank",
            "fin_windykacja",
        ),
        "rdzenie_nazwy_pliku": (
            "ksiegow",
            "cfo",
            "finanse",
        ),
        "sygnaly_tresci_asystenta": (
            "asystent ai dla ksiegowej",
            "asystentem ai osoby, ktora pracuje jako ksiegowa",
            "asystent ksiegowej",
            "asystent ksiegowosci",
            "jestes asystentem ksiegow",
            "jestes asystentem ai ksiegow",
            "rola: ksiegow",
            "rola: finanse i ksiegowosc",
        ),
        "markery_zawodu_w_instrukcji": ("ksiegow",),
    },
    {
        "slug": "kadry-place",
        "published": True,
        "obszar": "hr",
        "nazwa_asystenta": "Asystent AI dla kadr i płac",
        "url": "https://akademia.pl/asystent-kadr-i-plac/",
        # Katalog 1.8.0 (obszar hr, część kadrowo-płacowa; rekrutacja i rozwój czekają na etap 2).
        "procesy": (
            "hr_urlopy",
            "hr_offboarding",
            "hr_ewidencja_nieobecnosci",
            "hr_rozliczenia_b2b",
        ),
        "rdzenie_nazwy_pliku": (
            "kadr",
            "place",
            "plac",
            "kadrow",
        ),
        "sygnaly_tresci_asystenta": (
            "asystent ai dla specjalistki do spraw kadr i plac",
            "asystent ai dla kadr i plac",
            "asystentem ai osoby, ktora pracuje jako specjalistka albo specjalista do spraw kadr i plac",
            "asystent kadr i plac",
            "jestes asystentem kadr",
            "jestes asystentem ai kadr",
            "rola: kadry",
            "rola: kadry i place",
        ),
        "markery_zawodu_w_instrukcji": ("kadr i plac", "kadry i place", "kadrowa", "kadrowy"),
    },
    {
        "slug": "biuro-administracja",
        "published": True,
        "obszar": "operacje",
        "nazwa_asystenta": "Asystent AI dla biura i administracji",
        "url": "https://akademia.pl/asystent-biura-i-administracji/",
        # Katalog 1.8.0 (obszar operacje, część biurowo-organizacyjna; zakupy i logistyka czekają na etap 2).
        "procesy": (
            "ops_wiedza",
            "ops_rytm",
            "ops_zadania",
            "ops_narzedzia_lista",
            "ops_domeny",
            "ops_urzadzenia",
            "ops_przeglad_miesiaca",
        ),
        "rdzenie_nazwy_pliku": (
            "biur",
            "administracj",
            "sekretariat",
        ),
        "sygnaly_tresci_asystenta": (
            "asystent ai dla pracownika biura i administracji",
            "asystent ai dla biura i administracji",
            "asystentem ai osoby, ktora pracuje jako pracownik biura i administracji",
            "asystent biura i administracji",
            "jestes asystentem biura",
            "jestes asystentem ai biura",
            "jestes asystentem administracj",
            "rola: biuro",
            "rola: administracj",
        ),
        "markery_zawodu_w_instrukcji": ("biura i administracji", "biuro i administracja", "sekretariat"),
    },
    # --- Etap 2 (nieopublikowane na akademia.pl; włączane dopiero po pomiarze A17 i decyzji A18) ---
    {
        "slug": "specjalista-marketingu", "published": False, "obszar": "marketing",
        "nazwa_asystenta": "", "url": "",
        "procesy": ("mkt_plan", "mkt_tresci", "mkt_reklamy", "mkt_nurture", "mkt_pomiar", "mkt_zapisy",
                    "mkt_newsletter", "mkt_social", "mkt_opinie", "mkt_produkty", "mkt_strona", "mkt_seo",
                    "mkt_polecenia", "mkt_marka", "mkt_konkurencja", "mkt_wizytowka"),
    },
    {
        "slug": "specjalista-sprzedazy", "published": False, "obszar": "sprzedaz",
        "nazwa_asystenta": "", "url": "",
        "procesy": ("spr_zapytania", "spr_zimne_kontakty", "spr_kwalifikacja", "spr_oferta", "spr_zamkniecie",
                    "spr_lejek", "spr_odnowienia", "spr_porzucone", "spr_cennik", "spr_przekazanie",
                    "spr_followup", "spr_baza_kontaktow", "spr_przeglad_cen"),
    },
    {
        "slug": "obsluga-klienta-reklamacje", "published": False, "obszar": "obsluga",
        "nazwa_asystenta": "", "url": "",
        "procesy": ("obs_onboarding", "obs_zgloszenia", "obs_reklamacje", "obs_satysfakcja", "obs_dostepy",
                    "obs_wypisy", "obs_rezerwacje", "obs_spolecznosc", "obs_faq", "obs_rezygnacje"),
    },
    {
        "slug": "zakupy-zaopatrzenie", "published": False, "obszar": "operacje",
        "nazwa_asystenta": "", "url": "",
        "procesy": ("ops_zakupy", "ops_magazyn"),
    },
    {
        "slug": "logistyka-spedycja", "published": False, "obszar": "operacje",
        "nazwa_asystenta": "", "url": "",
        "procesy": ("ops_wysylka",),
    },
    {
        "slug": "kierownik-projektu", "published": False, "obszar": "produkt",
        "nazwa_asystenta": "", "url": "",
        "procesy": ("prd_rozwoj", "prd_planowanie", "prd_wydania", "prd_czas_pracy", "prd_raport_klienta",
                    "prd_odbior", "ops_plan_roku"),
    },
    {
        "slug": "kontrola-produkcji", "published": False, "obszar": "produkt",
        "nazwa_asystenta": "", "url": "",
        "procesy": ("prd_realizacja", "prd_jakosc", "prd_utrzymanie"),
    },
    {
        "slug": "analityk-finansowy-kontroling", "published": False, "obszar": "finanse",
        "nazwa_asystenta": "", "url": "",
        "procesy": ("fin_plynnosc", "fin_liczby", "fin_narzedzia", "fin_budzet_marze"),
    },
    {
        "slug": "specjalista-hr-rekrutacji", "published": False, "obszar": "hr",
        "nazwa_asystenta": "", "url": "",
        "procesy": ("hr_onboarding", "hr_obowiazki", "hr_wspolpracownicy", "hr_rekrutacja_kandydatow",
                    "hr_ocena_feedback", "hr_szkolenia_zespolu", "hr_rytm_zespolu", "hr_obciazenie_zasobow"),
    },
    {
        "slug": "specjalista-prawa-i-rodo", "published": False, "obszar": "prawo",
        "nazwa_asystenta": "", "url": "",
        "procesy": ("pra_rodo", "pra_ai", "pra_umowy", "pra_regulaminy", "pra_terminy", "pra_rejestr_rodo",
                    "pra_powierzenie", "pra_naruszenia", "pra_prawa_osob", "pra_cookies",
                    "pra_prawa_autorskie", "pra_konsumenci"),
    },
)

MOSTEK_AKADEMIA_LIVE: tuple[dict, ...] = tuple(
    z for z in MOSTEK_AKADEMIA_REJESTR if z.get("published") is True and str(z.get("url") or "").strip()
)
_MOSTEK_AKADEMIA_PO_PROCESIE: dict[str, dict] = {
    pid: z for z in MOSTEK_AKADEMIA_LIVE for pid in z.get("procesy") or ()
}
_MARKERY_INSTRUKCJI_ASYSTENTA = (
    "akademia.pl, darmowy asystent zawodu",
    "ta wiadomosc to twoja instrukcja",
    "od teraz jestes asystent",
    "jestes asystentem ai",
    "twoja rola to asystent",
    "instrukcja asystenta",
)


def zdanie_mostka_akademia(nazwa_asystenta: str) -> str:
    """Zatwierdzone zdanie Strony 2 mostka A28 (Mirek 26.11.2026)."""
    return MOSTEK_AKADEMIA_SZABLON_PL.format(nazwa_asystenta=nazwa_asystenta.strip())


def _pasuje_plik_do_asystenta_akademia(rel: str, tresc_poczatek: str, wpis: dict) -> bool:
    """Reguła portfelowa: rozpoznaje po nazwie roli/asystenta albo treści instrukcji, czy plik
    realizuje już funkcję asystenta AI dla danego zawodu (Akademia.pl, Master, Next Level, własny)."""
    czesci = tuple(bez_ogonkow(c).lower() for c in Path(rel.replace("\\", "/")).parts)
    if not czesci:
        return False
    stem = bez_ogonkow(Path(czesci[-1]).stem).lower()
    stem_slowa = re.sub(r"[_.\-]+", " ", stem).strip()
    foldery_norm = {re.sub(r"[_.\-]+", " ", c).strip() for c in czesci[:-1]}
    w_katalogu_rol = bool(foldery_norm & KATALOGI_ASYSTENTOW_PORTFEL)
    ma_slowo_asystent = bool(re.search(r"\b(?:asystent\w*|assistant\w*|agent\w*)\b", stem_slowa))
    rdzenie_pliku = tuple(wpis.get("rdzenie_nazwy_pliku") or ())
    if (ma_slowo_asystent or w_katalogu_rol) and any(
        re.search(rf"\b{re.escape(r)}", stem_slowa) for r in rdzenie_pliku
    ):
        return True
    if tresc_poczatek:
        tresc_norm = re.sub(r"\s+", " ", bez_ogonkow(tresc_poczatek).lower()).strip()
        if any(syg in tresc_norm for syg in (wpis.get("sygnaly_tresci_asystenta") or ())):
            return True
        if any(m in tresc_norm for m in _MARKERY_INSTRUKCJI_ASYSTENTA) and any(
            m in tresc_norm for m in (wpis.get("markery_zawodu_w_instrukcji") or ())
        ):
            return True
    return False


def wykryj_istniejacych_asystentow_akademia(
    folder: Path | None = None,
    przeglad: Przeglad | None = None,
    *,
    folder_wyniku: Path | None = None,
    pominiete: list[str] | None = None,
) -> dict[str, list[str]]:
    """Wykrywa po funkcji i plikach w folderze firmy, czy klient ma już asystenta AI dla któregoś
    z opublikowanych zawodów Akademia.pl (reguła portfelowa, Mirek 15.11.2026).

    Zachowuje wszystkie granice prywatności Czujki: pomija sekrety, pominięte foldery, kopie folderów,
    symlinki, pliki za duże i własny folder wyniku.
    """
    znalezione: dict[str, list[str]] = {}
    kandydaci: list[tuple[str, str]] = []
    if przeglad is not None:
        for pl in przeglad.pliki:
            if pl.tylko_nazwa or pl.eksport:
                continue
            poczatek = "\n".join(pl.linie[:40]) if pl.linie else ""
            kandydaci.append((pl.sciezka, poczatek))
    elif folder is not None and Path(folder).is_dir():
        baza = Path(folder).resolve()
        pom = list(pominiete or [])
        teksty, ustawienia, _skrypty = pliki_folderu(baza, folder_wyniku, pom, Przeglad())
        for rel, sciezka in teksty + ustawienia:
            try:
                if sciezka.is_symlink() or not sciezka.is_file() or sciezka.stat().st_size > MAKS_BAJTOW:
                    continue
                tekst = sciezka.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if tresc_z_sekretami(tekst):
                continue
            linie = ["" if WSTRZYKNIECIE_RE.search(l) else l for l in tekst.splitlines()[:40]]
            kandydaci.append((_bezpieczna_sciezka(rel), "\n".join(linie)))
    for rel, poczatek in kandydaci:
        for wpis in MOSTEK_AKADEMIA_LIVE:
            if _pasuje_plik_do_asystenta_akademia(rel, poczatek, wpis):
                lista = znalezione.setdefault(wpis["slug"], [])
                if rel not in lista and len(lista) < MAKS_DOWODOW:
                    lista.append(rel)
    return znalezione


def podpowiedz_akademia_dla_procesu(
    proces: dict | str,
    *,
    jezyk: str = "pl",
    istniejacy_asystenci: set[str] | dict[str, list[str]] | list[str] | tuple[str, ...] | None = None,
    folder: Path | None = None,
    przeglad: Przeglad | None = None,
    folder_wyniku: Path | None = None,
    pominiete: list[str] | None = None,
) -> dict | None:
    """Opcjonalna jednozdaniowa podpowiedź mostka A28 dla pojedynczej luki procesu.

    Zwraca None dla trybu angielskiego (`jezyk != "pl"`), dla procesów już opisanych (`ZNANY`),
    planowanych, rzadkich albo nieprowadzonych, dla procesów bez opublikowanego zawodu LIVE
    oraz gdy klient ma już asystenta tej roli w folderze firmy (reguła portfelowa).
    """
    if (jezyk or "pl").strip().lower() != "pl":
        return None
    if isinstance(proces, dict):
        if (proces.get("status") == ZNANY or proces.get("planowany")
                or proces.get("nie_prowadzony") or proces.get("rzadki")):
            return None
        pid = str(proces.get("id") or "").strip()
    else:
        pid = str(proces or "").strip()
    wpis = _MOSTEK_AKADEMIA_PO_PROCESIE.get(pid)
    if not wpis or wpis.get("published") is not True or not wpis.get("url"):
        return None
    if istniejacy_asystenci is None and (folder is not None or przeglad is not None):
        istniejacy = set(
            wykryj_istniejacych_asystentow_akademia(
                folder, przeglad, folder_wyniku=folder_wyniku, pominiete=pominiete
            ).keys()
        )
    elif isinstance(istniejacy_asystenci, dict):
        istniejacy = set(istniejacy_asystenci.keys())
    else:
        istniejacy = set(istniejacy_asystenci or ())
    if wpis["slug"] in istniejacy:
        return None
    zdanie = zdanie_mostka_akademia(wpis["nazwa_asystenta"])
    return {
        "slug": wpis["slug"],
        "obszar": wpis["obszar"],
        "proces_id": pid,
        "nazwa_asystenta": wpis["nazwa_asystenta"],
        "url": wpis["url"],
        "tekst": zdanie,
        "linia": f"{zdanie} {wpis['url']}",
    }


def podpowiedzi_akademia_dla_mapy(
    mapa: dict,
    *,
    jezyk: str | None = None,
    istniejacy_asystenci: set[str] | dict[str, list[str]] | list[str] | tuple[str, ...] | None = None,
    folder: Path | None = None,
    przeglad: Przeglad | None = None,
    folder_wyniku: Path | None = None,
    pominiete: list[str] | None = None,
    limit: int = 3,
) -> list[dict]:
    """Zbiera aktywne podpowiedzi mostka A28 dla wykrytych luk mapy (najwyżej jedna na opublikowany zawód LIVE)."""
    kod_jezyka = (jezyk if jezyk is not None else str(mapa.get("jezyk") or "pl")).strip().lower()
    if kod_jezyka != "pl":
        return []
    if istniejacy_asystenci is None:
        z_mapy = (mapa.get("mostek_akademia") or {}).get("istniejacy_asystenci")
        if z_mapy is not None and folder is None and przeglad is None:
            istniejacy: set[str] = set(z_mapy)
        elif folder is not None or przeglad is not None:
            istniejacy = set(
                wykryj_istniejacych_asystentow_akademia(
                    folder, przeglad, folder_wyniku=folder_wyniku, pominiete=pominiete
                ).keys()
            )
        else:
            istniejacy = set()
    elif isinstance(istniejacy_asystenci, dict):
        istniejacy = set(istniejacy_asystenci.keys())
    else:
        istniejacy = set(istniejacy_asystenci)
    ogr = mapa.get("glowne_ograniczenie") or {}
    priorytet = list(ogr.get("obszary") or ()) if ogr.get("zrodlo") == "co_boli" else []
    luki = braki_mapy(mapa.get("procesy") or [], obszary_priorytet=priorytet)
    wynik_wg_sluga: dict[str, dict] = {}
    kolejnosc: list[str] = []
    for p in luki:
        podp = podpowiedz_akademia_dla_procesu(p, jezyk=kod_jezyka, istniejacy_asystenci=istniejacy)
        if not podp:
            continue
        slug = podp["slug"]
        if slug not in wynik_wg_sluga:
            if len(kolejnosc) >= max(0, int(limit)):
                continue
            wynik_wg_sluga[slug] = {**podp, "procesy_luki": [p["id"]]}
            kolejnosc.append(slug)
        elif p["id"] not in wynik_wg_sluga[slug]["procesy_luki"]:
            wynik_wg_sluga[slug]["procesy_luki"].append(p["id"])
    return [wynik_wg_sluga[s] for s in kolejnosc]


def _podpowiedz_akademia_dla_opcji(opcja: dict | None, krok: dict | None, mapa: dict | None,
                                   *, jezyk: str = "pl") -> dict | None:
    """Opcjonalna pojedyncza podpowiedź Akademia.pl dla kroku wybranej opcji (tylko PL, tylko realna luka)."""
    if not mapa or (jezyk or "pl").strip().lower() != "pl":
        return None
    if str(mapa.get("jezyk") or "pl").strip().lower() != "pl":
        return None
    if (opcja or {}).get("rodzaj") == AUTOMAT:
        return None
    nazwa_proc = str((krok or {}).get("proces") or (opcja or {}).get("proces") or "").strip()
    if not nazwa_proc:
        return None
    cel_norm = bez_ogonkow(nazwa_proc)
    proc = next(
        (p for p in (mapa.get("procesy") or [])
         if p.get("id") == nazwa_proc or bez_ogonkow(str(p.get("nazwa") or "")) == cel_norm),
        None,
    )
    if not proc:
        return None
    istniejacy = set((mapa.get("mostek_akademia") or {}).get("istniejacy_asystenci") or ())
    return podpowiedz_akademia_dla_procesu(proc, jezyk="pl", istniejacy_asystenci=istniejacy)


# Trzykierunkowy mostek portfelowy na końcu polskiej mapy (Krok 14a, Fala 3, zgoda Mirka 28.11.2026).
# Zastępuje ogólny mailto:kontakt@aibizneslab.pl konkretnym kierunkiem dobranym lokalnie do top luk mapy
# oraz programów wykrytych już w folderze firmy (zero wysyłki danych, zero cen, zero obietnicy Czujki Team,
# bez dotykania angielskiego Process Scout).
MOSTEK_PORTFEL_KOLEJNOSC = ("marketinglab", "master", "nextlevel")
MOSTEK_PORTFEL_OBSZARY_BIURO = ("ope_poczta_korespondencja", "ope_dokumenty", "ope_kalendarz")
MOSTEK_PORTFEL_KIERUNKI: dict[str, dict] = {
    "marketinglab": {
        "kierunek": "marketinglab",
        "program": "AI Marketing Lab",
        "url": "https://www.aibizneslab.pl/marketing",
        "obszary": ("marketing", "sprzedaz"),
        "tekst": (
            "Największe luki masz w marketingu albo sprzedaży. "
            "Zobacz AI Marketing Lab (warsztaty na żywo i 18 systemów marketingu lokalnie): "
            "https://www.aibizneslab.pl/marketing"
        ),
        "markdown": (
            "Największe luki masz w marketingu albo sprzedaży. "
            "Zobacz [AI Marketing Lab](https://www.aibizneslab.pl/marketing) "
            "(warsztaty na żywo i 18 systemów marketingu lokalnie)."
        ),
    },
    "master": {
        "kierunek": "master",
        "program": "AI Biznes Lab - Master",
        "url": "https://www.aibizneslab.pl/premium",
        "url_akademia": "https://akademia.pl/",
        "obszary": ("finanse", "hr", "prawo"),
        "tekst": (
            "Największe luki masz w podstawach i rolach firmy. "
            "Zobacz AI Biznes Lab - Master: https://www.aibizneslab.pl/premium "
            "(darmowych asystentów zawodów znajdziesz też na https://akademia.pl/)."
        ),
        "markdown": (
            "Największe luki masz w podstawach i rolach firmy. "
            "Zobacz [AI Biznes Lab - Master](https://www.aibizneslab.pl/premium) "
            "(darmowych asystentów zawodów znajdziesz też na [Akademia.pl](https://akademia.pl/))."
        ),
    },
    "nextlevel": {
        "kierunek": "nextlevel",
        "program": "AI Biznes Lab - Next Level",
        "url": "https://www.aibizneslab.pl/nxtlvl",
        "obszary": ("operacje", "produkt", "obsluga"),
        "tekst": (
            "Kolejny krok dla powtarzalnych procesów operacyjnych to AI Biznes Lab - Next Level "
            "(poniedziałkowe sesje na żywo i żywe pętle w chmurze): https://www.aibizneslab.pl/nxtlvl"
        ),
        "markdown": (
            "Kolejny krok dla powtarzalnych procesów operacyjnych to "
            "[AI Biznes Lab - Next Level](https://www.aibizneslab.pl/nxtlvl) "
            "(poniedziałkowe sesje na żywo i żywe pętle w chmurze)."
        ),
    },
}
MOSTEK_PORTFEL_PELNY: dict = {
    "kierunek": "wlasni_asystenci",
    "program": "",
    "url": "",
    "tekst": (
        "Masz już cały zestaw AI Biznes Lab w firmie. "
        "Weź najważniejszą lukę z mapy i przekaż jej opis swoim obecnym asystentom AI."
    ),
    "markdown": (
        "Masz już cały zestaw AI Biznes Lab w firmie. "
        "Weź najważniejszą lukę z mapy i przekaż jej opis swoim obecnym asystentom AI."
    ),
}
_NAZWA_OBSZARU_DO_ID = {
    "marketing": "marketing",
    "sprzedaz": "sprzedaz",
    "obsluga klienta": "obsluga",
    "operacje i administracja": "operacje",
    "produkt i dostawa uslugi": "produkt",
    "finanse i ksiegowosc": "finanse",
    "hr i rekrutacja": "hr",
    "prawo i zgodnosc": "prawo",
}


def wykryj_programy_portfela(
    folder: Path | None = None,
    przeglad: Przeglad | None = None,
    *,
    folder_wyniku: Path | None = None,
    pominiete: list[str] | None = None,
) -> dict[str, list[str]]:
    """Wykrywa 100% lokalnie po plikach firmy, które programy AI Biznes Lab klient już ma
    (`master`, `marketinglab`, `nextlevel`). Zachowuje wszystkie granice prywatności Czujki."""
    znalezione: dict[str, list[str]] = {}
    pom = list(pominiete or [])

    def _dodaj(program: str, slady: str) -> None:
        lista = znalezione.setdefault(program, [])
        if slady not in lista and len(lista) < MAKS_DOWODOW:
            lista.append(slady)

    sciezki: list[tuple[str, str]] = []
    if przeglad is not None:
        for pl in przeglad.pliki:
            if pl.eksport:
                continue
            pocz = "\n".join(pl.linie[:40]) if (not pl.tylko_nazwa and pl.linie) else ""
            sciezki.append((pl.sciezka, pocz))
    elif folder is not None and Path(folder).is_dir():
        baza = Path(folder).resolve()
        teksty, ustawienia, skrypty = pliki_folderu(baza, folder_wyniku, pom, Przeglad())
        for rel, sc in teksty + ustawienia:
            try:
                if sc.is_symlink() or not sc.is_file() or sc.stat().st_size > MAKS_BAJTOW:
                    continue
                tekst = sc.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if tresc_z_sekretami(tekst):
                continue
            linie = ["" if WSTRZYKNIECIE_RE.search(l) else l for l in tekst.splitlines()[:40]]
            sciezki.append((_bezpieczna_sciezka(rel), "\n".join(linie)))
        for rel, _sc in skrypty:
            sciezki.append((_bezpieczna_sciezka(rel), ""))

    # Sprawdzenie bezpośrednich bezpiecznych ścieżek znacznikowych (np. w lekkim folderze testowym).
    ma_roles = False
    ma_data = False
    if folder is not None and Path(folder).is_dir():
        baza = Path(folder).resolve()
        for nazwa_ukrytego in (".master/PASZPORT_FIRMY_AI.md", ".master/DIAGNOZA_FIRMY_AI.md"):
            cand = baza / nazwa_ukrytego
            czesci = Path(nazwa_ukrytego).parts
            if (not jest_pominiety(czesci, pom) and not cand.is_symlink() and cand.is_file()
                    and cand.resolve().parent.parent == baza):
                _dodaj("master", nazwa_ukrytego)
        for nazwa_kat in ("ROLES", "DATA"):
            cand = baza / nazwa_kat
            if not jest_pominiety((nazwa_kat,), pom) and not cand.is_symlink() and cand.is_dir():
                if nazwa_kat == "ROLES":
                    ma_roles = True
                else:
                    ma_data = True
        if ma_roles and ma_data:
            _dodaj("nextlevel", "ROLES/+DATA/")
        for rel_cmo in ("projekty/cmo", "PROJEKTY/CMO", "CMO"):
            cand = baza / rel_cmo
            czesci = Path(rel_cmo).parts
            if not jest_pominiety(czesci, pom) and not cand.is_symlink() and cand.is_dir():
                if (cand / "cmo.md").is_file() or (cand / "core" / "cmo.md").is_file() or (cand / "system_index.json").is_file():
                    _dodaj("marketinglab", rel_cmo + "/")

    widziane_top: set[str] = set()
    for rel, pocz in sciezki:
        czesci = Path(rel.replace("\\", "/")).parts
        if not czesci or jest_pominiety(czesci, pom):
            continue
        czesci_low = tuple(c.lower() for c in czesci)
        widziane_top.add(czesci[0])
        nazwa = czesci_low[-1]
        sciezka_low = "/".join(czesci_low)
        pocz_norm = re.sub(r"\s+", " ", bez_ogonkow(pocz).lower()).strip() if pocz else ""

        # Master
        if nazwa in ("paszport_firmy_ai.md", "diagnoza_firmy_ai.md", "master_access.py"):
            _dodaj("master", rel)
        elif ".master/" in sciezka_low and nazwa in cpz.UKRYTE_PLIKI_DOZWOLONE.get(".master", ()):
            _dodaj("master", rel)
        elif czesci_low[:3] in ((".claude", "skills", "master"), (".codex", "skills", "master")):
            _dodaj("master", rel)
        elif nazwa in ("claude.md", "agents.md") and any(
            m in pocz_norm for m in ("ai biznes lab - master", "paszport firmy ai", "/master", "$master")
        ):
            _dodaj("master", rel)

        # AI Marketing Lab
        if ("projekty/cmo/" in sciezka_low or sciezka_low.startswith(("cmo/", "projekty/cmo/"))
                or nazwa == "marketinglab_access.py"):
            _dodaj("marketinglab", rel)
        elif czesci_low[:3] in ((".claude", "skills", "marketinglab"), (".codex", "skills", "marketinglab")):
            _dodaj("marketinglab", rel)
        elif nazwa in ("claude.md", "agents.md", "cmo.md") and any(
            m in pocz_norm for m in ("ai marketing lab", "cmo os", "/marketinglab", "$marketinglab")
        ):
            _dodaj("marketinglab", rel)

        # Next Level
        if ("projekty/autofirma/" in sciezka_low or nazwa == "nextlevel_access.py"
                or (len(czesci_low) >= 2 and czesci_low[0] == "warsztat" and czesci_low[1].startswith("sys-"))):
            _dodaj("nextlevel", rel)
        elif czesci_low[:3] in ((".claude", "skills", "nextlevel"), (".codex", "skills", "nextlevel")):
            _dodaj("nextlevel", rel)
        elif nazwa in ("claude.md", "agents.md") and any(
            m in pocz_norm for m in ("ai biznes lab - next level", "wspolny mozg", "/nextlevel", "$nextlevel")
        ):
            _dodaj("nextlevel", rel)

    if "ROLES" in widziane_top and "DATA" in widziane_top:
        _dodaj("nextlevel", "ROLES/+DATA/")
    return znalezione


def _kierunek_dla_obszaru(obszar_id: str, proces_id: str = "", *, ma_master: bool = False) -> str:
    obs = bez_ogonkow(str(obszar_id or "")).lower().strip()
    obs = _NAZWA_OBSZARU_DO_ID.get(obs, obs)
    if obs in ("marketing", "sprzedaz"):
        return "marketinglab"
    if obs in ("finanse", "hr", "prawo"):
        return "master"
    if proces_id in MOSTEK_PORTFEL_OBSZARY_BIURO and not ma_master:
        return "master"
    if obs in ("operacje", "produkt", "obsluga"):
        return "nextlevel" if ma_master else "nextlevel"
    return "master"


def wybierz_mostek_portfela(
    mapa: dict,
    *,
    jezyk: str | None = None,
    posiadane_programy: set[str] | dict[str, list[str]] | list[str] | tuple[str, ...] | None = None,
    folder: Path | None = None,
    przeglad: Przeglad | None = None,
    folder_wyniku: Path | None = None,
    pominiete: list[str] | None = None,
) -> dict | None:
    """Wybiera jeden kierunek trzykierunkowego mostka portfelowego dla polskiej mapy (Krok 14a).

    Zwraca None dla trybu angielskiego (`jezyk != "pl"`). Uwzględnia top luki mapy i już posiadane
    programy wykryte lokalnie w folderze firmy (zero spamu przy pełnym portfelu)."""
    kod_jezyka = (jezyk if jezyk is not None else str(mapa.get("jezyk") or "pl")).strip().lower()
    if kod_jezyka != "pl":
        return None
    if posiadane_programy is None:
        z_mapy = (mapa.get("mostek_portfela") or {}).get("posiadane_programy")
        if z_mapy is not None and folder is None and przeglad is None:
            posiadane: set[str] = {str(x).lower() for x in z_mapy}
        elif folder is not None or przeglad is not None:
            posiadane = set(
                wykryj_programy_portfela(
                    folder, przeglad, folder_wyniku=folder_wyniku, pominiete=pominiete
                ).keys()
            )
        else:
            posiadane = set()
    elif isinstance(posiadane_programy, dict):
        posiadane = {str(k).lower() for k in posiadane_programy.keys()}
    else:
        posiadane = {str(x).lower() for x in posiadane_programy}

    ma_master = "master" in posiadane
    if set(MOSTEK_PORTFEL_KOLEJNOSC).issubset(posiadane):
        return {**MOSTEK_PORTFEL_PELNY, "posiadane_programy": sorted(posiadane), "obszar_luki": ""}

    # 1. Priorytetowe obszary z głównego ograniczenia, potem top miejsca do poprawy i obszary o najniższym pokryciu.
    kolejka_kierunkow: list[tuple[str, str]] = []
    ogr = mapa.get("glowne_ograniczenie") or {}
    if ogr.get("zrodlo") == "co_boli":
        for obs in ogr.get("obszary") or ():
            kolejka_kierunkow.append((_kierunek_dla_obszaru(obs, ma_master=ma_master), str(obs)))
    for m in (mapa.get("miejsca_do_poprawy") or ())[:3]:
        obs = str(m.get("obszar_id") or m.get("obszar") or "")
        pid = str(m.get("proces_id") or "")
        if obs:
            kolejka_kierunkow.append((_kierunek_dla_obszaru(obs, pid, ma_master=ma_master), obs))
    if not kolejka_kierunkow:
        obszary_pokr = (mapa.get("pokrycie") or {}).get("obszary") or {}
        posortowane = sorted(
            obszary_pokr.items(),
            key=lambda kv: (float(kv[1].get("procent") or 0), -int(kv[1].get("wszystkie") or 0), kv[0]),
        )
        for oid, o in posortowane:
            if float(o.get("procent") or 0) < 100:
                kolejka_kierunkow.append((_kierunek_dla_obszaru(oid, ma_master=ma_master), oid))
    if not kolejka_kierunkow and ogr.get("obszary"):
        for obs in ogr.get("obszary") or ():
            kolejka_kierunkow.append((_kierunek_dla_obszaru(obs, ma_master=ma_master), str(obs)))

    # 2. Naturalna kolejność awaryjna: po Masterze najpierw Next Level, inaczej Master -> Marketing Lab -> Next Level.
    zapas = ("nextlevel", "marketinglab", "master") if ma_master else ("master", "marketinglab", "nextlevel")
    for k in zapas:
        kolejka_kierunkow.append((k, ""))

    wybrany_kierunek = ""
    obszar_luki = ""
    for kierunek, obs in kolejka_kierunkow:
        if kierunek in MOSTEK_PORTFEL_KIERUNKI and kierunek not in posiadane:
            wybrany_kierunek = kierunek
            obszar_luki = obs
            break
    if not wybrany_kierunek:
        return {**MOSTEK_PORTFEL_PELNY, "posiadane_programy": sorted(posiadane), "obszar_luki": ""}
    dane = dict(MOSTEK_PORTFEL_KIERUNKI[wybrany_kierunek])
    dane["posiadane_programy"] = sorted(posiadane)
    dane["obszar_luki"] = obszar_luki
    return dane


def odpowiedz_po_mapie(mapa: dict, opcje: list[dict], *, zapisane: bool = True,
                       meldunki: list[str] | None = None, koniec: dict | None = None,
                       koniec_przegladu: str = "", dla_agentow: str = "", wzorce: dict | None = None,
                       poprzedni_dzis: dict | None = None) -> dict:
    """Krótka odpowiedź po mapie w częściach, w układzie zaakceptowanym przez Mirka 12.10.2026."""
    p = mapa["pokrycie"]
    # Bez „typowych procesów” (Mirek 20.10.2026): procent listy Czujki i obok niego opisane procesy łącznie.
    naglowek = (f"Mapa firmy: {procent_pl(p['procent'])} listy Czujki, opisanych procesów łącznie: {opisane_lacznie(mapa)}"
                f"{rozbicie_lacznie(mapa)}")
    obszary = [f"{o['nazwa']}: {procent_pl(o['procent'])}" for o in p["obszary"].values() if o["procent"] > 0]
    linia_dzis = zdanie_poprzedniego_dzis(poprzedni_dzis if poprzedni_dzis is not None else mapa.get("poprzedni_przeglad_dzis"))
    # Wzorzec Mirka 12.10.2026 („mieliśmy 4 proste opcje”): najwyżej cztery krótkie opcje, bez stałych pozycji
    # „Pokaż mapę” i „Opinia” (te są w menu), blok na końcu z krótkim nagłówkiem i linią „Wystarczy numer.”.
    stale: list[dict] = []
    dopisek = [x for x in tekst_na_koniec(koniec) if x]
    # Trzeci akapit (Mirek 13.10.2026): zdanie po co, a pod nim od 0.1.39 lista punktowana (opinia klientki 25.11.2026:
    # „daj wynik swoim agentom” w liście, nie w tekście): rekomendacja automatu, zdanie dla agentów i przypomnienie
    # o powrocie. Akapitów nad menu jest dalej najwyżej trzy.
    automat = zdanie_automatu(mapa, wzorce)
    # Dzień pierwszej mapy: jedno zdanie, że warto wrócić za tydzień (przypomnienie w skillu, pomiar powrotów 13.11.2026).
    stan_m = mapa.get("_stan") or {}
    dzis_m = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    za_tydzien = (ZDANIE_ZA_TYDZIEN if mapa.get("data") == dzis_m and stan_m.get("pierwsza_mapa", dzis_m) == dzis_m
                  else "")
    po_co = "\n".join([ZDANIE_PO_CO, *(PUNKT_LISTY + x for x in (automat, dla_agentow, za_tydzien) if x)])
    pierwszy_akapit = [naglowek, *obszary, *([linia_dzis] if linia_dzis else [])]
    linie = ["\n".join(pierwszy_akapit), "", zdanie_z_rozmowy(mapa), "", po_co, "",
             *(["\n".join(dopisek), ""] if dopisek else []), menu(mapa)]
    if meldunki:
        # Ocena ręczna 13.10.2026: model pokazywał 2 z 6 meldunków po obszarach. Po pełnym śledztwie linia każdego
        # obszaru stoi nad mapą w tekście, który Czujka pokazuje bez zmian, więc żaden obszar nie zostaje bez linii.
        linie = ["\n".join(meldunki), ""] + linie
    if koniec_przegladu:
        linie = ([koniec_przegladu] if meldunki else [koniec_przegladu, ""]) + linie
    return {"naglowek": naglowek, "meldunki": list(meldunki or []), "zdanie": zdanie_z_rozmowy(mapa), "obszary": obszary, "po_co": ZDANIE_PO_CO,
            "automat": automat, "dla_agentow": dla_agentow, "poprzedni_dzis": linia_dzis,
            "opcje": opcje, "stale": stale, "naglowek_wyboru": "Co robimy?", "tekst": "\n".join(linie)}


def tekst_opcji_drugiego_poziomu(opcje: list[dict]) -> str:
    """Opcja 3 „Następny krok”: gdzie szukać dalej, najwyżej cztery krótkie linie, potem „Wystarczy numer.”.
    Bez opcji nie ma samego nagłówka: zostaje „Coś innego”."""
    opcje = opcje or [{"numer": 1, "tekst": OPCJA_INNE_KROTKO}]
    return "\n".join([NAGLOWEK_OPCJI, *[f"{o['numer']}. {o['tekst']}" for o in opcje[:MAKS_OPCJI]], "", WYSTARCZY_NUMER])


def tekst_wybranej_opcji(opcja: dict, krok: dict | None, mapa: dict | None = None, *, jezyk: str = "pl") -> str:
    """Po wyborze opcji drugiego poziomu: co dokładnie zrobi Czujka, a przy kroku jego zdanie i odpowiedź."""
    if opcja.get("rodzaj") == AUTOMAT:
        # Plan pierwszego kroku nie zmienia mapy, więc menu stoi od razu pod nim (złoty wzorzec, sekcja 4 SKILL.md).
        return f"{opcja.get('szczegoly') or opcja.get('tekst', '')}\n\n{menu(mapa)}"
    # Opcja z krokiem: zdanie kroku już mówi, co Czujka zrobi, więc bez drugiego zdania z pola `szczegoly`.
    linie = [] if krok else [opcja.get("szczegoly") or opcja.get("tekst", "")]
    if krok:
        linie += [krok.get("zdanie", "")]
        for sz in krok.get("szkice") or []:
            linie.append(f"{_wielka(nk.NAZWY_POL.get(sz.get('pole'), sz.get('nazwa', '')))}: {sz.get('tresc', '')} ({sz.get('dowod', '')})")
        if krok.get("wiadomosc"):
            linie += ["", *krok["wiadomosc"].splitlines()]
        if krok.get("odpowiedz"):
            linie += ["", krok["odpowiedz"]]
    if opcja.get("rodzaj") == ZRODLO and opcja.get("zlacze"):
        linie += (["", LINIA_KONTA, LINIA_ZLACZA] if krok and krok.get("odpowiedz") else [LINIA_KONTA, LINIA_ZLACZA])
    podp_ak = _podpowiedz_akademia_dla_opcji(opcja, krok, mapa, jezyk=jezyk)
    if podp_ak:
        linie += ["", podp_ak["linia"]]
    return "\n".join(x for x in linie if x is not None).strip()


# Jedno wejście przy każdym wywołaniu (decyzja lidera sesji 13.10.2026 po teście Mirka: „wywołałem czujkę, nie pojawiło
# się menu, tylko od razu zaczął kodować … totalny chaos”): sprawdzenie wersji, dostęp i decyzja, co pokazać.
TEKST_LOGOWANIA = ("Cześć, tu Czujka firmy od AI Biznes Lab. Jest darmowa. Poznaję wszystkie procesy Twojej firmy, żeby "
                   "Twoi asystenci AI wiedzieli, co się w niej dzieje, popełniali mniej błędów i pomagali Ci automatyzować "
                   "kolejne rzeczy. Żeby zacząć, napisz tutaj adres e-mail podany przy zapisie na aibizneslab.pl/czujka. "
                   "Wyślę na niego kod logowania.")
TEKST_BRAK_DOSTEPU = ("Nie widzę darmowego zapisu na Czujkę dla tego adresu. Zapisz się na aibizneslab.pl/czujka i kliknij "
                      "link potwierdzający w mailu od nas. Potem napisz tu ten sam adres. Jeśli zapis jest już potwierdzony, "
                      "napisz na kontakt@aibizneslab.pl i podaj ten adres.")
TEKST_LOGOWANIE_NIEDOSTEPNE = "Logowanie do Czujki jest teraz niedostępne. Napisz na kontakt@aibizneslab.pl, a pomożemy."
# Zgłoszenie ze skilla 14.10.2026: brak prawa zapisu w katalogu domowym meldował się jako niedostępne logowanie
# i odsyłał do wsparcia, choć problem był na tym komputerze. Te same zdania co w pomocniku `czujka_dostep.py`,
# z pełną ścieżką folderu z jego wyniku.
TEKST_BRAK_ZAPISU = ("Czujka nie może zapisać na tym komputerze informacji o Twoim logowaniu, bo nie ma pozwolenia na "
                     "zapis w folderze {sciezka}. To ustawienie tego komputera, a nie awaria logowania. Poproś osobę, "
                     "która opiekuje się tym komputerem, o pozwolenie na zapis w tym folderze, a potem napisz /czujka "
                     "jeszcze raz.")
TEKST_DOWIAZANIE = ("Folder {sciezka}, w którym Czujka zapisuje logowanie, jest skrótem do innego miejsca na dysku. Dla "
                    "bezpieczeństwa Czujka zapisuje logowanie tylko w zwykłym folderze. Poproś osobę, która opiekuje się "
                    "komputerem, o zamianę skrótu na zwykły folder, a potem napisz /czujka jeszcze raz.")
TEKST_BLAD_DOSTEPU = ("Nie udało mi się sprawdzić dostępu do Czujki. Napisz /czujka jeszcze raz za chwilę. Jeśli to wróci, "
                      "napisz na kontakt@aibizneslab.pl.")

# Stany pomocnika dostępu, przy których praca idzie dalej bez logowania (references/dostep.md, „Sprawdzenie”).
# Każdy inny wynik, także nieczytelny, zatrzymuje start z własną etykietą (13.10.2026: `status` wypisuje jedną
# linię tekstu, a `json.loads` dawał pusty wynik, więc od 0.1.8 nowa instalacja budowała mapę bez logowania).
DOSTEP_DO_PRACY = ("DOSTĘP_AKTYWNY", "DOSTĘP_ODNOWIONY", "TRYB_LOKALNY")
STATUS_POMOCNIKA_RE = re.compile(r"[A-ZĄĆĘŁŃÓŚŹŻ_]+")


def _sciezka_sesji(wynik_dostepu: dict) -> str:
    """Pełna ścieżka folderu sesji z wyniku pomocnika; bez niej domyślny folder sesji w katalogu domowym."""
    sciezka = wynik_dostepu.get("sciezka")
    if isinstance(sciezka, str) and 0 < len(sciezka) <= 1000 and "\n" not in sciezka:
        return sciezka
    try:
        return str(Path.home() / ".config" / "aibl")
    except (RuntimeError, KeyError):
        return str(Path("~") / ".config" / "aibl")


LIMIT_SPRAWDZENIA_WERSJI = 30
LIMIT_PLANU_AKTUALIZACJI = 120
LINIA_WERSJI_NIEPOBRANEJ = ("Jest nowa wersja Czujki: {nowa} (masz {obecna}), ale nie udało mi się jej teraz pobrać. "
                            "Wpisz {wywolanie} update za chwilę.")


def _ekran(klucz: str, domyslny: str, jezyk: str = "pl") -> str:
    if jezyk == "en":
        return str((wczytaj_i18n("en").get("ekrany") or {}).get(klucz) or domyslny)
    return domyslny


def _tekst_pytan_r2(jezyk: str = "pl") -> str:
    pytania = pytania_wywiadu(jezyk)
    if jezyk == "en":
        wstep = _ekran("tryb_rozmowy_wstep", "", "en")
    else:
        wstep = ("Nie potrzebuję dostępu do żadnego folderu na dysku. "
                 "Odpowiedz na pięć krótkich pytań w jednej wiadomości (każde możesz pominąć), "
                 "a zbuduję pierwszą mapę procesów firmy z samej rozmowy. Żaden plik nie zostanie otwarty.")
    linie = [wstep, ""]
    for nr, p in enumerate(pytania, start=1):
        linie.append(f"{nr}. {p['pytanie']} ({p['podpowiedz']})")
    return "\n".join(linie)


def _domyslny_jezyk_instalacji(home: Path | None = None) -> str:
    """Gdy nie podano jawnie `--jezyk`, wykrywa angielską instalację Process Scout (env albo `~/.config/aibl/czujka-locale.json`)."""
    en_langs = {"en", "en-us", "en-gb"}
    pl_langs = {"pl", "pl-pl"}
    gamilab_brands = {"gamilab", "gamilab.ai", "process-scout", "process_scout"}
    pl_brands = {"aibl", "aibizneslab", "czujka"}
    env_lang = str(os.environ.get("CZUJKA_LANG") or "").strip().lower()
    env_brand = str(os.environ.get("CZUJKA_BRAND") or "").strip().lower()
    if env_lang in pl_langs or env_brand in pl_brands:
        if env_lang not in en_langs and env_brand not in gamilab_brands:
            return "pl"
    if env_lang in en_langs or env_brand in gamilab_brands:
        return "en"
    try:
        base = Path(home or Path.home()).expanduser().resolve()
    except (RuntimeError, KeyError, OSError):
        return "pl"
    root = base / ".config"
    config = root / "aibl"
    marker = config / "czujka-locale.json"
    if root.is_symlink() or config.is_symlink() or marker.is_symlink() or not marker.is_file():
        return "pl"
    try:
        raw = marker.read_bytes()
        if not raw or len(raw) > 4096:
            return "pl"
        data = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return "pl"
    if not isinstance(data, dict):
        return "pl"
    saved_lang = str(data.get("lang") or "").strip().lower()
    saved_brand = str(data.get("brand") or "").strip().lower()
    if saved_lang in en_langs or saved_brand in gamilab_brands:
        return "en"
    return "pl"


def na_koniec(stan: dict, znane: int, data: str, pierwszy_krok: dict | None, *,
              mapa: dict | None = None) -> tuple[dict | None, dict]:
    """Jedna rzecz do odpowiedzi po wybranej opcji, nigdy razem z blokiem wyboru: najpierw podpowiedź
    kolejnego kroku portfela (Krok 14a po pierwszej mapie, w 4. tygodniu zdanie o zespole),
    następnie raz zachęta do karty mapy (R3), inaczej pytanie o opinię. Najwyżej jedno naraz."""
    zdanie, stan = zdanie_o_zespole(stan, znane, data, w_trakcie=False, licz_dzien=False)
    if zdanie:
        if zdanie.get("moment") == MOMENT_PIERWSZA_MAPA and isinstance(mapa, dict):
            mostek = (
                mapa.get("mostek_portfela")
                if isinstance(mapa.get("mostek_portfela"), dict)
                else wybierz_mostek_portfela(mapa, jezyk=str(mapa.get("jezyk") or "pl"))
            )
            if mostek and mostek.get("tekst"):
                zdanie = {
                    **zdanie,
                    "tekst": mostek["tekst"],
                    "kierunek": mostek.get("kierunek", ""),
                    "program": mostek.get("program", ""),
                    "url": mostek.get("url", ""),
                    "posiadane_programy": list(mostek.get("posiadane_programy") or ()),
                }
        return {"rodzaj": "zdanie_o_zespole", **zdanie, "zakonczenie": LINIA_DALEJ}, stan
    karta_z, stan = zacheta_do_karty(stan, data, mapa=mapa, w_trakcie=False)
    if karta_z:
        return {"rodzaj": "zacheta_karty", **karta_z, "zakonczenie": LINIA_DALEJ}, stan
    pytanie, stan = pytanie_teraz(stan, data, pierwszy_krok)
    if pytanie:
        return {"rodzaj": "pytanie_o_opinie", **pytanie, "zakonczenie": LINIA_DALEJ}, stan
    return None, stan
