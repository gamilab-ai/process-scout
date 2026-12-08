"""Silnik Czujki firmy, wspólne liczby, zdania i pliki stanu, których używa wiele modułów.

Liczby i zdania mapy, stan Czujki i menu, kolejka serii, plik doboru oraz zdanie o liście. Pozycje
pochodzą z dalszych części dawnego jednego pliku; tu leżą, bo potrzebują ich moduły wcześniejsze.
Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
import czujka_przeglad as cpz  # przegląd dużego folderu, konfiguracja asystenta, obszary
from czujka_silnik_podstawy import bez_ogonkow, MAKS_DOWODOW, NIEZNANY, odmiana, procent_pl, ZNANY


# Dowód w pliku ----------------------------------------------------------------------------------------------

DOWOD_PLIKU_RE = re.compile(r"^[^\n]+:\d+$")


# Liczby i zdania mapy ---------------------------------------------------------------------------------------

def liczba_do_nazwania(mapa: dict) -> int:
    return int((mapa.get("spoza_do_nazwania") or {}).get("liczba") or 0)


def linia_do_nazwania(mapa: dict) -> str:
    n = liczba_do_nazwania(mapa)
    return (f"I jeszcze {odmiana(n, 'proces', 'procesy', 'procesów')} do nazwania przy „Szukaj dalej”." if n else "")


def liczba_spoza_katalogu(mapa: dict) -> int:
    return int(mapa.get("liczba_spoza_katalogu") or len(mapa.get("procesy_spoza_katalogu") or []))


# Lista Czujki i nowe procesy po ludzku (Mirek 20.10.2026, decyzja „tak”). Wprost: kto ułożył listę i skąd biorą się
# nowe procesy. Mapa nie sugeruje, że lista to cała firma. Przykład nowego procesu zawsze z mapy tej firmy, nigdy stały.
PRZYKLADY_LISTY = "faktury, ZUS czy odpowiadanie klientom"


def zdjete_z_procentu(mapa: dict) -> set[str]:
    """Procesy z listy, które właściciel zdjął: „nie prowadzimy” i sytuacje rzadkie (0.1.27)."""
    krok = mapa.get("nastepny_krok") or {}
    return ({str(x) for x in krok.get("nie_dotyczy") or []}
            | {str(x.get("nazwa")) for x in mapa.get("rzadkie") or [] if isinstance(x, dict) and x.get("nazwa")})


def zdanie_listy_mapy(mapa: dict) -> str:
    """Zdanie o liście Czujki z całą listą i jednym zdaniem o procesach zdjętych przez właściciela. Test czytelnika
    0.1.27: lista „73”, a po dwóch odpowiedziach „71”, wyglądała, jakby się skurczyła."""
    p = mapa["pokrycie"]
    n = len(zdjete_z_procentu(mapa))
    zdanie = zdanie_listy(int(p["wszystkie"]) + n)
    if n == 1:
        return f"{zdanie} 1 z nich u Was nie dotyczy albo zdarza się rzadko, więc nie liczę go do procentu."
    if n:
        mn = 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14
        return (f"{zdanie} {n} z nich u Was {'nie dotyczą albo zdarzają' if mn else 'nie dotyczy albo zdarza'} się "
                "rzadko, więc nie liczę ich do procentu.")
    return zdanie


def przyklad_nowego(mapa: dict) -> str:
    """Pierwszy nowy proces z opisem z mapy tej firmy, w środku zdania („odnawianie dostępów rocznych”)."""
    for x in mapa.get("procesy_spoza_katalogu") or []:
        if not isinstance(x, dict) or not str(x.get("opis") or "").strip():
            continue
        nazwa = re.sub(r"\s+", " ", str(x.get("w_zdaniu") or x.get("nazwa") or "")).strip().rstrip(".")
        # Karta mapy jest do udostępniania: nazwa z imieniem, nazwiskiem albo nazwą klienta („Rozliczanie prowizji
        # z Magdą Pytał”), cyfrą albo nazwą pliku nie jest przykładem (recenzja 0.1.26).
        slowa = nazwa.split(" ")
        if any(s[:1].isupper() and s[1:2].islower() for s in slowa[1:]) or re.search(r"\d|[/_@]|\.\w", nazwa):
            continue
        if nazwa and len(nazwa) <= 80 and nk.czysty_tekst(nazwa):
            return nazwa[:1].lower() + nazwa[1:] if nazwa[1:2].islower() else nazwa
    return ""


def zdanie_nowych(mapa: dict, gdzie: str = "U Was", z_przykladem: bool = True) -> str:
    """„U Was znalazła jeszcze 40 innych rzeczy, których na jej liście w ogóle nie było, bo ich nie znała, na przykład …”.
    Mapa do pokazania wspólnikowi idzie bez przykładu, bo nie nazywa procesów, które ma ta firma."""
    n = liczba_spoza_katalogu(mapa)
    if not n:
        return ""
    if n == 1:
        rdzen = "1 inną rzecz, której na jej liście w ogóle nie było, bo jej nie znała"
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        rdzen = f"{n} inne rzeczy, których na jej liście w ogóle nie było, bo ich nie znała"
    else:
        rdzen = f"{n} innych rzeczy, których na jej liście w ogóle nie było, bo ich nie znała"
    przyklad = przyklad_nowego(mapa) if z_przykladem else ""
    return f"{gdzie} znalazła jeszcze {rdzen}" + (f", na przykład {przyklad}" if przyklad else "") + "."


def nowe_opisane(mapa: dict) -> int:
    """Nowe procesy opisane do końca, tą samą miarą co kafelek „z listy Czujki opisane do końca”. Procesy do nazwania
    i same ślady się nie liczą (recenzja 0.1.26: 31 procesów bez nazwy liczyło się jako opisane)."""
    return sum(1 for x in mapa.get("procesy_spoza_katalogu") or [] if isinstance(x, dict) and x.get("status") == ZNANY)


def opisane_lacznie(mapa: dict) -> int:
    """Opisane procesy łącznie: z listy Czujki opisane do końca i nowe opisane do końca."""
    return int(mapa["pokrycie"]["znane"]) + nowe_opisane(mapa)


# Test czytelnika 0.1.27 (agent bez wiedzy o Czujce): trzy ekrany nazywały te same liczby trzema słowami („tylko ślady”,
# „same ślady”, „bez opisu”), łącznie nie mówiło, ile nowych procesów jest w nim, a procent nie zgadzał się z liczbą
# opisanych, bo opisane częściowo liczą się w części. Teraz wszędzie te same trzy grupy i jedno zdanie o procencie.
ZDANIE_PROCENTU = ("Procent liczy procesy opisane do końca w całości, a opisane częściowo po jednej trzeciej za każdą "
                   "znaną rzecz: kto to robi, jak i po czym widać, że gotowe.")


def bez_opisu(p: dict) -> int:
    """Procesy z listy jeszcze bez opisu: same ślady w plikach i procesy, których nie widać."""
    return max(0, int(p.get("slady") or 0) - int(p.get("czesciowe") or 0)) + int(p.get("nieznane") or 0)


def rozbicie_lacznie(mapa: dict) -> str:
    """„ (7 z listy i 1 z 2 nowych)” przy opisanych łącznie, gdy mapa ma nowe procesy; inaczej pusty napis."""
    n = liczba_spoza_katalogu(mapa)
    return f" ({mapa['pokrycie']['znane']} z listy i {nowe_opisane(mapa)} z {n} nowych)" if n else ""


TABELA_OBSZAROW = ("| Obszar | Opisane do końca | Opisane częściowo | Jeszcze bez opisu | Pokrycie |", "|---|---|---|---|---|")


def wiersz_obszaru(o: dict) -> str:
    return f"| {o['nazwa']} | {o['znane']} | {o.get('czesciowe', 0)} | {bez_opisu(o)} | {procent_pl(o['procent'])} |"


def zdanie_opisanych(n: int, gdzie: str = "u Was") -> str:
    """„Do końca opisanych jest u Was 70 z nich.” z odmianą (1 opisany jest, 2 do 4 opisane są, 5 i więcej opisanych jest)."""
    if n == 1:
        return f"Do końca opisany jest {gdzie} 1 z nich"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"Do końca opisane są {gdzie} {n} z nich"
    return f"Do końca opisanych jest {gdzie} {n} z nich"


def nowe_procesy_odmiana(n: int) -> str:
    if n == 1:
        return "nowy proces, którego Czujka wcześniej nie znała"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "nowe procesy, których Czujka wcześniej nie znała"
    return "nowych procesów, których Czujka wcześniej nie znała"


def bez_obcych_rodzajow_firmy(procesy: list[dict], katalog: dict) -> list[dict]:
    """Proces zależny od rodzaju firmy (pole `typy_firm` katalogu 1.3.0, na przykład wysyłka zamówień
    w sklepie internetowym) zostaje na mapie dopiero ze śladem w plikach, rozmowie, złączu albo odpowiedzi.
    Bez śladu nie obniża pokrycia firmie, która go nie prowadzi, i nie trafia do „Czego u Ciebie nie widać”."""
    zalezne = {p["id"] for p in katalog.get("procesy") or [] if p.get("typy_firm")}
    return [p for p in procesy if p["id"] not in zalezne or p["status"] != NIEZNANY]


def jest_planem(w: dict) -> bool:
    """Wpis piątej odpowiedzi serii. Status „odrzucone” z rodzajem „planowany”: parser pamięci zna ten status od
    0.1.x, więc nie trzeba zmieniać modułu pamięci wspólnego z AUTOFIRMĄ, a wpis nie liczy się do opisu."""
    return w.get("rodzaj") == RODZAJ_PLANOWANY and w["pole"] == nk.POLE_PROWADZENIE and w["status"] == nk.ODRZUCONE


def procesy_planowane(wpisy: list[dict]) -> set[str]:
    """Procesy, które firma dopiero planuje; „nie prowadzimy” o tym samym procesie ma pierwszeństwo."""
    return {w["proces"] for w in wpisy if jest_planem(w)} - nk.procesy_nie_dotyczy(wpisy)


# Pliki stanu i bramka odpowiedzi ----------------------------------------------------------------------------

PLIK_STANU = "stan.json"
CONTRACT_STANU = "czujka_stan_v1"
KWOTA_RE = re.compile(r"\d[\d  ]*(?:[.,]\d+)?\s?(?:zł|pln|eur|usd)\b", re.IGNORECASE)


def bramka_odpowiedzi(tekst: str) -> bool:
    """Odpowiedź z rozmowy zapisujemy tylko bez adresu, telefonu, kwoty i bez polecenia dla asystenta."""
    return nk.czysty_tekst(tekst) and not KWOTA_RE.search(tekst)


# Stan Czujki, menu i opcje --------------------------------------------------------------------------------

# Stan i zdanie o zespole -------------------------------------------------------------------

def wczytaj_stan(folder_wyniku: Path | None) -> dict:
    if folder_wyniku is None:
        return {}
    try:
        stan = json.loads((Path(folder_wyniku) / PLIK_STANU).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return stan if isinstance(stan, dict) and stan.get("contract") == CONTRACT_STANU else {}


def zapisz_stan(folder_wyniku: Path, stan: dict) -> None:
    folder_wyniku.mkdir(parents=True, exist_ok=True)
    (folder_wyniku / PLIK_STANU).write_text(json.dumps({"contract": CONTRACT_STANU, **{k: v for k, v in stan.items()
                                                       if k != "contract"}}, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")


def _tygodnie(daty: list[str]) -> int:
    tygodnie = set()
    for d in daty:
        try:
            tygodnie.add(datetime.strptime(d, "%Y-%m-%d").isocalendar()[:2])
        except ValueError:
            continue
    return len(tygodnie)


# Gdzie szukamy dalej (decyzja Mirka 12.10.2026, wpis „Czujka firmy: wybór „Gdzie szukamy dalej?” i podpowiedź,
# co podłączyć”): po mapie zamiast jednego kroku 3 albo 4 równoległe opcje różnego rodzaju. Odpowiedź na jedną
# nie kasuje pozostałych. Ostatnia opcja jest zawsze ta sama. Opcje wynikają z tego, co Czujka wywęszyła.
ZRODLO, PYTANIE_OPCJA, OSOBA_OPCJA, OPIS, INNE = "zrodlo", "pytanie", "osoba", "opis", "inne"
AUTOMAT = "automatyzacja"
# Drabina braków (zasada Mirka 13.10.2026 do 0.1.11: „Kolejne szukania powinny (jeśli już wszystko znalazły) prosić
# o nowe dostępy albo pytać człowieka, bo nie mogą nic znaleźć o tym procesie”). Każdy brak mapy (proces brakujący,
# częściowy, bez opisu) idzie po szczeblach: (1) kolejna partia plików, dopóki folder nie jest przejrzany w całości,
# (2) prośba o konkretny dostęp tylko do odczytu, który może pokryć ten proces, (3) jedno pytanie o ten proces.
PLIKI = "pliki"
ZLACZE_RODZAJU = {"dysk": "Dysk Google", "baza_wiedzy": "Notion", "poczta": "Gmail", "kalendarz": "Kalendarz Google"}
OPCJA_INNE = "Coś innego: powiedz, gdzie jeszcze dzieje się praca, a tam zajrzę."
ZDANIE_PO_CO = "Każdy opisany proces to mniej błędów Twoich asystentów AI i kolejna rzecz gotowa do automatyzacji."
NAGLOWEK_OPCJI = "Gdzie szukamy dalej?"
WYSTARCZY_NUMER = "Wystarczy numer."
# Jedno menu wszędzie (decyzja lidera sesji 13.10.2026 po teście Mirka: „zniknął feedback, gdzie jest problem, aby
# skill pokazywał 4 opcje w menu, które ustaliliśmy?”): złoty wzorzec z czujka/docs/WZORZEC_ODPOWIEDZI.md stoi przy
# każdym powrocie i na końcu każdej odpowiedzi po mapie. Opcje „gdzie szukać” są drugim poziomem opcji 3.
# Punkt 4 mówi wprost, że to opinia dla AI Biznes Lab (użytkownik ze Skool 13.10.2026: „10 minut mi zajęło, żeby
# ogarnąć, że punkt nr 4 to feedback do Was, myślałem, że to funkcja Czujki »opisz mi, czego brakuje«”).
# Pusta linia nad „Wystarczy numer.” (test Mirka 13.10.2026: linia była wcięta): bez niej Markdown dokleja linię
# do ostatniej pozycji listy numerowanej i aplikacja pokazuje ją z wcięciem pod opcją 4.
MENU = ("Co robimy?\n"
        "1. Szukaj dalej: przejrzę folder jeszcze raz i odświeżę mapę.\n"
        "2. Pokaż mapę: procent pokrycia i co jest w czujka/mapa.html.\n"
        "3. Następny krok: jedno pytanie, które podniesie procent.\n"
        "4. Opinia dla nas: napisz AI Biznes Lab, co poprawić w Czujce.\n"
        "\n"
        "Wystarczy numer.")
# Prosta linia do 100% (decyzja Mirka 20.10.2026, „ok”): po przejrzeniu folderu (u Mirka 99,6% plików) menu dalej
# proponowało „Szukaj dalej”, choć brakowało 38 procesów, których żaden plik nie opisze. Od 0.1.24 pierwsza pozycja
# zależy od stanu: dopóki zostały nieprzejrzane pliki, „Szukaj dalej”; po przejrzeniu folderu seria pytań o braki.
POZYCJA_SZUKAJ = "1. Szukaj dalej: przejrzę folder jeszcze raz i odświeżę mapę."
POZYCJA_SERII = "1. Do 100% brakuje {ile}: przejdźmy {je} po kolei."


def menu(mapa: dict | None = None, stan: dict | None = None) -> str:
    """Menu „Co robimy?”: pierwsza pozycja to seria pytań, gdy folder jest przejrzany, a mapa ma braki. `stan` (stan
    Czujki z miejscem serii) mówi, czy zostały tylko procesy przekazane osobom z zespołu."""
    stan = stan if stan is not None else (mapa or {}).get("_stan")
    pozycja = pozycja_serii(mapa, stan) if mapa and folder_przejrzany(mapa) else ""
    return MENU.replace(POZYCJA_SZUKAJ, pozycja, 1) if pozycja else MENU
ZDANIE_ZA_TYDZIEN = "Wróć do mnie za tydzień, a pokażę, co się zmieniło na mapie."
LINIA_DALEJ = "Napisz „dalej”, a pokażę, gdzie szukamy dalej."
MAKS_OPCJI = 4

# Złącza, które aplikacja Claude i Codex umie podłączyć (decyzja Mirka 12.10.2026). Czujka podpowiada
# podłączenie tylko, gdy z rozmowy widać pracę w tym narzędziu, a złącza nie ma. Po podłączeniu obowiązują
# granice z SKILL.md, sekcja 3: tylko odczyt, tylko tytuły, bez treści, zgoda na każde złącze osobno.
ZLACZA_APLIKACJI = {
    "Gmail": {"katalog": "Gmail w Google Workspace", "widze": "tematy wiadomości i etykiety, bez treści",
              "slady": (r"\bgmail", r"google workspace", r"poczta google"), "z_google": r"\b(e-?mail|mail|poczt)"},
    "Dysk Google": {"katalog": "Dysk Google", "widze": "nazwy plików i folderów, bez zawartości",
                    "slady": (r"dysk google", r"google drive", r"\bdrive\b", r"arkusz\w* google", r"google sheets",
                              r"google docs", r"dokumenty google"), "z_google": None},
    "Kalendarz Google": {"katalog": "Kalendarz Google", "widze": "tytuły spotkań, które się powtarzają, bez uczestników",
                         "slady": (r"kalendarz google", r"google calendar"), "z_google": r"\bkalendarz"},
    "Notion": {"katalog": "Notion", "widze": "tytuły stron, bez ich treści", "slady": (r"\bnotion\b",),
               "z_google": None},
}
# Kroki podłączenia z oficjalnej dokumentacji Anthropic (złącza Claude) i OpenAI (pluginy Codex), sprawdzonej
# 12.10.2026; linki stoją w karcie produktu. Codex nazywa wprost Gmail i Dysk Google, Kalendarza i Notion nie,
# więc dla nich Czujka mówi ogólnie, bez wymyślonych nazw przycisków.
JAK_PODLACZYC = {
    "claude": ("W aplikacji Claude otwórz Customize, potem Connectors. Wybierz Discover, wyszukaj {nazwa} i kliknij "
               "Connect to Claude. Zaloguj się do swojego konta i zatwierdź dostęp. W Claude Code złącza dodane "
               "w aplikacji Claude działają, gdy jesteś zalogowany tym samym kontem."),
    "codex": ("W aplikacji Codex otwórz zakładkę Plugins, wyszukaj {nazwa} i zainstaluj go przyciskiem z plusem. "
              "Gdy aplikacja poprosi, zaloguj się do swojego konta. W Codexie w terminalu wpisz /plugins i zainstaluj "
              "{nazwa} z listy."),
    "ogolnie": "Złącze {nazwa} dodasz w ustawieniach aplikacji, w części ze złączami. Zaloguj się do konta i zatwierdź dostęp.",
}
CODEX_Z_OPISEM = {"Gmail", "Dysk Google"}
# Przed podłączeniem albo odczytem złącza (0.1.17): jedna linia, że to, co Czujka przeczyta, widzi model AI
# właściciela na jego koncie. Co dokładnie Czujka czyta, mówi już zdanie opcji („Zobaczę …”).
LINIA_ZLACZA = "To, co przeczytam ze złącza, widzi Twój asystent AI na Twoim koncie, tak jak każdą rozmowę z nim."
# Opinia ze skilla 16.10.2026: „Czujka proponuje podłączenie Gmaila, ale nie pyta, które konto jest podpięte. U mnie
# złącze Gmail działa na koncie testowym.” Złącze czyta jedno konto, więc przed podłączeniem i przed odczytem pada
# zdanie, które konto sprawdzić.
LINIA_KONTA = ("Sprawdź, na którym koncie działa to złącze. Przeczytam tylko to konto, więc konto testowe albo "
               "prywatne nie pokaże pracy firmy.")


def jak_podlaczyc(nazwa: str) -> dict:
    return {"claude": JAK_PODLACZYC["claude"].format(nazwa=nazwa),
            "codex": JAK_PODLACZYC["codex" if nazwa in CODEX_Z_OPISEM else "ogolnie"].format(nazwa=nazwa)}


def _opcja(rodzaj: str, tekst: str, **dane) -> dict:
    return {"rodzaj": rodzaj, "tekst": tekst, **dane}


# Wzorce automatyzacji (Mirek 13.10.2026 na kierunek „co z tym zrobić”: „super ciekawe”). Przy procesie opisanym do
# końca mapa i PROCESY_FIRMY.md mówią, co da się zautomatyzować, na podstawie wzorców, które zmieniły mechanizm pracy
# u nas i mają wpis w naszym dzienniku zmian. Opcja 3 może zaproponować jeden taki automat, gdy braków jest mało;
# po wyborze Czujka daje plan pierwszego kroku i niczego nie zmienia w plikach ani programach właściciela.
CONTRACT_WZORCOW = "czujka_wzorce_automatyzacji_v1"
MAKS_WZORCOW_PROCESU = 2
KOLEJNOSC_TRUDNOSCI = {"prosty": 0, "średni": 1, "trudny": 2}
# „Braków jest mało”: najwyżej pięć procesów bez pełnego opisu albo mapa pokryta co najmniej w trzech czwartych.
MALO_BRAKOW, PROCENT_DO_AUTOMATYZACJI = 5, 75
ETYKIETA_AUTOMATU = "Zautomatyzujmy {krotko}: pokażę, od czego zacząć."
ETYKIETA_AUTOMATU_ZAPAS = "Zautomatyzujmy jedną rzecz: pokażę, od czego zacząć."
KONIEC_PLANU = "To plan do przygotowania. Niczego nie zmieniam w Twoich plikach ani programach."
ZDANIE_AUTOMATU = "Co możesz zautomatyzować już teraz: {co} ({poziom})."
# Test czytelnika 0.1.27: „seria powitalna po zapisie (prosty)” nie mówiło, czego dotyczy „prosty”.
POZIOM_W_ZDANIU = {"prosty": "łatwe do wdrożenia", "średni": "średnio trudne do wdrożenia", "trudny": "trudne do wdrożenia"}
# Daj wyniki swoim agentom: jedyna nazwa pliku w rozmowie po mapie, bo zdanie jest do wklejenia w instrukcje asystenta.
# Test czytelnika 0.1.27: „pracę o firmie” brzmiało niezręcznie, a zdanie nie mówiło, gdzie jest plik instrukcji.
# Zgłoszenie uczestnika 12.11.2026 (Mirek „tak”): plik procesów ma 120 do 190 KB, więc czytanie go na starcie każdej
# rozmowy kosztuje; to mapa „kto i jak”, nie źródło faktów. Agent sięga po niego tylko przy zadaniu o procesie.
ZDANIE_DLA_AGENTOW = ("Gdy zadanie dotyczy procesu w firmie, przeczytaj {plik}. "
                      "To mapa, kto co robi, a fakty bierz z dokumentów firmy.")
# Opinia klientki 25.11.2026 (Czujka 0.1.37, „czujka opinia”): ta linia ma stać w liście punktowanej po mapie, a cały
# wynik ma być krótszy, bo ludzie mają agentów po to, żeby nie czytać ścian tekstu. Od 0.1.39 krótsze ostatnie zdanie.
LINIA_DLA_AGENTOW = ("Daj wyniki swoim agentom: wklej do pliku z instrukcjami asystenta w głównym folderze firmy "
                     "(CLAUDE.md w Claude Code, AGENTS.md w Codexie) tekst „{zdanie}” "
                     "Zatwierdzone opisy procesów przenieś do dokumentów firmy.")
# Punkt listy po mapie: automat, zdanie dla agentów i przypomnienie o powrocie stoją pod zdaniem po co jako lista.
PUNKT_LISTY = "- "
PLIKI_INSTRUKCJI = ("CLAUDE.md", "AGENTS.md", "CLAUDE.local.md", ".claude/CLAUDE.md", ".codex/AGENTS.md")
KLUCZ_DLA_AGENTOW = "zdanie_dla_agentow"
KLUCZ_AUTOMATOW_FIRMY = "automat_juz_jest"
# Słowa automatu w linii (bez polskich znaków); „automatyzacja” to plan, nie działający automat.
AUTOMAT_W_LINII_RE = re.compile(r"(?<![a-z])(automat(?!yzac|yzow|yzuj)|cron|harmonogram|workflow|skrypt|launchd|schedul"
                                r"|sam wysyla|sama wysyla|samo wysyla|wysyla sam)")
PLIK_AUTOMATU_RE = re.compile(r"(^|/)(skills/|\.github/workflows/|launchd/|cron)")
KLUCZ_PROPOZYCJI, KLUCZ_OSTATNICH_OPCJI = "propozycje", "ostatnie_opcje"
# Pokazane propozycje sprzed ostatniej listy w rozmowie (0.1.28): z nich mapa liczy tę samą listę co rozmowa.
KLUCZ_PROPOZYCJI_PRZED = "propozycje_przed_lista"
PROPOZYCJE_AUTOMATY, PROPOZYCJE_PYTANIA, PROPOZYCJE_WYBRANE = "automaty", "pytania", "wybrane_automaty"


# Krótki tekst kroku -----------------------------------------------------------------------------------------

MAKS_ZNAKOW_KROKU = 120


def _krotki_tekst(wartosc, limit: int = MAKS_ZNAKOW_KROKU) -> str:
    tekst = re.sub(r"\s+", " ", str(wartosc or "")).strip()[:limit]
    return tekst if tekst and bramka_odpowiedzi(tekst) else ""
INSTRUKCJE_FIRMY = ("CLAUDE.md", "AGENTS.md", "README.md", ".claude/CLAUDE.md", ".codex/AGENTS.md")


# Migawka przeglądu ------------------------------------------------------------------------------------------

# Tryb przyrostowy (koszt i czas, ocena ręczna 13.10.2026: pełne śledztwo zespołem w Claude Code trwało 12 minut).
# Pełne śledztwo jest przy pierwszej mapie i na wyraźne „Szukaj dalej”; kolejne odświeżenia sprawdzają tylko pliki
# zmienione od ostatniej mapy, a wcześniejsze wyniki obszarów zostają w `obszary.json`.
PLIK_MIGAWKI = "pliki_mapy.json"


def zostalo_do_przegladu(mapa: dict) -> int:
    """Pliki do przejrzenia przy „Szukaj dalej”: zero, gdy przegląd objął wszystkie pliki, które były w folderze na
    jego starcie; pliki dopisane w trakcie przegląda następne odświeżenie mapy (0.1.24)."""
    if mapa.get("folder_przejrzany"):
        return 0
    return int(mapa.get("nieprzejrzane_pliki") or 0)


# Wielka litera, ścieżki w tekście i grafiki ----------------------------------------------------------------

GRAFIKI_POZIOMU = ((100, "czujka-prog-100.webp"), (75, "czujka-prog-75.webp"), (50, "czujka-prog-50.webp"),
                   (25, "czujka-prog-25.webp"), (0, "czujka-start.webp"))
# Ścieżka pliku, wskazanie linii albo nazwa pliku z rozszerzeniem: na stronie mapy nigdy.
SCIEZKA_W_TEKSCIE_RE = re.compile(r"[\w.-]+/[\w./-]+|\.\w{1,5}:\d+\b|\b[\w-]+\.(md|py|sh|js|ts|json|txt|pdf|docx?|xlsx?|csv)\b",
                                  re.IGNORECASE)


def _wielka(tekst: str) -> str:
    return tekst[:1].upper() + tekst[1:]


def _bez_sciezki(tekst) -> str:
    tekst = re.sub(r"\s+", " ", str(tekst or "")).strip()
    return "" if SCIEZKA_W_TEKSCIE_RE.search(tekst) else tekst


def grafika_mapy(procent) -> str:
    """Gami i Czujka na górze mapy: scena zależy od procentu, zawsze ta sama para postaci."""
    return next(plik for prog, plik in GRAFIKI_POZIOMU if float(procent or 0) >= prog)


# Rodzaje śladów i mała litera -------------------------------------------------------------------------------

def rodzaje_sladow(p: dict) -> dict:
    """Ile śladów i jakiego rodzaju: z pola agenta obszaru albo policzone z dowodów, każdy plik raz."""
    gotowe = p.get("rodzaje_sladow")
    if isinstance(gotowe, dict) and gotowe:
        return {k: int(v) for k, v in gotowe.items() if isinstance(v, (int, float)) and v > 0}
    dowody = list(p.get("dowody") or []) + [v.get("dowod", "") for v in (p.get("opis_z_plikow") or {}).values()]
    zrodla = {str(d).rsplit(":", 1)[0] if DOWOD_PLIKU_RE.match(str(d)) else str(d) for d in dowody if d}
    r: dict[str, int] = {}
    for z in zrodla:
        maly = bez_ogonkow(z)
        if maly.startswith("rozmowa") or "odpowiedzi.md" in maly:
            klucz = "rozmowa"
        elif maly.startswith("zlacze"):
            klucz = "maile" if ("gmail" in maly or "poczt" in maly or "outlook" in maly) else \
                "dyski" if ("dysk" in maly or "drive" in maly) else "zlacza"
        else:
            klasa = cpz.klasa_pliku(z)
            nazwa = maly.rsplit("/", 1)[-1]
            if klasa == cpz.KONFIG or nazwa in ("claude.md", "agents.md") or maly.startswith("roles/") or "/roles/" in maly:
                klucz = "pliki_asystenta"
            elif klasa == cpz.AUTOMAT:
                klucz = "automaty"
            else:
                klucz = "dokumenty"
        r[klucz] = r.get(klucz, 0) + 1
    return r


def _mala(tekst: str) -> str:
    return tekst[:1].lower() + tekst[1:]


# Seria: nagłówki, kolejka i pozycja ------------------------------------------------------------------------

# Seria do 100% (decyzja Mirka 20.10.2026, „ok”, 0.1.24) ------------------------------------------------------------
# Po przejrzeniu folderu zostają procesy, których żaden plik nie opisze. Seria pyta o jeden proces naraz, zwykłymi
# słowami, z jednym zdaniem po co, najpierw o te, które najbardziej podniosą procent. Cztery odpowiedzi: robimy tak
# (jedno zdanie: kto, jak, po czym widać, że gotowe), nie prowadzimy, robi to ktoś inny (dwa pytania do przekazania,
# ten sam krok co wiadomość do osoby z zespołu), pomiń na razie. Po każdej odpowiedzi jedna linia postępu i od razu
# następne pytanie. Miejsce serii leży w `czujka/stan.json`, więc przerwana seria wraca tam, gdzie stanęła; pominięte
# i opisane częściowo wracają na koniec kolejki. Wszystko lokalnie, nic nie jest wysyłane.
KLUCZ_SERII = "seria"
# Piąta odpowiedź (zgłoszenie z Czujki 0.1.31 z 07.11.2026, `TASK#wf-c65ad204140d`): przy czterech odpowiedziach proces,
# którego firma jeszcze nie ma, ale chce go zrobić, dostawał „pomiń na razie” i z założenia wracał w kółko. Plan zostaje
# brakiem mapy (procent się nie zmienia, bo plan nie jest opisem), ale seria i następny krok o niego nie pytają.
RODZAJ_PLANOWANY = "planowany"
NAGLOWEK_PLANOWANYCH = "Procesy, które dopiero planujecie"
WSTEP_PLANOWANYCH = ("Jeszcze ich nie macie, ale chcecie je zrobić. Nie są opisane, więc nie podnoszą procentu, a seria "
                     "do 100% o nie nie pyta. Gdy któryś wprowadzicie, napisz „przywróć proces” i jego nazwę.")
NAGLOWEK_NIE_PROWADZONYCH = "Procesy, których u Was nie ma"
WSTEP_NIE_PROWADZONYCH = ("Te procesy zostały zdjęte odpowiedzią „nie prowadzimy”, więc nie liczę ich do procentu. "
                          "Sam opis w plikach firmy ich nie przywróci. Gdy zaczniecie któryś robić, napisz "
                          "„przywróć proces” i jego nazwę.")
RODZAJ_RZADKI = "rzadki"
NAGLOWEK_RZADKICH = "Sytuacje rzadkie, zapisane Twoimi słowami"
WSTEP_RZADKICH = "Zdarzają się u Was rzadko, więc Czujka nie liczy ich do procentu i więcej o nie nie pyta."
POZYCJA_CZEKANIA = "1. Do 100% brakuje {ile}: czekam na odpowiedzi zespołu."
# Bramka danych osobowych odpowiedzi w serii: oprócz adresu, telefonu, kwoty i polecenia także długi numer (konto,
# PESEL, NIP, także z kreskami i kropkami) i numer rachunku. Daty, godziny i lata obok siebie nie są numerem.
# Odpowiedź trafia do plików Czujki, więc tych danych tam nie ma.
NUMER_SERII_RE = re.compile(r"(?<!\d)\d(?:[ .\-]?\d){8,}(?!\d)|\bPL ?\d{2} ?\d{4}", re.IGNORECASE)
# Rok tylko osobno: grupa 2020 w numerze konta pisanym grupami zostaje częścią numeru (recenzja 2).
DATA_LUB_GODZINA_RE = re.compile(r"\b\d{1,2}\.\d{1,2}\.\d{4}\b|\b\d{1,2}:\d{2}\b"
                                 r"|(?<!\d[ .\-])(?<!\d)(?:19|20)\d{2}(?![ .\-]?\d)")
MAKS_OSOBY = 60


def folder_przejrzany(mapa: dict | None) -> bool:
    """Czy przegląd objął wszystkie pliki folderu (mapa z 0.1.22 i starsza nie ma pola `folder_przejrzany`)."""
    if not mapa or "nieprzejrzane_pliki" not in mapa:
        return False
    return bool(mapa.get("folder_przejrzany")) or not int(mapa.get("nieprzejrzane_pliki") or 0)


def braki_serii(mapa: dict | None) -> list[dict]:
    """Procesy z katalogu, których mapa nie zna do końca (tylko ślad albo nieznany). „Nie prowadzimy” zdjęło je już
    z mapy, więc ich tu nie ma."""
    return [p for p in (mapa or {}).get("procesy") or [] if p.get("id") and p.get("status") != ZNANY]


def bramka_serii(tekst: str) -> bool:
    """Bez adresu, telefonu, kwoty, polecenia dla asystenta i długiego numeru."""
    return (bool(tekst) and bramka_odpowiedzi(tekst)
            and not NUMER_SERII_RE.search(DATA_LUB_GODZINA_RE.sub(" ", tekst)))


def stan_serii(stan: dict) -> dict:
    s = stan.get(KLUCZ_SERII) if isinstance(stan.get(KLUCZ_SERII), dict) else {}
    return {"biezacy": s.get("biezacy") if isinstance(s.get("biezacy"), str) else None,
            "koniec_kolejki": [x for x in s.get("koniec_kolejki") or [] if isinstance(x, str)],
            "przekazane": {k: str(v)[:MAKS_OSOBY] for k, v in (s.get("przekazane") or {}).items() if isinstance(k, str)},
            # Pytanie „Czy dobrze rozumiem, że to zdarza się u Was rzadko?”, na które czeka odpowiedź (0.1.27).
            "rzadko_pytanie": ({"proces": str(s["rzadko_pytanie"].get("proces") or ""),
                                "zdanie": str(s["rzadko_pytanie"].get("zdanie") or "")[:nk.MAKS_ODPOWIEDZI]}
                               if isinstance(s.get("rzadko_pytanie"), dict) else None),
            # Proces przywrócony przez „przywróć proces”: pierwszy w kolejce, także gdy dobór braków wyzeruje bieżące
            # pytanie, aż do pierwszej odpowiedzi o nim (recenzja 10.11.2026).
            "przywrocony": s.get("przywrocony") if isinstance(s.get("przywrocony"), str) else None,
            "ostatni_zdjety": s.get("ostatni_zdjety") if isinstance(s.get("ostatni_zdjety"), str) else None,
            # Migawka ostatniego kroku serii (potwierdzenie z doboru albo odpowiedź na pytanie) do cofnięcia `--cofnij`
            # (zgłoszenie z Czujki 0.1.42, 02.12.2026: po omyłkowym potwierdzeniu mapa zawyżała procent).
            "ostatnia_odpowiedz": s.get("ostatnia_odpowiedz") if isinstance(s.get("ostatnia_odpowiedz"), dict) else None}


def kolejka_serii(mapa: dict, seria: dict, do_poprawy=()) -> list[dict]:
    """Najpierw procesy, które właściciel wskazał do poprawy na ekranie potwierdzenia doboru (0.1.25), potem te, których
    opis najbardziej podniesie procent (najmniejsza część procentu już policzona), przy równej wadze proces kluczowy na
    start, potem kolejność mapy; na końcu pominięte i opisane częściowo, w kolejności odłożenia. Proces przekazany osobie
    z zespołu czeka na jej odpowiedź poza kolejką, a proces planowany nie wraca wcale. Bieżące pytanie jest pierwsze."""
    braki = {p["id"]: p for p in braki_serii(mapa) if p["id"] not in seria["przekazane"] and not p.get("planowany")}
    kolejnosc = {p["id"]: n for n, p in enumerate(mapa.get("procesy") or [])}
    tyl = [pid for pid in dict.fromkeys(seria["koniec_kolejki"]) if pid in braki]
    poprawa = set(do_poprawy)
    swieze = sorted((p for pid, p in braki.items() if pid not in tyl),
                    key=lambda p: (p["id"] not in poprawa, p["id"] != seria.get("przywrocony"), float(p.get("udzial") or 0), not p.get("kluczowy_na_start"),
                                   kolejnosc[p["id"]]))
    kolejka = swieze + [braki[pid] for pid in tyl]
    biezacy = next((p for p in kolejka if p["id"] == seria["biezacy"]), None)
    return ([biezacy] + [p for p in kolejka if p is not biezacy]) if biezacy else kolejka


def pozycja_serii(mapa: dict, stan: dict | None) -> str:
    """Pierwsza pozycja menu po przejrzeniu folderu: seria, a gdy zostały tylko procesy przekazane osobom z zespołu,
    linia o czekaniu na ich odpowiedzi. Pusta, gdy mapa nie ma braków."""
    braki = braki_serii(mapa)
    if not braki:
        return ""
    ile = odmiana(len(braki), "procesu", "procesów", "procesów")
    s = stan_serii(stan or {})
    if not kolejka_serii(mapa, s):
        # Zostały procesy przekazane osobom z zespołu albo same plany: plany nie dają pytań, więc menu nie obiecuje serii.
        return POZYCJA_CZEKANIA.format(ile=ile) if any(p["id"] in s["przekazane"] for p in braki) else ""
    if len(braki) == 1:
        return "1. Do 100% brakuje 1 procesu: przejdźmy go teraz."
    return POZYCJA_SERII.format(ile=ile, je="je")


def linia_postepu_serii(przed, po, zostalo: int) -> str:
    """Postęp po odpowiedzi jedną linią, na przykład „74,3% → 75,6%, zostało 37.”, bez pełnej mapy."""
    slowo = "został" if zostalo == 1 else "zostały" if 2 <= zostalo % 10 <= 4 and not 12 <= zostalo % 100 <= 14 else "zostało"
    return f"{procent_pl(przed)} → {procent_pl(po)}, {slowo} {zostalo}."


def odpowiedzi_tresci(wpisy: list[dict]) -> dict[str, dict[str, str]]:
    """{proces: {pole: treść}} z odpowiedzi, które liczą się do opisu: treść do pliku dla agentów."""
    wynik: dict[str, dict[str, str]] = {}
    for w in wpisy:
        # Do pliku dla agentów tylko treść, która przechodzi bramkę serii (bez kwot i długich numerów); starsza
        # odpowiedź bez niej zostaje odsyłaczem do ODPOWIEDZI.md (recenzja 2).
        if w.get("bramka") and w["status"] in nk.ZALICZA and w.get("tresc") and bramka_serii(str(w["tresc"])):
            pole = "wlasciciel" if w["pole"] == nk.POLE_PROWADZENIE else w["pole"]
            if pole in nk.POLA:
                wynik.setdefault(w["proces"], {})[pole] = str(w["tresc"])[:nk.MAKS_ODPOWIEDZI]
    return wynik


def procesy_rzadkie(wpisy: list[dict]) -> dict[str, dict[str, str]]:
    """{proces: {slowa, kto, jak, data}} z wpisów rzadkich, które przechodzą bramkę danych."""
    wynik: dict[str, dict[str, str]] = {}
    for w in wpisy:
        if w.get("rodzaj") != RODZAJ_RZADKI or w["status"] != nk.NIE_DOTYCZY or not w.get("bramka") or not w.get("tresc"):
            continue
        # Każdy wpis rzadki jest widoczny na mapie, także po ręcznej zmianie pliku albo ostrzejszym wzorcu w nowszej
        # wersji: proces nie może zniknąć z procentu bez śladu (recenzja 0.1.27).
        if w["pole"] == nk.POLE_PROWADZENIE:
            wynik.setdefault(w["proces"], {}).update({"slowa": str(w["tresc"]), "data": str(w.get("data") or "")})
        elif w["pole"] in ("wlasciciel", "kroki"):
            wynik.setdefault(w["proces"], {})["kto" if w["pole"] == "wlasciciel" else "jak"] = str(w["tresc"])
    return {k: v for k, v in wynik.items() if v.get("slowa")}


def rzadkie_mapy(katalog: dict, wpisy: list[dict]) -> list[dict]:
    """Procesy rzadkie do pokazania na mapie, w kolejności katalogu, z nazwą czynności w zdaniu."""
    rzadkie = procesy_rzadkie(wpisy)
    wynik = [{"nazwa": p["nazwa"], "w_zdaniu": nk.co_w_zdaniu(p), **rzadkie[p["nazwa"]]}
             for p in katalog.get("procesy") or [] if p.get("nazwa") in rzadkie]
    znane = {x["nazwa"] for x in wynik}
    return wynik + [{"nazwa": n, "w_zdaniu": n, **v} for n, v in sorted(rzadkie.items()) if n not in znane]


def nie_prowadzone_mapy(katalog: dict, mapa: dict) -> list[dict]:
    """Procesy zdjęte odpowiedzią „nie prowadzimy” (bez sytuacji rzadkich), w kolejności katalogu, z nazwą czynności:
    właściciel widzi na mapie, co może przywrócić."""
    nazwy = set((mapa.get("nastepny_krok") or {}).get("nie_dotyczy") or []) - {x["nazwa"] for x in mapa.get("rzadkie") or []}
    return [{"nazwa": p["nazwa"], "w_zdaniu": nk.co_w_zdaniu(p)} for p in katalog.get("procesy") or [] if p.get("nazwa") in nazwy]


def _wersja_krotka(wersja) -> tuple:
    try:
        return tuple(int(x) for x in str(wersja).split("."))
    except ValueError:
        return ()


# Plik doboru -----------------------------------------------------------------------------------------------

# Dobór braków przed serią (0.1.25) ---------------------------------------------------------------------------
# Zgłoszenie Mirka 20.10.2026 (zadanie `TASK#cto-czujka-dobor-brakow-20261020`): po „Szukaj dalej” na Czujce 0.1.24
# (74,8%, 37 braków) seria zapytała „Jak u Was wygląda wykonywanie usługi albo produktu dla klienta?”, choć opis był
# w plikach firmy i robią to jej asystenci. Przegląd partiami przypina pliki do procesów, a nieprzypięte szły prosto
# do serii jako pytanie. Czterej agenci uruchomieni celowo na 37 braków znaleźli opis z dowodem dla 28 procesów,
# a silnik przyjął 4: `_dowod_procesu` odrzuca linię, której otoczenie nie ma słów katalogu, a firma pisze własnym
# językiem („warsztat”, „edycja”, „biurko”). Teraz przed pierwszym pytaniem serii Czujka szuka braków celowo, a opis
# bez słów katalogu pokazuje właścicielowi do potwierdzenia jedną odpowiedzią. Bez potwierdzenia taki opis nie podnosi
# procentu (zabezpieczenie z 0.1.19 przed „Wdrożenia AI u klientów: 3”).
PLIK_DOBORU = "dobor.json"
CONTRACT_DOBORU = "czujka_dobor_v1"


def _pusty_dobor() -> dict:
    return {"contract": CONTRACT_DOBORU, "sprawdzone": [], "bez_szukania": [], "w_toku": None, "procesy": {},
            "lista": [], "pokazana": [], "do_poprawy": {}, "przyjete": []}


class _BlokadaDoboru:
    """Blokada `czujka/dobor.json` na czas odczytu i zapisu (recenzja 0.1.25: dwa równoległe `dobor-zapisz` gubiły
    wynik jednego zlecenia). Plik blokady z wyłącznym utworzeniem, bez bibliotek spoza standardowej i bez fcntl,
    żeby działało też w Windows; blokada starsza niż 20 sekund jest porzucona i zdejmowana, a czekanie trwa do 30."""

    def __init__(self, folder_wyniku: Path):
        self.plik = folder_wyniku / (PLIK_DOBORU + ".lock")

    def __enter__(self):
        self.plik.parent.mkdir(parents=True, exist_ok=True)
        koniec = time.monotonic() + 30
        while True:
            try:
                os.close(os.open(self.plik, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.plik.stat().st_mtime > 20:
                        self.plik.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
                if time.monotonic() > koniec:
                    raise TimeoutError("blokada doboru")
                time.sleep(0.1)

    def __exit__(self, *exc):
        self.plik.unlink(missing_ok=True)
        return False


def wczytaj_dobor(folder_wyniku: Path | None) -> dict:
    """Stan doboru braków z `czujka/dobor.json`: procesy już sprawdzone, zlecenia w toku, wyniki i lista do potwierdzenia."""
    pusty = _pusty_dobor()
    if folder_wyniku is None:
        return pusty
    try:
        dane = json.loads((folder_wyniku / PLIK_DOBORU).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return pusty
    if not isinstance(dane, dict) or dane.get("contract") != CONTRACT_DOBORU:
        return pusty
    for klucz, domyslnie in pusty.items():
        wartosc = dane.get(klucz)
        if klucz == "w_toku":
            pusty[klucz] = wartosc if isinstance(wartosc, dict) and isinstance(wartosc.get("zlecenia"), dict) else None
        elif isinstance(wartosc, type(domyslnie)):
            pusty[klucz] = wartosc
    return pusty


def zapisz_dobor(folder_wyniku: Path, dobor: dict) -> None:
    """Zapis atomowy: przerwany zapis nie zostawia uszkodzonego pliku, po którym stan doboru i lista by przepadły."""
    folder_wyniku.mkdir(parents=True, exist_ok=True)
    tymczasowy = folder_wyniku / f".{PLIK_DOBORU}.{os.getpid()}.tmp"
    tymczasowy.write_text(json.dumps(dobor, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tymczasowy, folder_wyniku / PLIK_DOBORU)


def oznacz_do_potwierdzenia(procesy: list[dict], dobor: dict) -> None:
    """Opis z doboru, który czeka na potwierdzenie właściciela, na mapie bez zmiany procentu."""
    czeka = set(dobor["lista"])
    for p in procesy:
        r = dobor["procesy"].get(p.get("id")) or {}
        p.pop("do_potwierdzenia", None)
        if p.get("id") in czeka and p.get("status") != ZNANY and r.get("stan") == "do_potwierdzenia":
            p["do_potwierdzenia"] = {"zdanie": r.get("zdanie", ""),
                                     "dowody": [v["dowod"] for v in (r.get("pola") or {}).values()][:MAKS_DOWODOW]}


def _lista(tekst: str | None) -> list[str]:
    return [t.strip() for t in re.split(r"[,;\n]", tekst or "") if t.strip()]


# Zdanie o liście i wzorce przy procesie --------------------------------------------------------------------

# Funkcje przypięte do pliku wejściowego: testy i bramki wydania czytają albo podmieniają ich tekst właśnie
# w czujka_klient.py (zdanie o liście, wzorce przy procesie, pomocnik instalatora i sprawdzanie wersji w `start`).

def zdanie_listy(wszystkie: int) -> str:
    return (f"Czujka ma listę {wszystkie} rzeczy, które robi prawie każda firma, na przykład {PRZYKLADY_LISTY}. "
            "Listę ułożyło AI Biznes Lab i co tydzień ją rozwija.")


def _wzorce_przy_procesie(p: dict, wzorce: dict | None) -> list[dict]:
    """Wzorce procesu opisanego do końca, najpierw te, dla których ten proces jest pierwszy, potem prostsze."""
    if not wzorce or p.get("status") != ZNANY or not p.get("id"):
        return []
    pasujace = [w for w in wzorce.get("wzorce") or [] if isinstance(w, dict) and p["id"] in (w.get("procesy") or [])
                and str(w.get("nazwa") or "").strip() and str(w.get("co_robi") or "").strip()]
    pasujace.sort(key=lambda w: (w["procesy"].index(p["id"]) > 0, KOLEJNOSC_TRUDNOSCI.get(w.get("trudnosc"), 9),
                                 str(w.get("id"))))
    return pasujace
