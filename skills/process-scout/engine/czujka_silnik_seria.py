"""Silnik Czujki firmy, seria do 100%: jedno pytanie o jeden brakujący proces naraz.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
from czujka_silnik_podstawy import bez_ogonkow, KATALOG, odmiana, wczytaj_i18n, wersja_skilla, ZNANY
from czujka_silnik_wspolne import (
    _BlokadaDoboru, braki_serii, bramka_serii, folder_przejrzany, jest_planem, KLUCZ_SERII, kolejka_serii,
    linia_postepu_serii, MAKS_OSOBY, MENU, menu, procesy_rzadkie, RODZAJ_PLANOWANY, RODZAJ_RZADKI, stan_serii,
    wczytaj_dobor, wczytaj_stan, zapisz_dobor, zapisz_stan,
)
from czujka_silnik_folder import pominiete_foldery
from czujka_silnik_krok import (
    imie_adresata, kanal_osoby, kanal_zespolu, lista_czynnosci, odpowiada_wlasciciel, _trojka_z_pol,
)
from czujka_silnik_rozmowa import wczytaj_wywiad
from czujka_silnik_stan import MAPA_PELNA
from czujka_silnik_propozycje import nie_prowadzimy, przelicz_mape, przelicz_po_serii, przywroc_proces, ZDANIE_PRZYWROCENIA
from czujka_silnik_dobor import (
    braki_do_doboru, ekran_potwierdzenia, linia_gdzie_szukalem, lista_potwierdzenia, numery_do_poprawy, potwierdz_dobor,
    wynik_doboru, zacznij_dobor, zakoncz_dobor,
)


SERIA_WSTEP = ("Do 100% brakuje {ile}. Pytam o jeden proces naraz, najpierw o te, które najbardziej podniosą procent. "
               "Możesz przerwać w każdej chwili, zapamiętam miejsce.")
SERIA_WSTEP_JEDEN = "Do 100% brakuje 1 procesu. Możesz przerwać w każdej chwili, zapamiętam miejsce."
SERIA_PYTANIE = "Jak u Was wygląda {co}?"
SERIA_OPCJE = ("1. Robimy tak: jednym zdaniem kto, jak i po czym widać, że gotowe.\n"
               "2. Nie prowadzimy tego.\n"
               "3. Robi to ktoś inny: dam Ci dwa pytania do przekazania.\n"
               "4. Pomiń na razie.\n"
               "5. Nie mamy tego, ale chcemy zrobić.\n"
               "\n"
               "Wystarczy numer albo jedno zdanie.")
SERIA_CZESCIOWO = "Zapisałem część opisu, do tego procesu wrócę na końcu."
SERIA_ZDJETY = "Zdjąłem ten proces z mapy. " + ZDANIE_PRZYWROCENIA
# Treść wpisu planu dla człowieka czytającego `czujka/ODPOWIEDZI.md`: status „odrzucone” nie liczy się do opisu.
TRESC_PLANU = "Plan: jeszcze tego nie macie, ale chcecie to zrobić."
SERIA_PLANOWANY = ("Zapisałem {co} jako plan: jeszcze tego nie macie, ale chcecie to zrobić. Procent się nie zmienia, "
                   "bo plan nie jest opisem, i w serii już o to nie pytam.")
SERIA_WSTEP_PLANOWANE = "Z tych braków {ile} dopiero planujecie, więc pomijam {je} w pytaniach."
SERIA_KONIEC_PLANOWANE = ("Procesy, które dopiero planujecie, nie wracają w pytaniach: {co}. Gdy coś z tego "
                          "wprowadzicie, napisz „przywróć proces” i jego nazwę, a zapytam o to w serii.")
SERIA_BRAMKA = "W tej odpowiedzi jest adres, telefon, kwota albo numer. Napisz to samo bez tych danych."
SERIA_ZA_DLUGO = "Napisz to krócej, jednym zdaniem."
SERIA_TO_TY = "Skoro robisz to sam, wybierz 1 i napisz jednym zdaniem, jak to robisz i po czym widać, że gotowe."
SERIA_BEZ_OPISU = "Napisz jednym zdaniem, kto to robi, jak to wygląda i po czym widać, że jest gotowe."
# Adresat zawsze z imienia (zgłoszenie Mirka 20.10.2026 po „Wyślij tej osobie wiadomość poniżej”: „ale jakiej osobie to
# wysłać?”). Bez imienia seria najpierw pyta, kto to robi, i niczego nie zapisuje.
SERIA_OSOBA = "Wyślij tę wiadomość do: {kto}, na przykład {gdzie}. Gdy odpowie, wklej odpowiedź tutaj."
# Test czytelnika 0.1.27, runda 7: pytanie bez nazwy pracy nie mówiło, o który proces chodzi.
SERIA_KTO = "Kto u Was zajmuje się tym: {co}? Podaj imię tej osoby, a dam Ci wiadomość do niej."
# Sytuacja rzadka (zgłoszenie Mirka 20.10.2026, `TASK#cto-czujka-rzadkie-czytelnosc-20261020`, 0.1.27): na pytanie
# o wdrożenie nowej osoby Mirek odpisał „To pytanie od Magdy, ja nie pracuje z kontraktorami, ale tez super malo ich
# nowych zatrudniamy.”, a Czujka dała wiadomość do Magdy; Mirek: „czy musimy o to pytać Magdę teraz skoro nie mamy
# takich sytuacji”. Odpowiedź, że sytuacja zdarza się rzadko albo dawno jej nie było, zapisuje proces jako rzadki
# słowami właściciela, bez wiadomości do innej osoby i bez ponownego pytania. Proces rzadki liczy się jak „nie
# prowadzimy”: wychodzi z procentu i z kolejki, ale nie jest opisany do końca (nie wchodzi do „opisanych łącznie”),
# więc procent nie udaje opisu (zabezpieczenie z 0.1.19). Zapisuje go wyłącznie zdanie właściciela ze słowem
# o rzadkości, sprawdzone przez silnik, nigdy plik ani agent.
# Test czytelnika 0.1.27, runda 5: zdanie bez nazwy procesu nie mówiło, który proces stał się rzadki.
SERIA_RZADKI = ("Zapisałem {co} jako sytuację rzadką, Twoimi słowami, więc nie liczę tego do procentu "
                "i więcej o to nie pytam.")
SERIA_NIE_RZADKO = ("To zdanie nie mówi, że ta sytuacja zdarza się rzadko. Wybierz inną odpowiedź serii: robimy tak, "
                    "nie prowadzimy, ktoś inny, pomiń albo planujemy.")
# Test czytelnika 0.1.27, runda 6: pytanie bez nazwy pracy i bez tego, co stanie się po „nie”.
SERIA_CZY_RZADKO = ("Twoja odpowiedź: „{zdanie}”. Czy dobrze rozumiem, że {co} zdarza się u Was rzadko? Napisz „tak”, "
                    "a zapiszę tę odpowiedź jako sytuację rzadką i nie będę o to pytać. Napisz „nie”, a zapiszę ją jak "
                    "każdą inną odpowiedź.")
SERIA_PRZYWROCONO = ("Przywróciłem na mapę: {co}, zapisane wcześniej jako sytuacja rzadka. Za chwilę odświeżę mapę "
                     "i o to zapytam.")
# Cofnięcie ostatniej odpowiedzi albo potwierdzenia w serii (zgłoszenie z Czujki 0.1.42 z 02.12.2026,
# NOTIF#aibl-feedback-czujka-98c0d459a4a8): po omyłkowym potwierdzeniu wpis zostawał w pamięci i zawyżał procent.
SERIA_COFNIETO_ODPOWIEDZ = "Cofnąłem ostatnią odpowiedź ({co}). Wracam do tego pytania."
SERIA_COFNIETO_POTWIERDZENIE = "Cofnąłem ostatnie potwierdzenie z listy. Wybierz jeszcze raz."
SERIA_BRAK_DO_COFNIECIA = "Nie mam ostatniej odpowiedzi w tej serii do cofnięcia."
SERIA_OSOBA_CZESC = "Zapisałem, że robi to {kto}, więc ten proces jest już opisany częściowo."
# Słowa o rzadkości po zdjęciu polskich znaków, z odmianą. Przymiotnik tylko przy sytuacji albo przypadku („rzadkie
# metale” to nie rzadkość), „mało” tylko przy słowie o zdarzaniu się, a słowo zaprzeczone w trzech słowach przed nim
# („to nie jest rzadka sytuacja”, „wcale nie tak rzadko”) znaczy coś odwrotnego (recenzja 0.1.27).
RZADKO_RE = re.compile(
    r"\brzadko\b|\brzadziej\b|\bz rzadka\b|\brzadkosc\w*|\bnalezy\s+do\s+rzadkosci\b"
    r"|\brzadk\w*\s+(?:\w+\s+)?(?:sytuacj|przypad|zdarzeni|sprawa|sprawy|spraw)\w*|\bto\s+rzadk\w*\b"
    r"|\bsporadyczn\w*"
    r"|\bmalo\s+(?:\w+\s+){0,3}?(?:zatrudn|zwalni|zdarz|bywa|przypadk|sytuacj|razy)\w*"
    r"|\bdawno\s+(?:\w+\s+){0,2}?nie\b|\bod\s+(?:dawna|lat)\s+(?:\w+\s+){0,2}?nie\b"
    r"|\b(?:prawie|niemal|niemalze|praktycznie)\s+(?:nigdy|wcale)\b|\bjeszcze\s+nigdy\b"
    r"|\braz\s+na\s+(?:kilka|pare|kilkanascie|wiele|kilkadziesiat|\d+)\s+(?:lat|miesiecy|kwartalow)\b"
    r"|\braz\s+na\s+ruski\s+rok\b|\bod\s+wielkiego\s+dzwonu\b"
    r"|\bnieczesto\b|\bniezbyt\s+czesto\b|\bnie\s+(?:za|tak|zbyt|bardzo)?\s*czesto\b"
    r"|\bnie\s+mamy\s+(?:\w+\s+){0,2}?(?:takich|takiej|takiego|tego\s+typu)\s+(?:sytuacj|przypadk)\w*"
    r"|\bnie\s+(?:zdarza|zdarzalo|zdarzylo)\s+sie(?:\s+(?:u\s+nas|w\s+ogole|prawie|praktycznie))?\s*(?:[.!?;]|,(?!\s*(?:zeby|aby|by|ze)\b)|$)")
# Zaprzeczenie rzadkości: „nie (jest|są to|tak|za|aż tak) rzadk…”, „nierzadko”, „niemało” przed słowem o zdarzaniu się.
NIE_RZADKO_RE = re.compile(r"\bnie\s+(?:(?:jest|sa|to|tak|za|az|zbyt|bardzo|wcale|byl|byla|bylo|byly|taki|taka|takie)\s+){0,3}"
                           r"(?:rzadk|rzadz)\w*|\bnierzadk\w*|\bniemalo\b")


# Rzadkość pewna bez pytania: zdanie nie mówi o regularnym rytmie pracy („codziennie”, „co tydzień”) ani o rzadkich
# błędach albo zmianach („rzadko się myli”, „jeszcze nigdy nie zawiodło”, „dawno nie zmienialiśmy procedury”).
# Inne zdanie ze słowem o rzadkości daje najpierw pytanie, także przy `--rzadko` (recenzja 0.1.27, runda 2).
REGULARNIE_RE = re.compile(r"\bcodzien\w*|\bco\s+(?:dzien|tydzien|miesiac|kwartal|rok|poniedzialek|piatek)\b"
                           r"|\bkazd\w+\s+(?:dnia|dzien|tygodni\w*|miesiac\w*|rano|wieczor\w*)\b|\bregularn\w*"
                           r"|\bw\s+weekend\w*|\bzawsze\b|\bna\s+biezaco\b|\btygodniow\w*|\bmiesieczn\w*")
BLEDY_RE = re.compile(r"\bmyl\w*|\bpomyl\w*|\bblad\w*|\bbled\w*|\bproblem\w*|\bpsu\w*|\bzawi?od\w*|\bawari\w*"
                      r"|\bspozni\w*|\breklamac\w*|\bzmienia\w*|\bzmienil\w*|\bpoprawia\w*|\bwpad\w*")


def rzadko_pewne(tekst: str, jezyk: str = "pl") -> bool:
    if jezyk == "en":
        male = re.sub(r"\s+", " ", (tekst or "").lower()).strip()
        rozp = (wczytaj_i18n("en").get("rozpoznawanie_odpowiedzi") or {})
        reg = any(re.search(w, male) for w in (rozp.get("regularnie_wzorce") or ()))
        bledy = any(re.search(w, male) for w in (rozp.get("bledy_wzorce") or ()))
        return mowi_rzadko(tekst, jezyk="en") and not reg and not bledy
    male = re.sub(r"\s+", " ", bez_ogonkow(tekst or "")).lower()
    return mowi_rzadko(tekst) and not REGULARNIE_RE.search(male) and not BLEDY_RE.search(male)


def mowi_rzadko(tekst: str, jezyk: str = "pl") -> bool:
    """Czy zdanie właściciela mówi, że sytuacja zdarza się rzadko albo dawno jej nie było (PL i EN).
    Zdanie, które gdziekolwiek zaprzecza rzadkości („nie rzadko”, „not rarely”), nie mówi o rzadkości."""
    if jezyk == "en":
        male = re.sub(r"\s+", " ", (tekst or "").lower()).strip()
        rozp = (wczytaj_i18n("en").get("rozpoznawanie_odpowiedzi") or {})
        rzadko = any(re.search(w, male) for w in (rozp.get("rzadko_wzorce") or ()))
        nie_rzadko = any(re.search(w, male) for w in (rozp.get("nie_rzadko_wzorce") or ()))
        return rzadko and not nie_rzadko
    male = re.sub(r"\s+", " ", bez_ogonkow(tekst or "")).lower()
    return bool(RZADKO_RE.search(male)) and not NIE_RZADKO_RE.search(male)


def rozpoznaj_odpowiedz_en(tekst: str) -> str:
    """Klasyfikuje angielską odpowiedź użytkownika (R6) z dowodem negatywnym dla rzadkości."""
    male = re.sub(r"\s+", " ", (tekst or "").lower()).strip()
    if not male:
        return "pomin"
    rozp = (wczytaj_i18n("en").get("rozpoznawanie_odpowiedzi") or {})
    if any(fraza in male for fraza in (rozp.get("tryb_rozmowy") or ())):
        return "tryb_rozmowy"
    if any(fraza in male for fraza in (rozp.get("nie_prowadzimy") or ())):
        return "nie_prowadzimy"
    if any(fraza in male for fraza in (rozp.get("planowany") or ())):
        return "planowany"
    if mowi_rzadko(male, jezyk="en"):
        return "rzadko" if rzadko_pewne(male, jezyk="en") else "rzadko_do_potwierdzenia"
    oczyszczone = male.strip(" .!?")
    if oczyszczone in set(rozp.get("pomin") or ()):
        return "pomin"
    if oczyszczone in set(rozp.get("tak") or ()):
        return "tak"
    if oczyszczone in set(rozp.get("nie") or ()):
        return "nie"
    return "inne"


SERIA_CZEKAM_NA_OSOBY = "Na resztę czekam od osób z zespołu: {co}. Gdy odpowiedź przyjdzie, wklej ją tutaj."
# Część opisu z odpowiedzi „robimy tak”: pole pamięci odpowiedzi i to, czego dotyczy w trójce kto, jak, wynik.
CZESCI_SERII = (("kto", "wlasciciel"), ("jak", "kroki"), ("gotowe", "wyjscie"))


def _slowa_czesci(tekst: str) -> list[str]:
    """Słowa do porównania części ze zdaniem: rdzeń z pięciu liter (bez końcówki); krótkie słowa („ja”, „my”) całe."""
    slowa = re.findall(r"[a-z0-9]+", bez_ogonkow(tekst))
    dlugie = [w[:5] for w in slowa if len(w) >= 3]
    return dlugie or slowa


def czesc_ze_zdania(czesc: str, zdanie: str) -> bool:
    """Część opisu (kto, jak, po czym widać) pochodzi ze zdania właściciela: co najmniej cztery piąte jej słów stoi
    w zdaniu, z dokładnością do końcówki. Asystent dzieli zdanie, ale nie dopisuje niczego od siebie."""
    slowa = _slowa_czesci(czesc)
    if not slowa:
        return False
    w_zdaniu = set(_slowa_czesci(zdanie)) | set(re.findall(r"[a-z0-9]+", bez_ogonkow(zdanie)))
    return sum(1 for w in slowa if w in w_zdaniu) * 5 >= len(slowa) * 4


def czesci_powtorzone(czesci: dict[str, str]) -> list[str]:
    """Części, które powtarzają inną część (co najmniej cztery piąte tych samych słów): jedno ogólne zdanie wpisane
    jako kto, jak i po czym widać nie opisuje procesu (recenzja 0.1.24: „Robimy to normalnie w firmie.” trzy razy)."""
    wynik = set()
    klucze = list(czesci)
    for i, a in enumerate(klucze):
        for b in klucze[i + 1:]:
            sa, sb = set(_slowa_czesci(czesci[a])), set(_slowa_czesci(czesci[b]))
            # Próg od dłuższej części: imię z „kto” powtórzone w „po czym widać” nie jest powtórzeniem (recenzja 2).
            if sa and sb and len(sa & sb) * 5 >= max(len(sa), len(sb)) * 4:
                wynik |= {a, b}
    return sorted(wynik)


def blok_pytania_serii(p: dict, katalog: dict, gdzie: str = "") -> str:
    """Pytanie o jeden proces. Od 0.1.25 nad pytaniem jedno zdanie, gdzie Czujka szukała albo co znalazła (zgłoszenie
    20.10.2026: seria pytała o rzeczy opisane w plikach i nie mówiła, czy w nich szukała)."""
    po_co = next((str(x.get("po_co") or "").strip() for x in katalog.get("procesy") or [] if x["id"] == p["id"]), "")
    return "\n".join(([gdzie] if gdzie else []) + [SERIA_PYTANIE.format(co=nk.co_w_zdaniu(p)), po_co, "", SERIA_OPCJE])


def zapisz_odpowiedz_serii(folder_wyniku: Path, nazwa: str, czesci: dict[str, str], data: str) -> None:
    """Części opisu z odpowiedzi „robimy tak” jako odpowiedzi w `czujka/ODPOWIEDZI.md`: ta sama droga co odpowiedź na
    krok, więc kolejna mapa i odświeżenie liczą je tą samą zasadą (kto, jak i po czym widać daje proces opisany)."""
    # Opis procesu planowanego znaczy, że firma już go prowadzi: plan znika.
    wpisy = [w for w in nk.wczytaj_pamiec(folder_wyniku) if not (w["proces"] == nazwa and jest_planem(w))]
    for pole, tresc in czesci.items():
        id_ = nk.id_kroku(nk.PYTANIE, nazwa, [pole])
        wpisy = [w for w in wpisy if not (w["id"] == id_ or (w["proces"] == nazwa and w["pole"] == pole))]
        wpisy.append({"id": id_, "rodzaj": nk.PYTANIE, "status": nk.ODPOWIEDZIANE, "proces": nazwa, "pole": pole,
                      "tresc": tresc, "data": data})
    nk.zapisz_pamiec(folder_wyniku, wpisy)


def zapisz_rzadki(folder_wyniku: Path, nazwa: str, zdanie: str, czesci: dict[str, str], data: str) -> None:
    """Proces rzadki w `czujka/ODPOWIEDZI.md`: wpis „nie dotyczy” z rodzajem „rzadki” i zdaniem właściciela, więc
    kolejna mapa i następny krok zdejmują go tą samą drogą co „nie prowadzimy”; kto i jak, gdy padły, osobno."""
    wpisy = nk.wczytaj_pamiec(folder_wyniku)
    # Kto i jak z wcześniejszych odpowiedzi o tym procesie („robi to Magda”, część opisu) zostają przy procesie rzadkim,
    # gdy zdanie o rzadkości ich nie podaje (recenzja 0.1.27).
    wczesniej = {("kto" if w["pole"] in (nk.POLE_PROWADZENIE, "wlasciciel") else "jak"): str(w["tresc"])
                 for w in wpisy if w["proces"] == nazwa and w["status"] in nk.ZALICZA and w.get("bramka")
                 and w.get("tresc") and w["pole"] in (nk.POLE_PROWADZENIE, "wlasciciel", "kroki")}
    czesci = {**wczesniej, **{k: v for k, v in czesci.items() if v}}
    wpisy = [w for w in wpisy
             if not (w["proces"] == nazwa and (w["pole"] == nk.POLE_PROWADZENIE or w.get("rodzaj") == RODZAJ_RZADKI))]
    wpisy.append({"id": nk.id_kroku(RODZAJ_RZADKI, nazwa, [nk.POLE_PROWADZENIE]), "rodzaj": RODZAJ_RZADKI,
                  "status": nk.NIE_DOTYCZY, "proces": nazwa, "pole": nk.POLE_PROWADZENIE, "tresc": zdanie, "data": data})
    for klucz, pole in (("kto", "wlasciciel"), ("jak", "kroki")):
        if czesci.get(klucz):
            wpisy.append({"id": nk.id_kroku(RODZAJ_RZADKI, nazwa, [pole]), "rodzaj": RODZAJ_RZADKI,
                          "status": nk.NIE_DOTYCZY, "proces": nazwa, "pole": pole, "tresc": czesci[klucz], "data": data})
    nk.zapisz_pamiec(folder_wyniku, wpisy)


def zapisz_planowany(folder_wyniku: Path, nazwa: str, data: str) -> None:
    """Proces planowany w `czujka/ODPOWIEDZI.md`: osobny wpis z rodzajem „planowany” (`jest_planem`), bez treści.
    Wcześniejsze odpowiedzi o tym procesie zostają, więc procent się nie zmienia."""
    wpisy = [w for w in nk.wczytaj_pamiec(folder_wyniku) if not (w["proces"] == nazwa and jest_planem(w))]
    wpisy.append({"id": nk.id_kroku(RODZAJ_PLANOWANY, nazwa, [nk.POLE_PROWADZENIE]), "rodzaj": RODZAJ_PLANOWANY,
                  "status": nk.ODRZUCONE, "proces": nazwa, "pole": nk.POLE_PROWADZENIE, "tresc": TRESC_PLANU, "data": data})
    nk.zapisz_pamiec(folder_wyniku, wpisy)


def wiadomosc_do_osoby_serii(p: dict, katalog: dict, osoba: str, wywiad: dict, folder: Path | None = None,
                             pominiete: list[str] | None = None) -> str:
    """Dwa pytania do osoby z zespołu: ten sam krok co wiadomość do osoby z opcji 3 (`_krok_osoby`)."""
    znane = set(p.get("pola_z_odpowiedzi") or []) | set(p.get("pola_opisu") or [])
    trojka = _trojka_z_pol(znane | set(p.get("pola_z_plikow") or []))
    brak = [pole for klucz, pole in (("jak", "kroki"), ("wynik", "wyjscie"), ("kto", "wlasciciel"))
            if klucz not in trojka and not (pole == "wlasciciel" and osoba)]
    pola = (brak + [x for x in ("kroki", "wyjscie") if x not in brak])[:2]
    do_osoby = {x["klucz"]: x["pytanie_do_osoby"] for x in katalog.get("pola_opisu_procesu") or [] if x.get("pytanie_do_osoby")}
    wejscie = {"nazwa": p["nazwa"], "w_zdaniu": p.get("w_zdaniu", ""), "obszar": p.get("obszar", ""),
               "kluczowy": bool(p.get("kluczowy_na_start")), "karta_plik": "", "przyklad_wejscia": p.get("wejscie", "")}
    # Kanał do tej osoby z plików firmy ma pierwszeństwo przed komunikatorem z rozmowy startowej.
    gdzie = kanal_osoby(folder, osoba, pominiete) or kanal_zespolu(wywiad) or "mailem albo na komunikatorze"
    krok = nk._krok_osoby(wejscie, pola, osoba, "seria", do_osoby, len(pola), gdzie)
    # Wiadomość do skopiowania jako cytat: jej pytania nie mieszają się z odpowiedziami serii pod nią (recenzja 2).
    return "\n".join([SERIA_OSOBA.format(kto=imie_adresata(osoba), gdzie=gdzie), "",
                      *[f"> {linia}" if linia else ">" for linia in krok["wiadomosc"].splitlines()]])


def seria(folder_wyniku: Path, katalog: dict, **kwargs) -> dict:
    """Seria pod blokadą stanu doboru: spóźniony zapis zlecenia nie nadpisze końca doboru ani listy (recenzja 0.1.25)."""
    if not (folder_wyniku / "mapa.json").is_file():
        return _seria(folder_wyniku, katalog, **kwargs)
    try:
        with _BlokadaDoboru(folder_wyniku):
            return _seria(folder_wyniku, katalog, **kwargs)
    except TimeoutError:
        return {"status": "ZAJETE", "tekst": "Czujka jeszcze zapisuje poprzedni krok. Spróbuj za chwilę."}


def _migawka_serii(mapa: dict, folder_wyniku: Path, s: dict, dobor: dict, rodzaj: str, nazwy: list[str], *,
                   proces_id: str | None = None) -> dict:
    """Migawka sprzed jednego kroku serii (potwierdzenia listy z doboru albo odpowiedzi na pytanie) dla `--cofnij`.
    Zapisuje wyłącznie dotknięte procesy, więc cofnięcie nie rusza wcześniejszych odpowiedzi o innych procesach."""
    zbior = set(nazwy)
    wpisy_przed = [dict(w) for w in nk.wczytaj_pamiec(folder_wyniku) if w.get("proces") in zbior]
    procesy_mapa_przed = [
        {"index": idx, "proces": json.loads(json.dumps(p))}
        for idx, p in enumerate(mapa.get("procesy") or [])
        if p.get("nazwa") in zbior
    ]
    return {
        "rodzaj": rodzaj,
        "procesy": list(nazwy),
        "proces_id": proces_id,
        "wpisy_przed": wpisy_przed,
        "procesy_mapa_przed": procesy_mapa_przed,
        "stan_przed": {
            "biezacy": s.get("biezacy"),
            "koniec_kolejki": list(s.get("koniec_kolejki") or []),
            "przekazane": dict(s.get("przekazane") or {}),
            "przywrocony": s.get("przywrocony"),
            "ostatni_zdjety": s.get("ostatni_zdjety"),
        },
        "dobor_przed": {
            "lista": list(dobor.get("lista") or []),
            "pokazana": list(dobor.get("pokazana") or []),
            "do_poprawy": dict(dobor.get("do_poprawy") or {}),
        },
    }


def _cofnij_ostatnia_odpowiedz(folder_wyniku: Path, katalog: dict, mapa: dict, stan: dict, s: dict, dobor: dict,
                               data: str) -> dict:
    """Cofa dokładnie ostatnie potwierdzenie z doboru albo ostatnią odpowiedź serii, przywraca pamięć, procesy mapy
    i procent, a następnie wraca do poprzedniego ekranu potwierdzenia albo pytania."""
    mig = s.get("ostatnia_odpowiedz")
    if not isinstance(mig, dict) or not isinstance(mig.get("procesy"), list) or not mig["procesy"]:
        return {"status": "BRAK_DO_COFNIECIA", "tekst": SERIA_BRAK_DO_COFNIECIA}
    przed = mapa["pokrycie"]["procent"]
    nazwy = [str(n) for n in mig["procesy"]]
    zbior = set(nazwy)
    pozostale_wpisy = [w for w in nk.wczytaj_pamiec(folder_wyniku) if w.get("proces") not in zbior]
    wpisy_przed = [dict(w) for w in (mig.get("wpisy_przed") or []) if isinstance(w, dict)]
    nk.zapisz_pamiec(folder_wyniku, pozostale_wpisy + wpisy_przed)
    procesy = list(mapa.get("procesy") or [])
    po_id = {p.get("id"): i for i, p in enumerate(procesy) if p.get("id")}
    po_nazwie = {p.get("nazwa"): i for i, p in enumerate(procesy) if p.get("nazwa")}
    for wpis_m in sorted((mig.get("procesy_mapa_przed") or []), key=lambda x: int(x.get("index") or 0)):
        stary = wpis_m.get("proces")
        if not isinstance(stary, dict):
            continue
        kopia = json.loads(json.dumps(stary))
        idx = po_id.get(kopia.get("id"))
        if idx is None:
            idx = po_nazwie.get(kopia.get("nazwa"))
        if idx is not None:
            procesy[idx] = kopia
        else:
            cel_idx = min(max(0, int(wpis_m.get("index") or 0)), len(procesy))
            procesy.insert(cel_idx, kopia)
            po_id = {p.get("id"): i for i, p in enumerate(procesy) if p.get("id")}
            po_nazwie = {p.get("nazwa"): i for i, p in enumerate(procesy) if p.get("nazwa")}
    mapa["procesy"] = procesy
    dobor_przed = mig.get("dobor_przed") if isinstance(mig.get("dobor_przed"), dict) else {}
    if dobor_przed:
        dobor["lista"] = [x for x in (dobor_przed.get("lista") or []) if isinstance(x, str)]
        dobor["pokazana"] = [x for x in (dobor_przed.get("pokazana") or []) if isinstance(x, str)]
        dobor["do_poprawy"] = {k: str(v) for k, v in (dobor_przed.get("do_poprawy") or {}).items()
                               if isinstance(k, str)}
        zapisz_dobor(folder_wyniku, dobor)
    stan_przed = mig.get("stan_przed") if isinstance(mig.get("stan_przed"), dict) else {}
    s["biezacy"] = stan_przed.get("biezacy") if isinstance(stan_przed.get("biezacy"), str) else None
    s["koniec_kolejki"] = [x for x in (stan_przed.get("koniec_kolejki") or []) if isinstance(x, str)]
    s["przekazane"] = {k: str(v)[:MAKS_OSOBY] for k, v in (stan_przed.get("przekazane") or {}).items()
                       if isinstance(k, str)}
    s["przywrocony"] = stan_przed.get("przywrocony") if isinstance(stan_przed.get("przywrocony"), str) else None
    s["ostatni_zdjety"] = stan_przed.get("ostatni_zdjety") if isinstance(stan_przed.get("ostatni_zdjety"), str) else None
    s["rzadko_pytanie"] = None
    s["ostatnia_odpowiedz"] = None
    stan[KLUCZ_SERII] = s
    zapisz_stan(folder_wyniku, stan)
    nowa = przelicz_mape(folder_wyniku, katalog, data, stan, mapa=mapa, nazwy=zbior)
    linia_p = linia_postepu_serii(przed, nowa["pokrycie"]["procent"], len(braki_serii(nowa)))
    if mig.get("rodzaj") == "potwierdzenie" and lista_potwierdzenia(nowa, dobor):
        s["biezacy"] = None
        stan = wczytaj_stan(folder_wyniku)
        stan[KLUCZ_SERII] = s
        zapisz_stan(folder_wyniku, stan)
        nagl = " ".join(x for x in (linia_p, SERIA_COFNIETO_POTWIERDZENIE) if x)
        ekran = ekran_potwierdzenia(nowa, dobor, katalog, folder_wyniku, [nagl])
        return {**ekran, "status": "COFNIETO", "cofnieto": nazwy, "zostalo": len(braki_serii(nowa))}
    braki = braki_serii(nowa)
    cel_id = mig.get("proces_id")
    cel_c = next((p for p in braki if p.get("id") == cel_id), None)
    if cel_c is None and nazwy:
        cel_c = next((p for p in braki if p.get("nazwa") == nazwy[0]), None)
    if cel_c is None:
        kolejka = kolejka_serii(nowa, s, dobor["do_poprawy"])
        cel_c = kolejka[0] if kolejka else None
    s["biezacy"] = cel_c["id"] if cel_c else None
    stan = wczytaj_stan(folder_wyniku)
    stan[KLUCZ_SERII] = s
    zapisz_stan(folder_wyniku, stan)
    co = nk.co_w_zdaniu(cel_c) if cel_c else (nazwy[0] if nazwy else "")
    nagl = " ".join(x for x in (linia_p, SERIA_COFNIETO_ODPOWIEDZ.format(co=co)) if x)
    if cel_c is None:
        return {"status": "COFNIETO", "cofnieto": nazwy, "procent": nowa["pokrycie"]["procent"],
                "zostalo": len(braki), "czekaja_na_osoby": czekaja_na_osoby(nowa, s),
                **_koniec_serii(nowa, s, [nagl], stan)}
    blok_c = blok_pytania_serii(cel_c, katalog, linia_gdzie_szukalem(cel_c, dobor))
    return {"status": "COFNIETO", "cofnieto": nazwy, "proces": cel_c["nazwa"],
            "procent": nowa["pokrycie"]["procent"], "zostalo": len(braki),
            "czekaja_na_osoby": czekaja_na_osoby(nowa, s), "tekst": "\n\n".join([nagl, blok_c])}


def _seria(folder_wyniku: Path, katalog: dict, *, robimy: str | None = None, czesci: dict[str, str] | None = None,
           nie: bool = False, ktos_inny: bool = False, osoba: str = "", pomin: bool = False,
           proces: str | None = None, data: str | None = None, sciezka_katalogu: Path = KATALOG,
           folder: Path | None = None, potwierdzam: bool = False, popraw: str | list[int] | None = None,
           dobor_koniec: bool = False, rzadko: str | None = None, zdanie: str = "", nie_rzadko: bool = False,
           cofnij_rzadki: bool = False, planowany: bool = False, przywroc: bool = False,
           cofnij: bool = False) -> dict:
    """Seria do 100%: bez odpowiedzi pokazuje bieżące pytanie (start albo powrót po przerwie), z odpowiedzią zapisuje
    ją, przelicza mapę i od razu daje linię postępu oraz następne pytanie. Od 0.1.25 przed pierwszym pytaniem dla tej
    mapy idzie dobór braków (wynik `DOBOR` ze zleceniami dla agentów), a po nim ekran potwierdzenia (`POTWIERDZENIE`),
    na który odpowiada `potwierdzam` („tak”) albo `popraw` (numery do poprawy)."""
    data = data or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        mapa = json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "BRAK_MAPY", "tekst": MENU}
    if mapa.get("wersja_skilla") != wersja_skilla():
        # Mapa z innej wersji Czujki: najpierw odświeżenie (SKILL.md, sekcja 0, punkt 5), potem seria na nowych zasadach.
        return {"status": "ODSWIEZ_MAPE", "odswiez_mape": True, "tekst": ""}
    folder = folder or folder_wyniku.parent
    stan = wczytaj_stan(folder_wyniku)
    s = stan_serii(stan)
    dobor = wczytaj_dobor(folder_wyniku)
    odpowiedz = robimy is not None or nie or ktos_inny or pomin or rzadko is not None or planowany
    potwierdzenie = potwierdzam or bool(popraw)
    if sum(bool(x) for x in (robimy is not None, nie, ktos_inny, pomin, potwierdzenie, rzadko is not None,
                             cofnij_rzadki, planowany, przywroc, cofnij)) > 1:
        return {"status": "BLAD", "tekst": ("Podaj jedną odpowiedź: robimy tak, nie prowadzimy, ktoś inny, rzadko, "
                                            "pomiń albo planujemy.")}
    if cofnij:
        return _cofnij_ostatnia_odpowiedz(folder_wyniku, katalog, mapa, stan, s, dobor, data)
    if przywroc:
        # „Przywróć proces” po „nie prowadzimy” albo po planie (zgłoszenie z 07.11.2026). Plan wraca od razu, więc
        # od razu pada pytanie o ten proces; „nie prowadzimy” wymaga najpierw odświeżenia mapy.
        wynik_p = przywroc_proces(folder_wyniku, katalog, proces, data)
        if wynik_p["status"] == "PRZYWROCONO" and not wynik_p["odswiez_mape"]:
            nast = _seria(folder_wyniku, katalog, data=data, sciezka_katalogu=sciezka_katalogu, folder=folder)
            if nast.get("status") == "PYTANIE":
                wynik_p = {**wynik_p, "proces": nast["proces"], "tekst": wynik_p["tekst"] + "\n\n" + nast["tekst"]}
            else:
                wynik_p = {**wynik_p, "uruchom_serie": True}
        return wynik_p
    if cofnij_rzadki:
        # Właściciel mówi, że to jednak nie jest rzadkie: wpis rzadki znika, a proces wraca po odświeżeniu mapy,
        # bo mapa z pamięci zdjęła go z listy procesów (recenzja 0.1.27).
        nazwa = re.sub(r"\s+", " ", proces or "").strip()
        if nazwa not in procesy_rzadkie(nk.wczytaj_pamiec(folder_wyniku)):
            return {"status": "BRAK_PROCESU", "tekst": "Tego procesu nie ma wśród sytuacji rzadkich. Podaj nazwę z mapy."}
        wpisy_c = nk.wczytaj_pamiec(folder_wyniku)
        # Kto i jak z wpisu rzadkiego wracają jako zwykłe odpowiedzi, więc Czujka nie zapyta o nie drugi raz.
        czesci_c = {("kto" if w["pole"] == "wlasciciel" else "jak"): str(w["tresc"]) for w in wpisy_c
                    if w["proces"] == nazwa and w.get("rodzaj") == RODZAJ_RZADKI and w["pole"] in ("wlasciciel", "kroki")
                    and w.get("tresc")}
        nk.zapisz_pamiec(folder_wyniku, [w for w in wpisy_c if not (w["proces"] == nazwa and w.get("rodzaj") == RODZAJ_RZADKI)])
        if czesci_c:
            zapisz_odpowiedz_serii(folder_wyniku, nazwa, {pole: czesci_c[k] for k, pole in CZESCI_SERII if k in czesci_c},
                                   data)
        co = next((nk.co_w_zdaniu(x) for x in katalog.get("procesy") or [] if x.get("nazwa") == nazwa), nazwa)
        return {"status": "PRZYWROCONO", "proces": nazwa, "odswiez_mape": True, "tekst": SERIA_PRZYWROCONO.format(co=co)}
    linie_przed: list[str] = []
    po_potwierdzeniu = False

    def zapisz_biezacy(biezacy: str | None) -> None:
        s["biezacy"] = biezacy
        stan[KLUCZ_SERII] = s
        zapisz_stan(folder_wyniku, stan)

    w = dobor["w_toku"]
    zostalo = [z for z in (w or {}).get("zlecenia", {}) if z not in ((w or {}).get("zapisane") or {})]
    if w and (not zostalo or dobor_koniec):
        # Wszystkie zlecenia doboru wróciły (albo aplikacja nie może przeszukać plików): koniec doboru.
        mapa, linie_przed = zakoncz_dobor(folder, folder_wyniku, katalog, mapa, dobor, stan, data)
        dobor = wczytaj_dobor(folder_wyniku)
    elif w and proces is None:
        # Dobór w toku: wracają zlecenia, które jeszcze nie wróciły (przerwana rozmowa albo za wczesne wejście w serię),
        # a odpowiedź bez nazwy procesu niczego nie zapisuje (recenzja 0.1.25: jedna część kończyła cały dobór).
        zlecenia = [{"id": z, "procesy": w["zlecenia"][z], "tresc": (w.get("tresci") or {}).get(z, "")} for z in zostalo]
        return wynik_doboru(zlecenia, sum(len(z["procesy"]) for z in zlecenia))
    elif not odpowiedz and not potwierdzenie and proces is None and not lista_potwierdzenia(mapa, dobor):
        if folder_przejrzany(mapa) and (braki_d := braki_do_doboru(mapa, stan, dobor)):
            if dobor_koniec:
                # Aplikacja nie może przeszukać plików: braki idą do serii bez doboru, a pytanie mówi, że Czujka przejrzała
                # folder, a nie, że szukała tego procesu (recenzja 0.1.25).
                dobor["sprawdzone"] = sorted(set(dobor["sprawdzone"]) | {p["id"] for p in braki_d})
                dobor["bez_szukania"] = sorted(set(dobor["bez_szukania"]) | {p["id"] for p in braki_d})
                zapisz_dobor(folder_wyniku, dobor)
            else:
                zapisz_biezacy(None)
                return zacznij_dobor(folder, folder_wyniku, katalog, mapa, stan, dobor, braki_d, data)
    if lista_potwierdzenia(mapa, dobor) and proces is None and (potwierdzenie or not odpowiedz or not s["biezacy"]):
        if not potwierdzenie:
            zapisz_biezacy(None)
            return ekran_potwierdzenia(mapa, dobor, katalog, folder_wyniku, linie_przed)
        if isinstance(popraw, str):
            # „wszystkie” albo „nie” przy całej liście: każdy proces wraca do pytań; inaczej numery z odpowiedzi.
            popraw = numery_do_poprawy(popraw, len(dobor["pokazana"] or lista_potwierdzenia(mapa, dobor)))
        nazwy_potw = [p["nazwa"] for p in lista_potwierdzenia(mapa, dobor)]
        migawka_potw = _migawka_serii(mapa, folder_wyniku, s, dobor, "potwierdzenie", nazwy_potw)
        wynik_p = potwierdz_dobor(folder_wyniku, katalog, mapa, dobor, stan, list(popraw or []), data)
        if isinstance(wynik_p, dict):
            return wynik_p
        mapa, linie_przed, _ = wynik_p
        dobor = wczytaj_dobor(folder_wyniku)
        stan = wczytaj_stan(folder_wyniku)
        s = stan_serii(stan)
        # Po potwierdzeniu pierwsze pytanie to proces do poprawy, a nie pytanie sprzed ekranu potwierdzenia.
        s["biezacy"] = None
        s["ostatnia_odpowiedz"] = migawka_potw
        stan[KLUCZ_SERII] = s
        zapisz_stan(folder_wyniku, stan)
        po_potwierdzeniu = True
    elif potwierdzenie:
        # Nie było listy do potwierdzenia: nic nie zapisano, pokazujemy bieżące pytanie.
        potwierdzenie = False

    def blok(p: dict) -> str:
        return blok_pytania_serii(p, katalog, linia_gdzie_szukalem(p, dobor))

    if s.get("przywrocony") and any(p.get("id") == s["przywrocony"] and p.get("status") == ZNANY
                                    for p in mapa.get("procesy") or []):
        # Przywrócony proces wrócił jako opisany do końca: nie ma o co pytać, więc nie trzyma pierwszego miejsca.
        s["przywrocony"] = None
    kolejka = kolejka_serii(mapa, s, dobor["do_poprawy"])
    po_nazwie = {p["nazwa"]: p for p in braki_serii(mapa)}
    if proces is not None:
        cel = po_nazwie.get(re.sub(r"\s+", " ", proces).strip())
        if cel is None:
            return {"status": "BRAK_PROCESU", "tekst": "Tego procesu nie ma wśród braków mapy. Podaj nazwę z mapy."}
    elif odpowiedz:
        # Odpowiedź bez nazwy procesu trafia tylko w bieżące pytanie; bez niego pokazujemy pytanie bez zapisu.
        cel = next((p for p in kolejka if p["id"] == s["biezacy"]), None)
        if cel is None:
            odpowiedz = robimy = rzadko = None
            nie = ktos_inny = pomin = planowany = False
            cel = kolejka[0] if kolejka else None
    else:
        cel = kolejka[0] if kolejka else None
    przed = mapa["pokrycie"]["procent"]
    if not odpowiedz:
        if cel is None:
            return {"status": "KONIEC", "czekaja_na_osoby": czekaja_na_osoby(mapa, s),
                    **_koniec_serii(mapa, s, linie_przed)}
        zapisz_biezacy(cel["id"])
        braki = braki_serii(mapa)
        wstep = SERIA_WSTEP_JEDEN if len(braki) == 1 else SERIA_WSTEP.format(
            ile=odmiana(len(braki), "procesu", "procesów", "procesów"))
        if (planowane_n := sum(1 for p in braki if p.get("planowany"))):
            wstep += " " + SERIA_WSTEP_PLANOWANE.format(ile=odmiana(planowane_n, "proces", "procesy", "procesów"),
                                                        je="go" if planowane_n == 1 else "je")
        return {"status": "ZAPISANO" if po_potwierdzeniu else "PYTANIE", "proces": cel["nazwa"],
                "czekaja_na_osoby": czekaja_na_osoby(mapa, s), "procent": mapa["pokrycie"]["procent"],
                "zostalo": len(braki),
                "tekst": "\n\n".join([*linie_przed, *([] if po_potwierdzeniu else [wstep]), blok(cel)])}
    if cel is None:
        return {"status": "KONIEC", "czekaja_na_osoby": czekaja_na_osoby(mapa, s), **_koniec_serii(mapa, s, [])}

    def ponow(status: str, zdanie: str) -> dict:
        return {"status": status, "proces": cel["nazwa"], "tekst": "\n\n".join([zdanie, blok(cel)])}

    def zapytaj_o_rzadkosc(zdanie_w: str) -> dict:
        """Pytanie o rzadkość bez zapisu odpowiedzi; zapamiętane zdanie przyjmie potem `--rzadko` bez drugiego pytania."""
        tekst_w = re.sub(r"\s+", " ", zdanie_w).strip()
        s["rzadko_pytanie"] = {"proces": cel["id"], "zdanie": tekst_w[:nk.MAKS_ODPOWIEDZI]}
        stan[KLUCZ_SERII] = s
        zapisz_stan(folder_wyniku, stan)
        return {"status": "RZADKO_DO_POTWIERDZENIA", "proces": cel["nazwa"], "zdanie": tekst_w,
                "tekst": SERIA_CZY_RZADKO.format(zdanie=tekst_w, co=nk.co_w_zdaniu(cel))}

    linie: list[str] = []
    dopisek = przekazany = ""
    migawka_odp = _migawka_serii(mapa, folder_wyniku, s, dobor, "odpowiedz", [cel["nazwa"]], proces_id=cel["id"])
    czesci_r = {k: re.sub(r"\s+", " ", v).strip() for k, v in (czesci or {}).items() if v and v.strip()}
    # Słowo o rzadkości w zdaniu przy „ktoś inny” (zdanie z przypadku źródłowego nazywa Magdę) albo przy „robimy tak”
    # bez pełnego opisu: najpierw jedno pytanie, czy to naprawdę rzadkie, bez zapisu, bo zdanie może mówić o rzadkich
    # błędach, a nie o rzadkiej sytuacji („Robi to Ania, rzadko się myli”, recenzja 0.1.27). Pełny opis (kto, jak i po
    # czym widać) zostaje opisem procesu, bo mówi więcej niż sama rzadkość.
    if rzadko is None and not nie_rzadko:
        auto = (zdanie if ktos_inny else robimy if robimy is not None and not all(
            czesci_r.get(k) for k in ("kto", "jak", "gotowe")) else None)
        if auto and mowi_rzadko(auto):
            return zapytaj_o_rzadkosc(auto)
    if rzadko is not None:
        zdanie_r = re.sub(r"\s+", " ", rzadko).strip()
        czesci_r = {k: v for k, v in czesci_r.items() if k in ("kto", "jak")}
        if not zdanie_r or not mowi_rzadko(zdanie_r):
            # Dla asystenta, nie dla właściciela: bez słowa o rzadkości w jego zdaniu nie ma procesu rzadkiego.
            return {"status": "NIE_RZADKO", "proces": cel["nazwa"], "tekst": SERIA_NIE_RZADKO}
        czekajace = s.get("rzadko_pytanie") or {}
        if not rzadko_pewne(zdanie_r) and not (czekajace.get("proces") == cel["id"]
                                               and czekajace.get("zdanie") == zdanie_r):
            # Zdanie z rytmem pracy albo o rzadkich błędach: najpierw pytanie, zapis dopiero po „tak” (to samo zdanie).
            return zapytaj_o_rzadkosc(zdanie_r)
        if any(len(x) > nk.MAKS_ODPOWIEDZI for x in [zdanie_r, *czesci_r.values()]):
            return ponow("ZA_DLUGO", SERIA_ZA_DLUGO)
        if not bramka_serii(zdanie_r) or not all(bramka_serii(v) for v in czesci_r.values()):
            return ponow("ODRZUCONE_BRAMKA", SERIA_BRAMKA)
        spoza = sorted(k for k, v in czesci_r.items() if not czesc_ze_zdania(v, zdanie_r))
        if spoza:
            return {"status": "CZESC_SPOZA_ZDANIA", "proces": cel["nazwa"], "czesci": spoza,
                    "tekst": "Podziel zdanie właściciela jeszcze raz: każda część to jego słowa, bez dopisków."}
        zapisz_rzadki(folder_wyniku, cel["nazwa"], zdanie_r, czesci_r, data)
        s["przekazane"].pop(cel["id"], None)
        s["rzadko_pytanie"] = None
        dopisek = SERIA_RZADKI.format(co=nk.co_w_zdaniu(cel))
    elif robimy is not None:
        zdanie = re.sub(r"\s+", " ", robimy).strip()
        czesci_c = {k: re.sub(r"\s+", " ", v).strip() for k, v in (czesci or {}).items() if v and v.strip()}
        if not zdanie:
            return ponow("BEZ_OPISU", SERIA_BEZ_OPISU)
        if any(len(x) > nk.MAKS_ODPOWIEDZI for x in [zdanie, *czesci_c.values()]):
            return ponow("ZA_DLUGO", SERIA_ZA_DLUGO)
        if not bramka_serii(zdanie) or not all(bramka_serii(v) for v in czesci_c.values()):
            return ponow("ODRZUCONE_BRAMKA", SERIA_BRAMKA)
        if not czesci_c:
            return ponow("BEZ_OPISU", SERIA_BEZ_OPISU)
        spoza = sorted(k for k, v in czesci_c.items() if not czesc_ze_zdania(v, zdanie))
        if spoza:
            # Dla asystenta, nie dla właściciela: części opisu biorą słowa wyłącznie ze zdania właściciela.
            return {"status": "CZESC_SPOZA_ZDANIA", "proces": cel["nazwa"], "czesci": spoza,
                    "tekst": "Podziel zdanie właściciela jeszcze raz: każda część to jego słowa, bez dopisków."}
        powtorzone = czesci_powtorzone(czesci_c)
        if powtorzone:
            return {"status": "CZESCI_POWTORZONE", "proces": cel["nazwa"], "czesci": powtorzone,
                    "tekst": ("Podziel zdanie właściciela jeszcze raz: każda część to inny fragment zdania. Fragmentu, "
                              "którego w zdaniu nie ma, nie podawaj.")}
        zapisz_odpowiedz_serii(folder_wyniku, cel["nazwa"], {pole: czesci_c[k] for k, pole in CZESCI_SERII if k in czesci_c},
                               data)
        s["przekazane"].pop(cel["id"], None)
    elif nie:
        wynik_nie = nie_prowadzimy(folder_wyniku, cel["nazwa"], sciezka_katalogu, data, tylko_nie=True)
        if wynik_nie["status"] != "ZAPISANO":
            return {"status": wynik_nie["status"], "tekst": wynik_nie.get("komunikat", "")}
        s["przekazane"].pop(cel["id"], None)
        s["ostatni_zdjety"] = cel["nazwa"]
        dopisek = SERIA_ZDJETY
    elif planowany:
        # Plan nie jest opisem: proces zostaje brakiem, a seria już o niego nie pyta (`kolejka_serii`).
        zapisz_planowany(folder_wyniku, cel["nazwa"], data)
        s["przekazane"].pop(cel["id"], None)
        s["ostatni_zdjety"] = cel["nazwa"]
        dopisek = SERIA_PLANOWANY.format(co=nk.co_w_zdaniu(cel))
    elif ktos_inny:
        osoba = re.sub(r"\s+", " ", osoba or "").strip()
        if not osoba:
            # Bez imienia nie ma adresata: jedno pytanie, bez zapisu, bieżące pytanie serii zostaje.
            return {"status": "KTO", "proces": cel["nazwa"], "tekst": SERIA_KTO.format(co=nk.co_w_zdaniu(cel))}
        if len(osoba) > MAKS_OSOBY:
            return ponow("ZA_DLUGO", SERIA_ZA_DLUGO)
        if odpowiada_wlasciciel(osoba):
            return ponow("TO_WLASCICIEL", SERIA_TO_TY)
        if not bramka_serii(osoba):
            return ponow("ODRZUCONE_BRAMKA", SERIA_BRAMKA)
        # „Robi to Ania” to odpowiedź „kto to robi”, jak przy pytaniu z kroku: liczy się jako kto prowadzi proces.
        wpisy = [w for w in nk.wczytaj_pamiec(folder_wyniku)
                 if not (w["proces"] == cel["nazwa"] and w["pole"] == nk.POLE_PROWADZENIE)]
        wpisy.append({"id": nk.id_kroku(nk.PYTANIE, cel["nazwa"], [nk.POLE_PROWADZENIE]), "rodzaj": nk.PYTANIE,
                      "status": nk.ODPOWIEDZIANE, "proces": cel["nazwa"], "pole": nk.POLE_PROWADZENIE,
                      "tresc": osoba, "data": data})
        nk.zapisz_pamiec(folder_wyniku, wpisy)
        s["przekazane"][cel["id"]] = osoba
        # Test czytelnika 0.1.27: procent rósł bez słowa, dlaczego; imię to część opisu (kto to robi).
        dopisek = SERIA_OSOBA_CZESC.format(kto=imie_adresata(osoba))
        linie.append(wiadomosc_do_osoby_serii(cel, katalog, osoba, wczytaj_wywiad(folder_wyniku), folder,
                                              pominiete_foldery(stan)))
        przekazany = cel["nazwa"]
    if cel["id"] in dobor["do_poprawy"]:
        # Proces wskazany do poprawy po doborze ma już odpowiedź: przy kolejnym pytaniu nie wraca zdanie z plików.
        dobor["do_poprawy"].pop(cel["id"])
        zapisz_dobor(folder_wyniku, dobor)
    if pomin:
        s["koniec_kolejki"] = [x for x in s["koniec_kolejki"] if x != cel["id"]] + [cel["id"]]
        nowa = mapa
    else:
        nowa = przelicz_po_serii(folder_wyniku, katalog, cel["nazwa"], data, {**stan, KLUCZ_SERII: s})
        nadal = next((p for p in braki_serii(nowa) if p["id"] == cel["id"]), None)
        s["koniec_kolejki"] = [x for x in s["koniec_kolejki"] if x != cel["id"]]
        if nadal is not None and robimy is not None:
            s["koniec_kolejki"].append(cel["id"])
            dopisek = SERIA_CZESCIOWO
    s["biezacy"] = None
    if s.get("przywrocony") == cel["id"]:
        s["przywrocony"] = None
    kolejka = kolejka_serii(nowa, s, dobor["do_poprawy"])
    # Ten sam proces nie wraca od razu, chyba że został sam w kolejce.
    if len(kolejka) > 1 and kolejka[0]["id"] == cel["id"]:
        kolejka = kolejka[1:] + kolejka[:1]
    postep = " ".join(x for x in (linia_postepu_serii(przed, nowa["pokrycie"]["procent"], len(braki_serii(nowa))), dopisek) if x)
    s["biezacy"] = kolejka[0]["id"] if kolejka else None
    s["ostatnia_odpowiedz"] = migawka_odp
    stan = wczytaj_stan(folder_wyniku)
    stan[KLUCZ_SERII] = s
    zapisz_stan(folder_wyniku, stan)
    dodatki = {"procent": nowa["pokrycie"]["procent"], "zostalo": len(braki_serii(nowa)),
               "czekaja_na_osoby": czekaja_na_osoby(nowa, s), **({"przekazany_proces": przekazany} if przekazany else {})}
    if not kolejka:
        return {"status": "KONIEC", **dodatki, **_koniec_serii(nowa, s, [postep, *linie], stan)}
    return {"status": "ZAPISANO", "proces": kolejka[0]["nazwa"], **dodatki,
            "tekst": "\n\n".join([postep, *linie, blok(kolejka[0])])}


def czekaja_na_osoby(mapa: dict, s: dict) -> list[str]:
    """Procesy przekazane osobom z zespołu, które nadal czekają na opis: nazwy do `--proces` przy wklejonej odpowiedzi."""
    return [p["nazwa"] for p in braki_serii(mapa) if p["id"] in s["przekazane"]]


def _koniec_serii(mapa: dict, s: dict, linie: list[str], stan: dict | None = None) -> dict:
    """Koniec serii: mapa pełna albo zostały tylko procesy, na które czekasz od osób z zespołu. Potem menu."""
    czekaja = [p for p in braki_serii(mapa) if p["id"] in s["przekazane"]]
    if not braki_serii(mapa):
        koniec = MAPA_PELNA
    elif czekaja:
        koniec = SERIA_CZEKAM_NA_OSOBY.format(co=lista_czynnosci([nk.co_w_zdaniu(p) for p in czekaja]))
    else:
        koniec = ""
    planowane = [nk.co_w_zdaniu(p) for p in braki_serii(mapa) if p.get("planowany")]
    if planowane:
        co = (lista_czynnosci(planowane) if len(planowane) <= 3
              else f"{odmiana(len(planowane), 'proces', 'procesy', 'procesów')}, wszystkie są na mapie")
        koniec = " ".join(x for x in (koniec, SERIA_KONIEC_PLANOWANE.format(co=co)) if x)
    return {"tekst": "\n\n".join(x for x in [*linie, koniec, menu(mapa, stan or {KLUCZ_SERII: s})] if x)}
