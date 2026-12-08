"""Silnik Czujki firmy, moment zespołowy, mapa do pokazania, powrót po przerwie i złącza do podłączenia.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import re
from datetime import datetime

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
from czujka_silnik_podstawy import bez_ogonkow, procent_pl, ZNANY
from czujka_silnik_wspolne import (
    bez_opisu, liczba_spoza_katalogu, menu, TABELA_OBSZAROW, wiersz_obszaru, zdanie_listy_mapy, zdanie_nowych,
    zdanie_opisanych, ZDANIE_PROCENTU, ZLACZA_APLIKACJI,
)
from czujka_silnik_krok import dopasuj_narzedzia
from czujka_silnik_procesy import _lista_i, RZECZY_OPISU, tytul_miejsca
from czujka_silnik_rozmowa import (
    LINK_ZROB_SWOJA, MOMENT_OSOBA_Z_ZESPOLU, MOMENT_PIERWSZA_MAPA, MOMENT_TRZY_PROCESY_WYCOFANY, WYLACZENIE_ZDANIA,
    ZDANIA_MOMENTOW,
)
from czujka_silnik_mostki import wybierz_mostek_portfela


# Kamień pomiaru „pierwszy krok” (korekta 12.10.2026: pomiar pokazywał trzy pierwsze mapy i zero
# pierwszych kroków, bo po mapie właściciel wybiera opcję „Gdzie szukamy dalej?”, a kamień był opisany
# tylko przy zapisie odpowiedzi na krok z identyfikatorem). Pierwsza odpowiedź na dowolną opcję liczy
# się jako pierwszy krok: zapis odpowiedzi na krok, decyzja o złączu, ślady ze złącza albo odświeżenie
# mapy po odpowiedzi na opcję bez identyfikatora (`--po-opcji`). Silnik nie łączy się z siecią: zwraca
# pole `kamien_do_zgloszenia`, a zgłasza pomocnik `czujka_dostep.py zglos`, który sam pamięta zgłoszone.
KAMIEN_PIERWSZY_KROK = "pierwszy_krok_odpowiedziany"
KAMIEN_PIERWSZA_MAPA = "pierwsza_mapa"


def odnotuj_pierwszy_krok(stan: dict, data: str) -> tuple[bool, dict]:
    """Prawda, gdy to pierwsza odpowiedź na opcję w tym folderze. Każda kolejna zwraca fałsz."""
    stan = dict(stan)
    if stan.get("pierwszy_krok"):
        return False, stan
    stan["pierwszy_krok"] = data
    return True, stan


def moment_zespolowy(stan: dict, data: str, krok: dict | None) -> tuple[dict | None, dict]:
    """Moment zespołowy: jedno zdanie pod gotową wiadomością do osoby z zespołu (`krok --opcja`), bo tam właściciel
    widzi nazwę procesu i osoby, więc „Ten proces” ma się do czego odnieść (recenzja 14.11.2026: nad samym menu
    zdanie nie mówiło, o jaki proces chodzi). Najwyżej raz, nigdy po „wyłącz podpowiedzi o zespole”, nigdy u osoby,
    która widziała wycofane zdanie po trzecim procesie (zostają najwyżej trzy momenty), nigdy przed zdaniem po pierwszej
    mapie (ono zostaje pierwsze) i nigdy w dniu, w którym padło już inne zdanie o rozwiązaniu dla całej firmy (to samo
    zdanie kontaktu dwa razy w jednej rozmowie)."""
    stan = dict(stan)
    pokazane = dict(stan.get("momenty_pokazane") or {})
    if (stan.get("podpowiedzi_o_zespole") == "wylaczone" or not isinstance(krok, dict) or krok.get("typ") != nk.OSOBA
            or MOMENT_PIERWSZA_MAPA not in pokazane
            or MOMENT_OSOBA_Z_ZESPOLU in pokazane or MOMENT_TRZY_PROCESY_WYCOFANY in pokazane
            or data in pokazane.values()):
        return None, stan
    pokazane[MOMENT_OSOBA_Z_ZESPOLU] = data
    stan["momenty_pokazane"] = pokazane
    return {"moment": MOMENT_OSOBA_Z_ZESPOLU, "tekst": ZDANIA_MOMENTOW[MOMENT_OSOBA_Z_ZESPOLU],
            "wylaczenie": WYLACZENIE_ZDANIA}, stan


def mapa_do_pokazania_md(mapa: dict, katalog: dict) -> str:
    """Jedna strona dla wspólnika: tylko nazwy procesów z katalogu i liczby pokrycia. Bez nazw osób,
    plików, adresów, kwot, branży i odpowiedzi z rozmowy."""
    p = mapa["pokrycie"]
    obszary = {o["id"]: o["nazwa"] for o in katalog["obszary"]}
    out = [
        "# Mapa procesów firmy",
        "",
        f"Przygotowała Czujka firmy od AI Biznes Lab, {mapa['data']}, tylko odczytem, na komputerze właściciela firmy. "
        "Mapa nie zawiera nazw osób, plików, adresów ani kwot.",
        "",
        f"## Pokrycie procesów: {procent_pl(p['procent'])}",
        "",
        f"{zdanie_listy_mapy(mapa)} {zdanie_opisanych(p['znane'], 'w tej firmie')}, częściowo "
        f"{p.get('czesciowe', 0)}, a {bez_opisu(p)} jeszcze bez opisu. {ZDANIE_PROCENTU}"
        + (f" {zdanie_nowych(mapa, 'W tej firmie', z_przykladem=False)}" if liczba_spoza_katalogu(mapa) else ""),
        "",
        *TABELA_OBSZAROW,
    ]
    for o in p["obszary"].values():
        out.append(wiersz_obszaru(o))
    znane = [x for x in mapa["procesy"] if x["status"] == ZNANY]
    out += ["", "## Procesy opisane do końca", ""]
    if znane:
        for oid, onazwa in obszary.items():
            lista = [x["nazwa"] for x in znane if x["obszar"] == oid]
            if lista:
                out.append(f"- {onazwa}: {', '.join(lista)}")
    else:
        out.append("Jeszcze żaden. To punkt startu, mapa rośnie z każdym potwierdzonym procesem.")
    out += ["", "## Gdzie zacząć porządek", ""]
    for i, m in enumerate(mapa["miejsca_do_poprawy"], start=1):
        brakuje = m.get("brakuje") or list(RZECZY_OPISU.values())
        co = ((f"Dopisać, {_lista_i(brakuje)}." if len(brakuje) < len(RZECZY_OPISU)
               else "Spisać, kto to robi, jak i po czym widać, że gotowe.") if m["proces"]
              else "Ustalić, gdzie to się dzieje, i spisać pierwszą rzecz z tego obszaru.")
        out.append(f"{i}. {tytul_miejsca(m)} ({m['obszar']}). {co}")
    mostek = (
        mapa.get("mostek_portfela")
        if isinstance(mapa.get("mostek_portfela"), dict)
        else wybierz_mostek_portfela(mapa, jezyk=str(mapa.get("jezyk") or "pl"))
    )
    linia_mostka = (mostek or {}).get("markdown") or ""
    stopka = ["", "---", "", f"[Zrób mapę swojej firmy]({LINK_ZROB_SWOJA})"]
    if linia_mostka:
        stopka += ["", linia_mostka]
    stopka.append("")
    out += stopka
    return "\n".join(out)
MAPA_PELNA = "Mapa ma 100%. Mogę sprawdzać ją co tydzień."


# Przypomnienie przy powrocie (pomiar powrotów 13.11.2026: w czwartym tygodniu wróciło 13 ze 110 osób, 11,8%, próg
# z decyzji Mirka 08.10.2026, punkt 1, to połowa). Przypomnienie żyje wyłącznie w skillu, bez maili i powiadomień
# (Mirek 13.11.2026: „nie chce aby teraz pisac do ludzi”). Dwie rzeczy: po pierwszej mapie jedno zdanie, że warto
# wrócić za tydzień, a przy powrocie po co najmniej tygodniu jedna linia nad menu: ile minęło, ile ma mapa i jeden
# ruch na dziś. Data ostatniej wizyty zostaje u klienta w `czujka/stan.json`; nic nie wychodzi z komputera.
DNI_DO_PRZYPOMNIENIA = 7
KLUCZ_OSTATNIEJ_WIZYTY = "ostatnia_wizyta"
LINIA_POWROTU = "{minelo} od ostatniej wizyty, a mapa ma {procent}. Jeden ruch na dziś: {ruch}"
RUCH_SZUKAJ = "wybierz 1, a przejrzę folder i pokażę, co się zmieniło na mapie."
RUCH_SERII = "wybierz 1, a przejdziemy brakujące procesy po kolei, po jednym pytaniu."
RUCH_CZEKANIA = "gdy osoba z zespołu odpisze, wklej mi jej odpowiedź, a dopiszę ją do mapy."


def _dzien(wartosc) -> "datetime.date | None":
    try:
        return datetime.strptime(str(wartosc or ""), "%Y-%m-%d").date()
    except ValueError:
        return None


def ostatnia_wizyta(mapa: dict | None, stan: dict | None):
    """Najpóźniejszy dzień pracy z Czujką: wizyta przy powrocie, przebieg mapy albo data mapy."""
    stan = stan or {}
    daty = [_dzien(stan.get(KLUCZ_OSTATNIEJ_WIZYTY)), _dzien((mapa or {}).get("data")),
            *[_dzien(d) for d in stan.get("przebiegi") or []]]
    daty = [d for d in daty if d]
    return max(daty) if daty else None


def linia_powrotu(mapa: dict | None, stan: dict | None, dzis) -> str:
    """Jedna linia nad menu przy powrocie po co najmniej tygodniu; pusta przy krótszej przerwie i bez mapy."""
    ostatnia = ostatnia_wizyta(mapa, stan)
    if not mapa or not ostatnia or (mapa.get("pokrycie") or {}).get("procent") is None:
        return ""
    dni = (dzis - ostatnia).days
    if dni < DNI_DO_PRZYPOMNIENIA:
        return ""
    minelo = (f"Minęły {dni} dni" if 2 <= dni % 10 <= 4 and not 12 <= dni % 100 <= 14 else f"Minęło {dni} dni")
    pozycja = menu(mapa, stan).splitlines()[1]
    ruch = (RUCH_CZEKANIA if "czekam na odpowiedzi zespołu" in pozycja
            else RUCH_SERII if pozycja.startswith("1. Do 100% brakuje") else RUCH_SZUKAJ)
    return LINIA_POWROTU.format(minelo=minelo, procent=procent_pl(mapa["pokrycie"]["procent"]), ruch=ruch)


# Uwaga Mirka 12.10.2026 do zrzutu z Codexa: „super ciężko jest tu znaleźć, że człowiek ma wybrać 1/2/3/4,
# bo potem jest w chuj treści, może jakieś bloki, jakieś znaczniki”. Blok wyboru ma pogrubiony nagłówek,
# pustą linię nad sobą i jest zawsze ostatni; „Pokaż mapę” i „Opinia” są jego stałymi pozycjami.
NAGLOWEK_WYBORU = "**Wybierz numer:**"
POZYCJA_MAPY = "Pokaż mapę: otworzę mapę z grafiką w przeglądarce."
POZYCJA_OPINII = "Opinia dla nas: napisz AI Biznes Lab, co poprawić w Czujce."
# Bez nazw plików w rozmowie (Mirek 12.10.2026: „dużo ludzi nie wie nawet, co to md”). Pliki powstają
# w folderze czujka, a Czujka mówi o nich tylko, gdy człowiek sam zapyta.
LINIA_PLIKOW = "Mapę z grafiką otworzę Ci w przeglądarce, napisz „Pokaż mapę”."
LINIA_SKROTOW = "Masz uwagi do Czujki? Napisz „Opinia”."


def zlacza_do_podlaczenia(katalog: dict, wywiad: dict, deklarowane: list[str], dostepne: list[str],
                          odmowy: list[str]) -> list[str]:
    """Złącza aplikacji, przy których z rozmowy widać pracę, a złącza nie ma i właściciel nie odmówił."""
    tekst = bez_ogonkow(" ".join([str(wywiad.get(k) or "") for k in ("narzedzia", "dokumenty")] + list(deklarowane)))
    podlaczone, _ = dopasuj_narzedzia(katalog, dostepne)
    zajete = {n["nazwa"] for n in podlaczone} | set(odmowy)
    wynik = []
    for nazwa, z in ZLACZA_APLIKACJI.items():
        if z["katalog"] in zajete or nazwa in zajete:
            continue
        widac = any(re.search(w, tekst) for w in z["slady"])
        if not widac and z["z_google"]:
            widac = bool(re.search(r"\bgoogle\b", tekst) and re.search(z["z_google"], tekst))
        if widac:
            wynik.append(nazwa)
    return wynik
NAGLOWEK_AUTOMATYZACJI = "Co można zautomatyzować"
MASZ_JUZ_AUTOMAT = "Masz już automat: {co}."
