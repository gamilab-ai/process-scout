"""Silnik Czujki firmy, rozmowa startowa, karta mapy, pytania o opinię, wywiad i złącza.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
from czujka_silnik_podstawy import (
    bez_ogonkow, GRAFIKI, MAKS_DOWODOW, NIEZNANY, procent_pl, SLAD, slowa_procesu, wczytaj_i18n, wersja_skilla,
    zakres_po_ludzku,
)
from czujka_silnik_wspolne import (
    bez_opisu, bramka_odpowiedzi, grafika_mapy, LINIA_KONTA, opisane_lacznie, wczytaj_stan, zapisz_stan,
)
from czujka_silnik_krok import dopasuj_narzedzia
from czujka_silnik_procesy import _od_poczatku_slowa


# Rozmowa startowa, złącza i zdanie o zespole -------------------------------------------------
#
# Decyzja Mirka 07.10.2026: efekt od razu także przy pustym folderze. Krótki wywiad startowy
# (najwyżej pięć pytań z podpowiedziami) daje mapę z katalogu tropów, na której widać, co Czujka
# wie z rozmowy, a co jest do potwierdzenia. Odpowiedź z rozmowy to ślad z dowodem „rozmowa
# startowa, data”, nigdy proces znany. Złącza podłączone w aplikacji Claude albo Codex czytamy
# wyłącznie do odczytu, po jednej prośbie o zgodę, w kolejności warstw katalogu.

PLIK_WYWIADU = "WYWIAD.md"
KLUCZ_WYWIADU_HISTORIA = "ostatni_wywiad_przed"
PLIK_DO_POKAZANIA = "MAPA_DO_POKAZANIA.md"
PLIK_KARTY = "karta_mapy.html"
GRAFIKA_KARTY_R13 = "czujka-karta-r13.webp"
KLUCZ_ZACHETY_KARTY = "zacheta_karty_pokazana"
ETYKIETA_BEZ_OPISU = "z listy Czujki jeszcze bez opisu"
UWAGA_PRYWATNOSCI_KARTY = (
    "Na dole karty mapy jest adres aibizneslab.pl/czujka. "
    "Gdy sam pokażesz komuś zrzut karty z procentem, widać na nim, skąd jest mapa. "
    "Czujka niczego z Twojej firmy nie udostępnia."
)
ZACHETA_KARTY_TEKST = (
    "Możesz pokazać swoją kartę mapy wspólnikowi albo osobie, która zna te procesy: "
    "zanonimizowany obraz jest gotowy w folderze czujka."
)
RODZAJ_WYWIAD = "wywiad"
DOWOD_ROZMOWY = "rozmowa startowa, {data}"
DOWOD_ZLACZA = "złącze {zlacze}, odczyt {data}"

PYTANIA_WYWIADU = (
    {"klucz": "branza", "etykieta": "Branża i wielkość",
     "pytanie": "Czym zajmuje się firma i ile osób w niej pracuje?",
     "podpowiedz": "Na przykład: biuro rachunkowe, 8 osób."},
    {"klucz": "narzedzia", "etykieta": "Narzędzia",
     "pytanie": "Jakich narzędzi używacie na co dzień?",
     "podpowiedz": "Na przykład: Gmail, Asana, Fakturownia, HubSpot."},
    {"klucz": "kto_co_robi", "etykieta": "Kto co robi",
     "pytanie": "Kto co robi w firmie? Wystarczą role albo imiona.",
     "podpowiedz": "Na przykład: ja sprzedaż i oferty, Ania faktury, Tomek obsługa klientów."},
    {"klucz": "co_boli", "etykieta": "Co boli najbardziej",
     "pytanie": "Co w firmie boli najbardziej?",
     "podpowiedz": "Na przykład: faktury wychodzą z opóźnieniem, oferty piszę wieczorami."},
    {"klucz": "dokumenty", "etykieta": "Gdzie są dokumenty",
     "pytanie": "Gdzie trzymacie dokumenty?",
     "podpowiedz": "Na przykład: Dysk Google, Notion, ten folder."},
)
KLUCZE_WYWIADU = tuple(p["klucz"] for p in PYTANIA_WYWIADU)
POMIN = {"pomin", "nie wiem", "-", "brak", "nic"}

# Słowa z rozmowy, po których rozpoznajemy proces w krótkiej odpowiedzi. Dopasowanie od początku
# słowa, bez polskich znaków. Rozmowa jest krótsza niż plik, więc wystarcza jedno słowo.
SLOWA_ROZMOWY = {
    "mkt_plan": ("budzet", "plan marketing", "kampani"),
    "mkt_tresci": ("tresc", "post", "social", "publikac", "linkedin", "instagram", "blog"),
    "mkt_pomiar": ("analityk", "statystyk", "wyniki marketing", "pomiar"),
    "mkt_zapisy": ("newsletter", "zapis", "lista mailing", "lead magnet"),
    "spr_kwalifikacja": ("lead", "zapytan", "kwalifik"),
    "spr_oferta": ("ofert", "wycen", "negocjac"),
    "spr_zamkniecie": ("sprzedaz", "zamowien", "umow", "platnosc"),
    "spr_odnowienia": ("odnowien", "przedluz", "abonament", "subskrypc"),
    "spr_cennik": ("cennik", "ceny"),
    "spr_przekazanie": ("przekazanie klient",),
    "obs_onboarding": ("onboarding klient", "wdrozenie klient", "powitanie klient"),
    "obs_zgloszenia": ("obslug", "zgloszen", "pytania klient", "support", "helpdesk"),
    "obs_reklamacje": ("reklamac", "zwrot"),
    "obs_dostepy": ("dostepy klient", "dostep do kursu"),
    "obs_wypisy": ("wypis", "rezygnac"),
    "ops_konta_zespolu": ("konta zespolu", "dostepy zespolu", "uprawnien"),
    "ops_ciaglosc": ("backup", "kopie zapasow", "kopia zapasow"),
    "ops_wiedza": ("baza wiedzy", "procedur", "instrukcj"),
    "ops_rytm": ("spotkan", "zarzad", "decyzj"),
    "prd_planowanie": ("harmonogram", "projekt", "planowan", "termin"),
    "prd_realizacja": ("realizac", "produkcj", "zlecen"),
    "fin_fakturowanie": ("faktur",),
    "fin_koszty": ("koszt", "zobowiazan", "rachunk"),
    "fin_windykacja": ("windykac", "naleznosc", "zaleglosc", "nie placa", "ponaglen"),
    "fin_ksef": ("ksef",),
    "fin_podatki": ("podatk", "vat", "jpk", "zus", "deklarac", "ksiegow"),
    "fin_liczby": ("kpi", "wskaznik", "raport", "liczby"),
    "hr_onboarding": ("rekrutac", "nowy pracownik", "nowych pracownik", "wdrozenie pracownik"),
    "hr_offboarding": ("odejscie pracownik", "offboarding"),
    "hr_wspolpracownicy": ("podwykonawc", "freelancer", "wspolpracownik", "zleceniobior"),
    "pra_rodo": ("rodo", "dane osobowe"),
    "pra_regulaminy": ("regulamin", "polityka prywatnosci"),
    "obs_rezerwacje": ("rezerwacj", "wizyt", "calendly", "umawia"),
    "spr_zapisy_szkolen": ("zapisy na szkoleni", "szkoleni", "warsztat", "webinar"),
    "obs_spolecznosc": ("skool", "spolecznosc", "kursant"),
    "prd_czas_pracy": ("godzin", "ewidencj", "timesheet"),
    "prd_raport_klienta": ("raport dla klient", "raporty dla klient"),
    "ops_wysylka": ("wysyl", "paczk", "inpost", "kurier"),
    # Samo „magazyn” trafia w „magazynier”, czyli osobę, nie proces.
    "ops_magazyn": ("stan magazyn", "stany magazyn", "baselinker", "zamowienia u dostawc"),
    "spr_marketplace": ("allegro", "marketplace", "amazon"),
    "mkt_produkty": ("opisy produkt", "zdjecia produkt"),
}
# Słowo, które wyklucza proces mimo dopasowania („faktury kosztowe” to nie fakturowanie klientów).
WYKLUCZENIA_ROZMOWY = {"fin_fakturowanie": ("koszt",)}
MAKS_PROCESOW_Z_FRAGMENTU = 3
OSOBA_WLASCICIEL = {"ja", "sam", "sama", "ja sam", "ja sama", "wlasciciel", "wlascicielka"}
CZASOWNIK_OSOBY_RE = re.compile(
    r"^\s*(.{1,40}?)\s+(?:robi|odpowiada za|zajmuje się|zajmuje sie|prowadzi|ogarnia|ma na głowie|sprawdza|wydaje|"
    r"wystawia|pisze|sprzedaje|wysyła|odbiera|liczy|\w+uje)\s+(.+)$",
    re.IGNORECASE)

# Złącza: wolno wyłącznie operacje odczytu. Nazwa narzędzia złącza z którymkolwiek słowem zapisu
# jest blokowana; nazwa bez słowa odczytu też (fail closed).
ZAPIS_ZLACZA = {
    "create", "update", "delete", "remove", "trash", "send", "share", "move", "copy", "upload", "write",
    "edit", "insert", "append", "comment", "comments", "duplicate", "post", "publish", "archive", "label",
    "draft", "reply", "forward", "invite", "set", "patch", "put", "modify", "rename", "spawn", "stop",
    "convert", "attachment", "authenticate", "complete",
}
ODCZYT_ZLACZA = {"search", "read", "fetch", "get", "list", "query", "download", "view", "find"}
DOZWOLONA, ZABLOKOWANA = "DOZWOLONA", "ZABLOKOWANA"

# Zdanie o rozwiązaniu dla całej firmy (decyzja Mirka 07.10.2026): od pierwszej mapy, potem
# w momentach wartości, najwyżej raz na moment, nigdy w środku pracy, z możliwością wyłączenia.
ZDANIE_KONTAKT = "Chcesz rozwiązanie dla całej firmy? Napisz na kontakt@aibizneslab.pl"
LINK_ZROB_SWOJA = "https://www.aibizneslab.pl/czujka?utm_source=czujka&utm_medium=mapa&utm_campaign=zrob-swoja"
LINK_KARTA_BAZA = "https://www.aibizneslab.pl/czujka?utm_source=czujka&utm_medium=karta&utm_campaign=zrob-swoja"
LINK_KARTA_BEZ_SCHEMATU = "aibizneslab.pl/czujka?utm_source=czujka&utm_medium=karta&utm_campaign=zrob-swoja"


def link_karta(wersja: str | None = None) -> str:
    """Link powrotny karty mapy (CZUJKA-GLOBAL R3): utm_medium=karta i numer wersji Czujki, bez identyfikatora osoby."""
    v = re.sub(r"[^0-9A-Za-z._-]", "", str(wersja or wersja_skilla())) or "0.0.0"
    return f"{LINK_KARTA_BAZA}&utm_content=v{v}"


def link_karta_tekstowy(wersja: str | None = None) -> str:
    """Link powrotny bez schematu http(s) do osadzenia w lokalnej karcie HTML i szkielecie posta."""
    v = re.sub(r"[^0-9A-Za-z._-]", "", str(wersja or wersja_skilla())) or "0.0.0"
    return f"{LINK_KARTA_BEZ_SCHEMATU}&utm_content=v{v}"


def szkielet_posta_karty(mapa: dict | None, wersja: str | None = None) -> str:
    """3-zdaniowy szkielet posta lidera do skopiowania lokalnie z karty mapy (Shareability, 28.11.2026).

    Pozytywne ujęcie lidera, miejsce na 1 własne zdanie wyniku, link z utm_medium=karta, zero PII i zero sieci."""
    v = re.sub(r"[^0-9A-Za-z._-]", "", str(wersja or (mapa or {}).get("wersja_skilla") or wersja_skilla())) or "0.0.0"
    p = (mapa or {}).get("pokrycie") if isinstance(mapa, dict) else None
    link = link_karta_tekstowy(v)
    if isinstance(p, dict) and "procent" in p:
        procent_txt = procent_pl(p["procent"])
        opisane = opisane_lacznie(mapa)
        brak = bez_opisu(p)
        zdanie_1 = (
            f"Moja firma ma mapę {procent_txt} procesów gotowych pod AI "
            f"({opisane} opisanych procesów, {brak} {ETYKIETA_BEZ_OPISU})."
        )
    else:
        zdanie_1 = "Moja firma ma pierwszą mapę procesów gotowych pod AI."
    zdanie_2 = "[Dopisz 1 własne zdanie o tym, co ta mapa najbardziej uporządkowała w Twojej firmie.]"
    zdanie_3 = f"Zrób mapę swojej firmy za darmo w Czujce firmy (wersja {v}): {link}"
    return f"{zdanie_1}\n\n{zdanie_2}\n\n{zdanie_3}"


def zdanie_do_skopiowania_karty(mapa: dict | None, wersja: str | None = None) -> str:
    """Jedno zanonimizowane zdanie do skopiowania obok karty mapy (R3 i R4): procent, kafelek bez_opisu, link i wersja."""
    v = re.sub(r"[^0-9A-Za-z._-]", "", str(wersja or (mapa or {}).get("wersja_skilla") or wersja_skilla())) or "0.0.0"
    p = (mapa or {}).get("pokrycie") if isinstance(mapa, dict) else None
    if isinstance(p, dict) and "procent" in p:
        return (f"Moja firma ma mapę {procent_pl(p['procent'])} procesów gotowych pod AI "
                f"({bez_opisu(p)} {ETYKIETA_BEZ_OPISU}). "
                f"Zrób mapę swojej firmy za darmo (Czujka {v}): {link_karta(v)}")
    return f"Zrób mapę swojej firmy za darmo (Czujka {v}): {link_karta(v)}"


def karta_do_udostepnienia(mapa: dict, folder_wyniku: Path | None = None, wersja: str | None = None) -> dict:
    """Zanonimizowany opis karty mapy do udostępniania (R3 i R4): ścieżka obrazu, kafelek bez_opisu, link i szkielet posta."""
    p = mapa["pokrycie"]
    v = str(wersja or mapa.get("wersja_skilla") or wersja_skilla())
    return {
        "plik": PLIK_KARTY,
        "sciezka": str(Path(folder_wyniku) / PLIK_KARTY) if folder_wyniku is not None else PLIK_KARTY,
        "grafika": grafika_karty(p["procent"]),
        "procent": procent_pl(p["procent"]),
        "bez_opisu": bez_opisu(p),
        "etykieta_bez_opisu": ETYKIETA_BEZ_OPISU,
        "wersja": v,
        "link": link_karta(v),
        "zdanie_do_skopiowania": zdanie_do_skopiowania_karty(mapa, v),
        "szkielet_posta": szkielet_posta_karty(mapa, v),
        "uwaga_prywatnosci": UWAGA_PRYWATNOSCI_KARTY,
    }


def zacheta_do_karty(stan: dict, data: str, mapa: dict | None = None, *, w_trakcie: bool = False) -> tuple[dict | None, dict]:
    """Jedno zdanie zachęty do pokazania karty w `na_koniec` po wykonanej opcji (CZUJKA-GLOBAL R3).

    Najwyżej raz, nigdy w środku pracy, nigdy po wyłączeniu podpowiedzi i nigdy w dniu pytania o opinię."""
    stan = dict(stan)
    zadane_opinie = stan.get("pytania_o_opinie_zadane") or {}
    if (w_trakcie or stan.get("podpowiedzi_o_zespole") == "wylaczone"
            or stan.get("zacheta_karty") == "wylaczone"
            or stan.get(KLUCZ_ZACHETY_KARTY)
            or data in zadane_opinie.values()):
        return None, stan
    stan[KLUCZ_ZACHETY_KARTY] = data
    wersja = str((mapa or {}).get("wersja_skilla") or wersja_skilla()) if isinstance(mapa, dict) else wersja_skilla()
    return {
        "moment": "po_pierwszej_opcji_karta",
        "tekst": ZACHETA_KARTY_TEKST,
        "zdanie_do_skopiowania": zdanie_do_skopiowania_karty(mapa, wersja),
        "link": link_karta(wersja),
        "plik": PLIK_KARTY,
        "uwaga_prywatnosci": UWAGA_PRYWATNOSCI_KARTY,
        "wylaczenie": WYLACZENIE_ZDANIA,
    }, stan
# Mapa do pokazania (projekt @cso z 04.11.2026, `docs/CZUJKA_ZESPOL_OFERTA_2026-11.md`, sekcja 4, punkt 5): adres w zdaniu
# o całej firmie to odnośnik pocztowy z tematem „Czujka dla zespołu”, żeby przyjęcie poczty CRM rozpoznało wiadomość
# po temacie. Tekst zdania bez zmian, zmienia się tylko cel odnośnika.
TEMAT_KONTAKTU = "Czujka dla zespołu"
LINK_KONTAKTU = "mailto:kontakt@aibizneslab.pl?subject=Czujka%20dla%20zespo%C5%82u"
ZDANIE_KONTAKT_Z_ODNOSNIKIEM = f"Chcesz rozwiązanie dla całej firmy? Napisz na [kontakt@aibizneslab.pl]({LINK_KONTAKTU})"
WYLACZENIE_ZDANIA = "Nie chcesz takich podpowiedzi? Napisz „wyłącz podpowiedzi o zespole”."
# Moment zespołowy (projekt @cso z 04.11.2026, `docs/CZUJKA_ZESPOL_OFERTA_2026-11.md`, sekcja 4, punkt 2; dosłowne
# brzmienie zatwierdził Mirek 14.11.2026, „1 OK 2 OK 3 OK 4 OK”): gdy pierwszy krok mapy to wiadomość do osoby
# z zespołu, właściciel sam widzi, że mapa kończy się na innej osobie. Zastępuje moment po trzecim procesie, więc
# zostają najwyżej trzy momenty. Klucz wycofanego momentu zostaje w stanie u klienta: kto widział tamto zdanie,
# nie dostaje już momentu zespołowego.
MOMENT_PIERWSZA_MAPA, MOMENT_OSOBA_Z_ZESPOLU, MOMENT_CZTERY_TYGODNIE = (
    "po_pierwszej_mapie", "po_kroku_do_osoby_z_zespolu", "po_czterech_tygodniach_powrotow")
MOMENT_TRZY_PROCESY_WYCOFANY = "po_trzecim_potwierdzonym_procesie"
ZDANIA_MOMENTOW = {
    MOMENT_PIERWSZA_MAPA: ZDANIE_KONTAKT,
    MOMENT_OSOBA_Z_ZESPOLU: ("Ten proces zna ktoś z Twojego zespołu. W wersji dla zespołu ta osoba dokłada swoją mapę "
                             "do Twojej. " + ZDANIE_KONTAKT),
    MOMENT_CZTERY_TYGODNIE: ("Czujka pracuje z Tobą od czterech tygodni. Wersja dla zespołu dodaje rekomendacje, co i jak "
                             "zrobić w kolejnych procesach. " + ZDANIE_KONTAKT),
}
MAKS_PRZEBIEGOW = 120

# Pytania o opinię (decyzja Mirka 08.10.2026: wersji dla zespołu teraz nie budujemy, zbieramy opinie
# użytkowników, także o potrzebach zespołu). Zastępują dopisek o wersji dla zespołu. Trzy momenty, każdy
# najwyżej raz, najwyżej jedno pytanie dziennie, nigdy w środku pracy, wyłączalne. Odpowiedź idzie tą samą
# drogą co komenda „opinia”: pomocnik `czujka_dostep.py opinia` pokazuje dokładny tekst i wysyła go dopiero
# po „tak”. Stan zostaje u klienta w `czujka/stan.json`.
PYTANIE_PO_PIERWSZEJ_MAPIE, PYTANIE_PO_TYGODNIU, PYTANIE_TEMAT_ZESPOLU = (
    "po_pierwszej_mapie", "po_tygodniu", "temat_zespolu")
# Czwarte pytanie (decyzja Mirka 12.10.2026, tygodniowy przegląd katalogu procesów): co Czujka przeoczyła.
# Pada po drugiej mapie, czyli gdy mapa powstała co najmniej w dwóch różnych dniach, i jak pozostałe
# najwyżej raz, najwyżej jedno pytanie dziennie, nigdy w środku pracy, wyłączalne.
PYTANIE_BRAK_PROCESU = "brak_procesu"
PYTANIA_O_OPINIE = {
    PYTANIE_PO_PIERWSZEJ_MAPIE: "Co było najbardziej przydatne?",
    PYTANIE_PO_TYGODNIU: "Czego brakuje?",
    PYTANIE_TEMAT_ZESPOLU: "Czego potrzebowałby Twój zespół?",
    PYTANIE_BRAK_PROCESU: "Jakiego procesu albo narzędzia Czujka u Ciebie nie znalazła?",
}
DNI_DO_PYTANIA_PO_TYGODNIU = 7
MAP_DO_PYTANIA_O_BRAK_PROCESU = 2
ZAPROSZENIE_OPINII = ("Jeśli chcesz nam odpowiedzieć, napisz „opinia:” i kilka słów. "
                      "Zanim cokolwiek wyślę, pokażę Ci dokładny tekst.")
WYLACZENIE_PYTAN = "Nie chcesz takich pytań? Napisz „wyłącz pytania o opinię”."
ODPOWIEDZ_O_ZESPOLE = "Czujka dla zespołu jest częścią AI Biznes Lab - Next Level. O szczegóły zapytaj na kontakt@aibizneslab.pl"


def pytanie_o_opinie(stan: dict, data: str, moment: str, *, w_trakcie: bool = False) -> tuple[dict | None, dict]:
    """Jedno pytanie o opinię w momencie wartości. Każdy moment najwyżej raz, najwyżej jedno pytanie
    dziennie (jedna rozmowa), nigdy w środku pracy i nigdy po „wyłącz pytania o opinię”. Pytanie po
    tygodniu dopiero siedem dni po pierwszej mapie. Zwraca pytanie albo None i nowy stan."""
    stan = dict(stan)
    if w_trakcie or stan.get("pytania_o_opinie") == "wylaczone" or moment not in PYTANIA_O_OPINIE:
        return None, stan
    zadane = dict(stan.get("pytania_o_opinie_zadane") or {})
    if moment in zadane or data in zadane.values():
        return None, stan
    if moment == PYTANIE_PO_TYGODNIU:
        try:
            dni = (datetime.strptime(data, "%Y-%m-%d") - datetime.strptime(str(stan.get("pierwsza_mapa")), "%Y-%m-%d")).days
        except ValueError:
            return None, stan
        if dni < DNI_DO_PYTANIA_PO_TYGODNIU:
            return None, stan
    if moment == PYTANIE_BRAK_PROCESU and len(set(stan.get("przebiegi") or [])) < MAP_DO_PYTANIA_O_BRAK_PROCESU:
        return None, stan
    zadane[moment] = data
    stan["pytania_o_opinie_zadane"] = zadane
    return {"moment": moment, "pytanie": PYTANIA_O_OPINIE[moment], "zaproszenie": ZAPROSZENIE_OPINII,
            "wylaczenie": WYLACZENIE_PYTAN}, stan


def pytanie_teraz(stan: dict, data: str, pierwszy_krok: dict | None, *, w_trakcie: bool = False) -> tuple[dict | None, dict]:
    """Pierwsze pasujące, jeszcze niezadane pytanie: w dniu pierwszej mapy tylko „po pierwszej mapie”,
    potem temat zespołu (gdy pierwszy krok idzie do współpracownika), „po tygodniu” i po drugiej mapie
    pytanie o proces albo narzędzie, którego Czujka nie znalazła."""
    if stan.get("pierwsza_mapa") == data:
        momenty = [PYTANIE_PO_PIERWSZEJ_MAPIE]
    else:
        momenty = ([PYTANIE_TEMAT_ZESPOLU] if pierwszy_krok and pierwszy_krok.get("typ") == nk.OSOBA else []) + [
            PYTANIE_PO_TYGODNIU, PYTANIE_BRAK_PROCESU]
    for moment in momenty:
        pytanie, nowy = pytanie_o_opinie(stan, data, moment, w_trakcie=w_trakcie)
        if pytanie:
            return pytanie, nowy
    return None, stan


def _czysta_odpowiedz(tekst: str | None) -> str:
    tekst = re.sub(r"\s+", " ", tekst or "").strip()
    if not tekst or bez_ogonkow(tekst).strip(" .") in POMIN:
        return ""
    return tekst[:400]


CZASOWNIK_OSOBY_EN_RE = re.compile(
    r"^\s*(.{1,40}?)\s+(?:handles|handle|manages|manage|runs|run|owns|own|does|do|leads|lead|sends|send|writes|write|covers|cover)\s+(.+)$",
    re.IGNORECASE,
)


def procesy_w_tekscie(tekst: str, katalog: dict, jezyk: str = "pl") -> list[str]:
    t = " " + bez_ogonkow(tekst) + " "
    t_en = " " + re.sub(r"\s+", " ", (tekst or "").lower()).strip() + " "
    i18n = wczytaj_i18n("en") if jezyk == "en" else {}
    slowa_en_mapa = i18n.get("slowa_rozmowy") or {}
    wykl_en_mapa = i18n.get("wykluczenia_rozmowy") or {}
    wynik = []
    for p in katalog["procesy"]:
        pid = p["id"]
        if jezyk == "en":
            slowa_en = tuple(slowa_en_mapa.get(pid) or ())
            if not any(s in t_en and _od_poczatku_slowa(s).search(t_en) for s in slowa_en):
                continue
            if any(w in t_en for w in wykl_en_mapa.get(pid, ())):
                continue
            wynik.append(pid)
            continue
        slowa = SLOWA_ROZMOWY.get(pid, ()) + slowa_procesu(p)[1]
        if not any(s in t and _od_poczatku_slowa(s).search(t) for s in slowa):
            continue
        if any(w in t for w in WYKLUCZENIA_ROZMOWY.get(pid, ())):
            continue
        wynik.append(pid)
    return wynik


def _fragmenty(tekst: str, jezyk: str = "pl") -> list[str]:
    wzor = r"[,;\n.]| and " if jezyk == "en" else r"[,;\n.]| oraz "
    return [f.strip() for f in re.split(wzor, tekst) if f.strip()]


# „drugi sprzedawca obsługa klientów”: przymiotnik przed rolą należy do osoby, nie zostaje sam
# (próba Mirka 12.10.2026: „prowadzi go drugi”).
PRZED_ROLA = {"drugi", "druga", "drugie", "pierwszy", "pierwsza", "trzeci", "trzecia", "nowy", "nowa", "starszy",
              "starsza", "mlodszy", "mlodsza", "glowny", "glowna", "nasz", "nasza", "moj", "moja"}


def _osoba_i_zadania(fragment: str, katalog: dict, jezyk: str = "pl") -> tuple[str, str]:
    """„Ania: faktury”, „Ania - faktury”, „Ania robi faktury”, „Ania faktury”, „faktury robi Ania”."""
    if jezyk == "en":
        m = re.match(r"^\s*([^:]{1,40}?)\s*(?::| - )\s*(.+)$", fragment) or CZASOWNIK_OSOBY_EN_RE.match(fragment)
    else:
        m = re.match(r"^\s*([^:]{1,40}?)\s*(?::| - )\s*(.+)$", fragment) or CZASOWNIK_OSOBY_RE.match(fragment)
    if m:
        osoba, reszta = m.group(1).strip(), m.group(2).strip()
    else:
        slowa = fragment.split()
        if len(slowa) < 2:
            return "", fragment
        osoba, reszta = slowa[0], " ".join(slowa[1:])
        wlasciciel_zestaw = (
            set((wczytaj_i18n("en").get("rozpoznawanie_odpowiedzi") or {}).get("wlasciciel") or ())
            if jezyk == "en"
            else OSOBA_WLASCICIEL
        )
        if bez_ogonkow(" ".join(slowa[:2])) in wlasciciel_zestaw:
            osoba, reszta = " ".join(slowa[:2]), " ".join(slowa[2:])
        elif jezyk != "en" and bez_ogonkow(slowa[0]) in PRZED_ROLA and len(slowa) > 2 and not procesy_w_tekscie(slowa[1], katalog, jezyk):
            osoba, reszta = " ".join(slowa[:2]), " ".join(slowa[2:])
    if procesy_w_tekscie(osoba, katalog, jezyk) and not procesy_w_tekscie(reszta, katalog, jezyk):
        osoba, reszta = reszta, osoba
    if procesy_w_tekscie(osoba, katalog, jezyk) or len(osoba) > 40:
        return "", fragment
    return osoba, reszta


def osoby_i_zadania(tekst: str, katalog: dict, jezyk: str = "pl") -> list[tuple[str, str]]:
    """Pary (osoba, zadania) z odpowiedzi „kto co robi”. Gdy odpowiedź dzieli osoby średnikiem albo
    nową linią, część po przecinku należy do tej samej osoby („sprzedawczyni sprawdza stany,
    kompletuje i wydaje towar”); bez średnika przecinek dzieli osoby („ja oferty, Ania faktury”)."""
    if not re.search(r"[;\n]", tekst or ""):
        return [_osoba_i_zadania(f, katalog, jezyk) for f in _fragmenty(tekst, jezyk)]
    wynik = []
    wzor_czesci = r",| and " if jezyk == "en" else r",| oraz "
    for zdanie in [z.strip() for z in re.split(r"[;\n.]", tekst) if z.strip()]:
        czesci = [c.strip() for c in re.split(wzor_czesci, zdanie) if c.strip()]
        osoba, reszta = _osoba_i_zadania(czesci[0], katalog, jezyk)
        wynik.append((osoba, reszta))
        wynik += [(osoba, c) if osoba else ("", c) for c in czesci[1:]]
    return wynik


def pytania_wywiadu(jezyk: str = "pl") -> list[dict]:
    if jezyk == "en":
        return [dict(p) for p in wczytaj_i18n("en").get("wywiad_pytania") or PYTANIA_WYWIADU]
    return [dict(p) for p in PYTANIA_WYWIADU]


def wczytaj_wywiad(folder_wyniku: Path | None) -> dict:
    if folder_wyniku is None:
        return {}
    try:
        tekst = (Path(folder_wyniku) / PLIK_WYWIADU).read_text(encoding="utf-8")
    except OSError:
        return {}
    po_etykiecie = {bez_ogonkow(p["etykieta"]): p["klucz"] for p in PYTANIA_WYWIADU} | {"data": "data"}
    wynik = {}
    for linia in tekst.splitlines():
        m = re.match(r"^\s*-\s*([^:]{2,30}):\s?(.*)$", linia)
        if m and bez_ogonkow(m.group(1).strip()) in po_etykiecie:
            wartosc = m.group(2).strip()
            klucz = po_etykiecie[bez_ogonkow(m.group(1).strip())]
            if klucz == "data" or (wartosc and wartosc != "pominięte" and bramka_odpowiedzi(wartosc)):
                wynik[klucz] = wartosc
    return wynik


def scal_wywiad(stary: dict, nowe: dict, data: str) -> tuple[dict, list[str]]:
    """Nowa odpowiedź zastępuje starą. Odpowiedź z adresem, telefonem, kwotą albo poleceniem jest
    odrzucana i zgłaszana; nie trafia do pliku ani na mapę."""
    wynik = dict(stary)
    odrzucone = []
    zmiana = False
    for klucz in KLUCZE_WYWIADU:
        if klucz not in nowe:
            continue
        tekst = _czysta_odpowiedz(nowe[klucz])
        if tekst and not bramka_odpowiedzi(tekst):
            odrzucone.append(klucz)
            continue
        if tekst:
            wynik[klucz] = tekst
            zmiana = True
    if zmiana or (nowe and not stary.get("data")):
        wynik["data"] = data
    return wynik, odrzucone


def render_wywiad(wywiad: dict) -> str:
    out = [
        "# Rozmowa startowa z Czujką",
        "",
        "> Twoje odpowiedzi z rozmowy startowej. Zostają na tym komputerze, nic nie trafia do AI Biznes Lab.",
        "> Czujka traktuje je jako ślad do potwierdzenia, nie jako opis procesu. Możesz je tu poprawić.",
        "> Nie wpisuj adresów e-mail, telefonów, kwot, haseł ani kluczy. Taki wpis Czujka pomija.",
        "",
        f"- Data: {wywiad.get('data', '')}",
    ]
    for p in PYTANIA_WYWIADU:
        out.append(f"- {p['etykieta']}: {wywiad.get(p['klucz']) or 'pominięte'}")
    return "\n".join(out) + "\n"


def zapisz_wywiad(folder_wyniku: Path, wywiad: dict) -> Path:
    folder_wyniku = Path(folder_wyniku)
    folder_wyniku.mkdir(parents=True, exist_ok=True)
    plik = folder_wyniku / PLIK_WYWIADU
    plik.write_text(render_wywiad(wywiad), encoding="utf-8")
    return plik


def _klucz_wywiadu(nazwa: str) -> str:
    norm = bez_ogonkow(nazwa or "").strip().replace("-", "_").replace(" ", "_")
    if norm in KLUCZE_WYWIADU:
        return norm
    po_etykiecie = {bez_ogonkow(p["etykieta"]): p["klucz"] for p in PYTANIA_WYWIADU}
    return po_etykiecie.get(bez_ogonkow(nazwa or "").strip(), "")


def popraw_wywiad(folder_wyniku: Path, klucz: str, wartosc: str, data: str) -> dict:
    """Poprawia albo czyści wskazaną odpowiedź w rozmowie startowej i zapisuje migawkę do cofnięcia."""
    kan = _klucz_wywiadu(klucz)
    if not kan:
        return {"status": "BLAD", "tekst": "Nie znam takiego pytania rozmowy startowej. Wybierz jedno z pięciu pytań."}
    tekst = _czysta_odpowiedz(wartosc)
    if tekst and not bramka_odpowiedzi(tekst):
        return {"status": "ODRZUCONE_BRAMKA",
                "tekst": "W tej odpowiedzi jest adres, telefon, kwota albo polecenie. Napisz to samo bez tych danych."}
    stary = wczytaj_wywiad(folder_wyniku)
    stan = wczytaj_stan(folder_wyniku)
    stan[KLUCZ_WYWIADU_HISTORIA] = {"wywiad_przed": dict(stary), "zmienione": [kan]}
    zapisz_stan(folder_wyniku, stan)
    nowy = dict(stary)
    if tekst:
        nowy[kan] = tekst
    else:
        nowy.pop(kan, None)
    nowy["data"] = data
    zapisz_wywiad(folder_wyniku, nowy)
    etykieta = next(p["etykieta"] for p in PYTANIA_WYWIADU if p["klucz"] == kan)
    return {
        "status": "ZAPISANO",
        "klucz": kan,
        "wywiad": nowy,
        "odswiez_mape": (Path(folder_wyniku) / "mapa.json").is_file(),
        "tekst": f"Poprawiłem odpowiedź „{etykieta}” w rozmowie startowej.",
    }


def cofnij_wywiad(folder_wyniku: Path) -> dict:
    """Cofa ostatnią zmianę odpowiedzi w rozmowie startowej i przywraca poprzedni stan WYWIAD.md."""
    stan = wczytaj_stan(folder_wyniku)
    mig = stan.get(KLUCZ_WYWIADU_HISTORIA)
    if not isinstance(mig, dict) or not isinstance(mig.get("wywiad_przed"), dict):
        return {"status": "BRAK_DO_COFNIECIA", "tekst": "Nie mam ostatniej odpowiedzi z rozmowy startowej do cofnięcia."}
    poprzedni = dict(mig["wywiad_przed"])
    if any(poprzedni.get(k) for k in KLUCZE_WYWIADU) or poprzedni.get("data"):
        zapisz_wywiad(folder_wyniku, poprzedni)
    else:
        (Path(folder_wyniku) / PLIK_WYWIADU).unlink(missing_ok=True)
    zmienione = [str(x) for x in (mig.get("zmienione") or [])]
    stan[KLUCZ_WYWIADU_HISTORIA] = None
    zapisz_stan(folder_wyniku, stan)
    return {
        "status": "COFNIETO",
        "cofnieto": zmienione,
        "wywiad": poprzedni,
        "odswiez_mape": (Path(folder_wyniku) / "mapa.json").is_file(),
        "tekst": "Cofnąłem ostatnią odpowiedź w rozmowie startowej i przywróciłem poprzedni stan.",
    }


def wpisy_z_wywiadu(wywiad: dict, katalog: dict, jezyk: str = "pl") -> list[dict]:
    """Odpowiedź „kto co robi” jako wpisy pamięci: osoba prowadzi proces (pole „kto prowadzi”),
    a „ja” to właściciel firmy (pole „właściciel”). Pętla następnego kroku nie pyta wtedy drugi raz
    i może przygotować wiadomość do tej osoby. Do pokrycia liczy się najwyżej pole właściciel."""
    tekst = wywiad.get("kto_co_robi") or ""
    data = wywiad.get("data", "")
    nazwy = {p["id"]: p["nazwa"] for p in katalog["procesy"]}
    wlasciciel_zestaw = (
        set((wczytaj_i18n("en").get("rozpoznawanie_odpowiedzi") or {}).get("wlasciciel") or ())
        if jezyk == "en"
        else OSOBA_WLASCICIEL
    )
    wpisy, zajete = [], set()
    for osoba, reszta in osoby_i_zadania(tekst, katalog, jezyk):
        if not osoba or not bramka_odpowiedzi(osoba):
            continue
        wlasciciel = bez_ogonkow(osoba) in wlasciciel_zestaw
        for pid in procesy_w_tekscie(reszta, katalog, jezyk)[:MAKS_PROCESOW_Z_FRAGMENTU]:
            if pid in zajete:
                continue
            zajete.add(pid)
            pole = "wlasciciel" if wlasciciel else nk.POLE_PROWADZENIE
            wpisy.append({
                "id": nk.id_kroku(RODZAJ_WYWIAD, nazwy[pid], [pole]), "rodzaj": RODZAJ_WYWIAD,
                "status": nk.ODPOWIEDZIANE, "proces": nazwy[pid], "pole": pole,
                "tresc": "właściciel firmy" if wlasciciel else osoba,
                "dowod": DOWOD_ROZMOWY.format(data=data), "data": data, "bramka": True,
            })
    return wpisy


def pamiec_z_wywiadem(pamiec: list[dict], wywiad: dict, katalog: dict, jezyk: str = "pl") -> list[dict]:
    """Wpisy z rozmowy zastępują poprzednie wpisy z rozmowy; odpowiedzi na kroki zostają."""
    reszta = [w for w in pamiec if w.get("rodzaj") != RODZAJ_WYWIAD]
    ids = {w["id"] for w in reszta}
    return reszta + [w for w in wpisy_z_wywiadu(wywiad, katalog, jezyk) if w["id"] not in ids]


def oznacz_rozmowe(procesy: list[dict], wywiad: dict, katalog: dict, slady_zlaczy: dict[str, list[str]],
                   data: str, jezyk: str = "pl") -> None:
    """Ślad z rozmowy i ze złączy: proces bez śladu w plikach dostaje status „tylko ślad”, nigdy „znany”."""
    zrodla: dict[str, list[str]] = {}
    for pid in procesy_w_tekscie(wywiad.get("co_boli") or "", katalog, jezyk):
        zrodla.setdefault(pid, []).append("co boli najbardziej")
    for _, reszta in osoby_i_zadania(wywiad.get("kto_co_robi") or "", katalog, jezyk):
        for pid in procesy_w_tekscie(reszta, katalog, jezyk)[:MAKS_PROCESOW_Z_FRAGMENTU]:
            if "kto co robi" not in zrodla.get(pid, []):
                zrodla.setdefault(pid, []).append("kto co robi")
    dowod_rozmowy = DOWOD_ROZMOWY.format(data=wywiad.get("data") or data)
    for p in procesy:
        p["z_rozmowy"] = zrodla.get(p["id"], [])
        p["z_bolu"] = "co boli najbardziej" in p["z_rozmowy"]
        p["ze_zlaczy"] = sorted(set(slady_zlaczy.get(p["id"], [])))
        dodatkowe = ([dowod_rozmowy] if p["z_rozmowy"] else []) + [
            DOWOD_ZLACZA.format(zlacze=z, data=data) for z in p["ze_zlaczy"]]
        if not dodatkowe:
            continue
        p["dowody"] = (p["dowody"] + dodatkowe)[: MAKS_DOWODOW + len(dodatkowe)]
        if p["status"] == NIEZNANY:
            p["status"], p["poziom_dojrzalosci"] = SLAD, 1


def do_potwierdzenia(procesy: list[dict], narzedzia: list[dict]) -> list[dict]:
    """Procesy, które zwykle żyją w narzędziach z rozmowy, a których Czujka jeszcze nie widzi."""
    wynik = []
    for p in procesy:
        if p["status"] != NIEZNANY:
            continue
        zrodla = [n["nazwa"] for n in narzedzia if n["rodzaj"] in p["rodzaje_tropow"] and n["rodzaj"] != "folder_firmy"]
        if zrodla:
            wynik.append({"proces": p["nazwa"], "obszar": p["obszar"], "narzedzia": zrodla[:2],
                          "kluczowy_na_start": p["kluczowy_na_start"]})
    return sorted(wynik, key=lambda x: (not x["kluczowy_na_start"], x["proces"]))


def rozmowa_startowa(procesy: list[dict], wywiad: dict, narzedzia: list[dict], odrzucone: list[str]) -> dict:
    wiem = [{"proces": p["nazwa"], "w_zdaniu": nk.co_w_zdaniu(p), "obszar": p["obszar"], "skad": p["z_rozmowy"],
             "dowod": DOWOD_ROZMOWY.format(data=wywiad.get("data", ""))}
            for p in procesy if p.get("z_rozmowy")]
    return {
        "odpowiedzi": sum(1 for k in KLUCZE_WYWIADU if wywiad.get(k)),
        "data": wywiad.get("data", ""), "wiem_z_rozmowy": wiem,
        "do_potwierdzenia": do_potwierdzenia(procesy, narzedzia),
        "odrzucone_odpowiedzi": [next(p["etykieta"] for p in PYTANIA_WYWIADU if p["klucz"] == k) for k in odrzucone],
        "pytania": [] if wywiad.get("data") else pytania_wywiadu(),
    }


# Złącza ------------------------------------------------------------------------------------

def _slowa_nazwy(nazwa: str) -> list[str]:
    nazwa = re.sub(r"([a-z])([A-Z])", r"\1_\2", nazwa.split("__")[-1])
    return [s for s in re.split(r"[^a-z0-9]+", nazwa.lower()) if s]


def operacja_zlacza(nazwa: str) -> str:
    """Narzędzie złącza wolno wywołać tylko, gdy jego nazwa mówi o odczycie i nie ma słowa zapisu."""
    slowa = set(_slowa_nazwy(nazwa))
    if not slowa or slowa & ZAPIS_ZLACZA or not slowa & ODCZYT_ZLACZA:
        return ZABLOKOWANA
    return DOZWOLONA


def plan_zlaczy(katalog: dict, dostepne: list[str], stan: dict) -> dict:
    """Jedna prośba o zgodę naraz, w kolejności warstw katalogu; kolejna dopiero po decyzji."""
    znane, spoza = dopasuj_narzedzia(katalog, dostepne)
    warstwa_rodzaju = {r["id"]: r["warstwa"] for r in katalog["rodzaje_narzedzi"]}
    decyzje = stan.get("zlacza") or {}
    kolejka = sorted(((warstwa_rodzaju[n["rodzaj"]], n["nazwa"], n) for n in znane if n["rodzaj"] != "folder_firmy"),
                     key=lambda x: (x[0], x[1]))
    prosba, kolejne = None, []
    for warstwa, nazwa, n in kolejka:
        if nazwa in decyzje:
            continue
        opis = {"zlacze": nazwa, "warstwa": warstwa, "zakres_tylko_odczyt": zakres_po_ludzku(n["rodzaj"]),
                "zakres_techniczny": n["dostep_tylko_odczyt"], "ryzyko_rodo": n["ryzyko_rodo"]}
        if n["rodzaj"] == "poczta":
            opis["uwaga"] = "Tylko Twoja skrzynka, z poczty tylko tematy i etykiety, bez treści wiadomości."
        opis["konto"] = LINIA_KONTA
        if prosba is None:
            prosba = opis
        else:
            kolejne.append(nazwa)
    return {
        "dostepne": [n["nazwa"] for n in znane], "spoza_katalogu": spoza,
        "zgoda": sorted(k for k, v in decyzje.items() if v.get("decyzja") == "zgoda"),
        "odmowa": sorted(k for k, v in decyzje.items() if v.get("decyzja") == "odmowa"),
        "prosba": prosba, "kolejne": kolejne,
        "komunikat": "" if dostepne else "Brak podłączonych złączy. Mapa działa na folderze i rozmowie startowej.",
    }


def slady_ze_zlaczy(katalog: dict, wpisy: list[str], zgody: set[str]) -> tuple[dict[str, list[str]], int]:
    """Tytuły z odczytu złącza („Dysk Google: Szablon oferty”) zamieniamy na proces i nazwę złącza.
    Tytuł nie jest zapisywany. Złącze bez zgody i tytuł z adresem, telefonem, kwotą albo poleceniem
    są pomijane."""
    wynik: dict[str, list[str]] = {}
    pominiete = 0
    for wpis in wpisy:
        zlacze, _, tytul = wpis.partition(":")
        znane, _ = dopasuj_narzedzia(katalog, [zlacze.strip()])
        nazwa = znane[0]["nazwa"] if znane else ""
        if not nazwa or nazwa not in zgody or not tytul.strip() or not bramka_odpowiedzi(tytul):
            pominiete += 1
            continue
        for pid in procesy_w_tekscie(tytul, katalog)[:MAKS_PROCESOW_Z_FRAGMENTU]:
            if nazwa not in wynik.setdefault(pid, []):
                wynik[pid].append(nazwa)
    return wynik, pominiete


# Tytuł strony, który nazywa procedurę („Proces X”, „Checklista X”), mówi, jak wygląda praca: daje część
# procentu i jedno trafne pytanie o osobę zamiast zera (Mirek 12.10.2026, Notion z 21 stronami dawał 0%).
PROCEDURA_TYTULU_RE = re.compile(r"(\bproces|procedur|checklist|instrukcj|runbook|\bsop\b|krok po kroku|\bjak (wystawi|obslu|robi|przygotow))")


def procedury_ze_zlaczy(katalog: dict, wpisy: list[str], zgody: set[str]) -> dict[str, list[str]]:
    """Procesy z tytułów procedur ze złączy, na które właściciel się zgodził. Tytuł nie jest zapisywany."""
    wynik: dict[str, list[str]] = {}
    for wpis in wpisy:
        zlacze, _, tytul = wpis.partition(":")
        znane, _ = dopasuj_narzedzia(katalog, [zlacze.strip()])
        nazwa = znane[0]["nazwa"] if znane else ""
        if not nazwa or nazwa not in zgody or not bramka_odpowiedzi(tytul) or not PROCEDURA_TYTULU_RE.search(bez_ogonkow(tytul)):
            continue
        for pid in procesy_w_tekscie(tytul, katalog)[:MAKS_PROCESOW_Z_FRAGMENTU]:
            if nazwa not in wynik.setdefault(pid, []):
                wynik[pid].append(nazwa)
    return wynik


def grafika_karty(procent) -> str:
    """Grafika dla karty do udostępniania: najpierw dedykowany asset R13, jeśli obecny w pakiecie, inaczej próg mapy."""
    if GRAFIKI and (GRAFIKI / GRAFIKA_KARTY_R13).is_file() and not (GRAFIKI / GRAFIKA_KARTY_R13).is_symlink():
        return GRAFIKA_KARTY_R13
    return grafika_mapy(procent)
