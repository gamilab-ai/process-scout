#!/usr/bin/env python3
"""Czujka firmy: przegląd dużego folderu i dowód procesu z plików oraz konfiguracji asystenta.

Naprawa trafności (Mirek 12.10.2026, test 0.1.6 na folderze z ponad 5000 plików: „0% i nie znajduje
rzeczy”, „Czujka ma sprawdzać, wąchać, znajdować, analizować, a nie pytać o rzeczy, które są jasne”).
Przyczyny w 0.1.6: przegląd brał pierwsze 5000 plików w kolejności alfabetu (folder z opisami firmy
nie był w ogóle czytany), pomijał konfigurację asystenta, ścieżki z datą w nazwie chował jako
„dane kontaktowe”, proces był znany tylko z pliku nazwanego procesem z etykietami właściciela,
wejścia i wyjścia, a dowód wybierał pierwszą linię ze słowem z nazwy procesu, bez intencji.

Ten moduł daje silnikowi (`czujka_klient.py`):
1. Rodzaj pliku i kolejność czytania: najpierw konfiguracja asystenta i dokumenty opisowe (reguły,
   skille, runbooki, instrukcje, README, docs), na końcu rejestry, dzienniki i dane.
2. Bezpieczny odczyt konfiguracji asystenta: `.claude/` (rules, skills, agents, commands), `.codex/`,
   `.github/workflows/`, a z plików ustawień i złączy wyłącznie nazwy hooków i serwerów, bez wartości.
3. Sygnały opisu procesu w sekcji dokumentu: kto (osoba, rola, asystent albo automat), jak (kroki,
   narzędzie, automat), po czym widać, że gotowe, oraz od czego się zaczyna.
4. Sprawdzenie wyników przeszukania po obszarach od zespołu agentów: dowód plik:linia musi istnieć
   w folderze, nie może wskazywać pliku z sekretami ani linii wyglądającej na polecenie.
5. Łańcuchy powiązań procesów do rysowania mapy.

Wszystko tylko do odczytu, bez sieci.
"""
from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath

CONTRACT_OBSZAROW = "czujka_obszary_v1"

KONFIG, OPIS, AUTOMAT, INNY, REJESTR, DANE = "konfiguracja asystenta", "opis", "automat", "inny", "rejestr", "dane"
PRIORYTET = {KONFIG: 0, OPIS: 1, AUTOMAT: 2, INNY: 3, REJESTR: 4, DANE: 5}
# Rodzaje, z których Czujka bierze opis procesu (kto, jak, po czym widać). Rejestr i dane dają tylko ślad.
OPISOWE = {KONFIG, OPIS, AUTOMAT, INNY}

# Ukryte katalogi czytane wyłącznie w tych podkatalogach. Reszta ukrytych zostaje pominięta.
# `.master/` nie otwiera żadnych podkatalogów i dopuszcza wyłącznie dokumentacyjne pliki z białej listy niżej.
UKRYTE_DOZWOLONE = {
    ".claude": {"rules", "skills", "agents", "commands"},
    ".codex": {"agents", "prompts", "skills"},
    ".github": {"workflows"},
    ".master": set(),
}
# Biała lista bezpiecznych plików dokumentacyjnych w ukrytym katalogu (tylko odczyt; stan, tokeny i .env zablokowane).
UKRYTE_PLIKI_DOZWOLONE = {
    ".master": {"paszport_firmy_ai.md", "diagnoza_firmy_ai.md"},
}
# Pliki ustawień i złączy: z nich wyłącznie nazwy hooków i nazwy serwerów złączy, bez żadnej wartości.
TYLKO_NAZWY = {"settings.json", "settings.local.json", "hooks.json", ".mcp.json", "config.toml"}
# Skrypty i zadania cykliczne: czytamy tylko nazwę pliku, nigdy treść.
ROZSZERZENIA_NAZW = {".py", ".sh", ".js", ".mjs", ".ts", ".plist"}

REJESTR_RE = re.compile(
    r"(changelog|archiw|archive|inbox|(^|/)te?mp(/|_|$)|(^|/)logs?(/|$)|\.log$|rejestr|dziennik|histori|history|snapshot"
    r"|raport|report|backup|eksport|export|transkryp|roadmap|research|consumed|(^|/)decyzje|draft|szkic"
    r"|(^|/)opinie/|(^|/)feedback/|werdykt|notatk|(^|/)outputs?/|(^|/)evidence/|(^|/)dowody/|(^|/)do[_ ]oceny/"
    # Plan, strategia i specyfikacja mówią, co ma powstać, nie jak praca idzie dziś.
    r"|(^|[/_ -])(plan|strategia|spec)([/_ .-]|$)"
    # Materiały szkoleniowe i prompty dla uczestników opisują cudze firmy, nie procesy tej firmy. Od katalogu 1.4.0
    # także angielskie „materials”, szablony metapromptów i poradniki „dla firmy” (złoty test 13.10.2026: materiały
    # kursu i poradnik dla firm usługowych dawały opis obserwacji konkurencji i automatyzacji).
    r"|(^|/)(prompty[^/]*|warsztat[^/]*|lekcj[^/]*|materialy[^/]*|materials?)/|metaprompt|(^|/|_|-)dla[_ -]firm|code[_ -]?review|checkpoint)")
# Dokument, którego nazwa mówi, że to opis procesu: przy wyborze dowodu ma pierwszeństwo przed innymi opisami.
PROCEDURA_RE = re.compile(r"(proces|process|runbook|procedur|checklist|instrukcj|playbook|(^|/)sop|jak[-_ ])")
# Archiwa, kopie robocze i skrzynki: nawet konfiguracja asystenta w nich nie jest aktywnym opisem pracy.
ARCHIWUM_RE = re.compile(r"(archiw|archive|(^|/)te?mp(/|_|$)|consumed|backup|(^|/)inbox|kopie robocze|worktree"
                         r"|(^|/)releases?/|(^|/)v?\d+\.\d+\.\d+(/|$)|private|prywatn)")
OPIS_RE = re.compile(
    r"(readme|(^|/)docs?/|(^|/)rules?/|(^|/)roles?/|runbook|procedur|proces|checklist|instrukcj|playbook|poradnik"
    r"|handbook|(^|/)sop|guide|faq|regulamin|polityk|zasady|standard|how-?to|(^|/)jak[-_ ]"
    r"|paszport_firmy_ai|diagnoza_firmy_ai)")
KONFIG_RE = re.compile(r"(^|/)(\.claude|\.codex|\.github)/|(^|/)skill\.md$|(^|/)skills/|(^|/)agents/[^/]+\.md$")
INDEKSY = {"claude.md", "agents.md", "readme.md", "readme.txt", "readme"}
NAGLOWEK_REJESTRU_RE = re.compile(r"^#+\s*.*(rejestr|dziennik|changelog|histori|log zmian|archiwum)")

# Sygnały w sekcji dokumentu, dopasowanie bez polskich znaków i bez wielkości liter.
KTO_RE = re.compile(
    r"(wlasciciel|\bowner\b|odpowiad|\bprowadz[aie]|wykonawc|wykonuje|obslugu|zajmuje sie|automat|system sam"
    r"|\bsam[ao]? (wystawia|wysyla|tworzy|nadaje)|asystent|\bagen(t|ci|ta)\b|\bskill|\bbot\b|@[a-z][a-z0-9_-]{1,20}\b"
    r"|ksiegow|biuro rachunkowe|handlowi|sprzedawc|\bmanager|koordynator|\bdzial\b|\brola\b|\broli\b|\bbiurko\b"
    # Jednoosobowa firma pisze o sobie („robię ją sama”), a zespół imieniem i czynnością („Ola sprawdza”).
    r"|\bsama?\b|\bja\b|\b[a-z]{3,14} (sprawdza|zatwierdza|pakuje|przygotowuje|prowadzi|odpowiada|wystawia|wysyla|publikuje"
    r"|planuje|zaklada|umawia|czyta|pilnuje|nadaje|zbiera|liczy|wdraza|obsluguje|zaprasza)\b)")
JAK_RE = re.compile(
    r"(^\s*\d+[.)]\s+\S|\bkrok(i|u|ow)?\b|procedur|runbook|\bprzebieg\b|instrukcj|workflow|skrypt|\.py\b|\.sh\b"
    r"|integracj|\bapi\b|pipeline|automatyczn|\bwystawia\b|\bwysyla\b|\bnadaje\b|\btworzy\b|\bodpowiada na\b"
    r"|\bprzez (system|program|narzedzi|formularz|panel|koszyk|crm|api|skrzynk)|\bw (systemie|programie|narzedziu|panelu|crm)\b"
    r"|\bszablon|\bkolejk)")
WYNIK_RE = re.compile(
    r"(\bwynik|\brezultat|\bgotow[ea]\b|potwierdzeni|\bdowod|\bstatus\b|\btrafia do\b|\bdostaje\b|\botrzymuje\b"
    r"|\bzapisan|\bwyslan|\bwystawion|\bzamkniet|\bzakonczon|po czym widac|konczy sie|\bodczyt|readback|\bpass\b"
    r"|dostarczon|numer dokumentu|\bpotwierdz)")
WEJSCIE_RE = re.compile(
    r"(\bpo (zakupie|oplaceniu|platnosci|zapisie|zgloszeniu|zamowieniu|potwierdzon)|\bgdy\b|\bkiedy\b"
    r"|\bprzy (kazd|zakup|zapis|zgloszen)|wyzwalacz|trigger|codziennie|co tydzien|co miesiac|\bwejscie)")
AUTOMAT_RE = re.compile(r"(automat|system sam|skrypt|workflow|\bcron|launchd|pipeline|\.py\b|\.sh\b|\bhook)")
ASYSTENT_RE = re.compile(r"(asystent|\bagen(t|ci|ta)\b|\bskill|\bbot\b|@[a-z][a-z0-9_-]{1,20}\b)")
SYGNALY = {"kto": KTO_RE, "jak": JAK_RE, "wynik": WYNIK_RE, "wejscie": WEJSCIE_RE}
# Pole opisu procesu w katalogu, które daje sygnał.
POLE_SYGNALU = {"kto": "wlasciciel", "jak": "kroki", "wynik": "wyjscie", "wejscie": "wejscie"}
OKNO = 15
MAKS_TRAFIEN_NA_PLIK = 20

# Słowa z kontekstu, które wykluczają proces mimo dopasowania słów nazwy. Liczą się w linii, w nagłówku
# sekcji tej linii oraz w głowie pliku (nazwa, pierwszy nagłówek i pierwsze zdanie). Przykład z próby
# Mirka 12.10.2026: rejestr kosztowych faktur nie jest dowodem wystawiania faktur klientom.
WYKLUCZENIA = {
    "fin_fakturowanie": ("koszt", "dostawc", "zobowiazan", "faktury zakupow"),
    "fin_koszty": ("faktury klient", "faktur klient", "faktura dla klient", "faktury dla klient", "faktury sprzedaz",
                   "fakturowanie klient", "wystawianie faktur"),
    "obs_onboarding": ("pracownik", "nowej osoby w zespole", "nowa osoba w zespole"),
    "hr_onboarding": ("onboarding klient", "nowego klienta", "nowy klient"),
    "obs_dostepy": ("dostepy zespolu", "konta zespolu", "pracownik"),
    "ops_konta_zespolu": ("dostep klient", "dostepy klient", "dostep do kursu"),
    "spr_zamkniecie": ("nadaje dostep", "nadanie dostepu", "nadawanie dostepu", "dostep po", "dostepu po", "dostep nadaj"),
}

# Typowe powiązania procesów z katalogu (z → do). Mapa pokazuje je wyłącznie z dowodem: oba procesy
# w tej samej sekcji dokumentu opisowego albo w wyniku przeszukania obszaru z dowodem plik:linia.
POWIAZANIA_TYPOWE = (
    ("mkt_tresci", "mkt_zapisy"), ("mkt_zapisy", "obs_wypisy"), ("mkt_zapisy", "spr_kwalifikacja"),
    ("spr_kwalifikacja", "spr_oferta"), ("spr_oferta", "spr_zamkniecie"), ("spr_cennik", "spr_zamkniecie"),
    ("spr_zamkniecie", "fin_fakturowanie"), ("spr_zamkniecie", "obs_dostepy"), ("spr_zamkniecie", "spr_przekazanie"),
    ("spr_zamkniecie", "spr_odnowienia"), ("fin_fakturowanie", "fin_ksef"), ("fin_fakturowanie", "fin_windykacja"),
    ("fin_fakturowanie", "fin_podatki"), ("fin_koszty", "fin_podatki"), ("fin_fakturowanie", "fin_liczby"),
    ("obs_dostepy", "obs_onboarding"), ("spr_przekazanie", "obs_onboarding"), ("obs_onboarding", "obs_zgloszenia"),
    ("obs_zgloszenia", "obs_reklamacje"), ("obs_zgloszenia", "obs_satysfakcja"), ("obs_satysfakcja", "mkt_opinie"),
    ("obs_reklamacje", "fin_fakturowanie"), ("hr_onboarding", "ops_konta_zespolu"), ("hr_offboarding", "ops_konta_zespolu"),
    ("prd_planowanie", "prd_realizacja"), ("ops_rytm", "prd_planowanie"), ("pra_rodo", "obs_wypisy"),
)
ODLEGLOSC_POWIAZANIA = 12
MAKS_POWIAZAN = 24

# Obszary przeszukania zespołem agentów (decyzja Mirka 12.10.2026): każdy agent tylko czyta i dostaje
# jeden obszar. Ostatni obszar szuka w konfiguracji asystenta i automatach, które dowodzą procesów innych obszarów.
OBSZARY_PRZESZUKANIA = (
    {"id": "sprzedaz", "nazwa": "Sprzedaż i płatności", "obszary_katalogu": ("sprzedaz",),
     "gdzie": "oferty, cenniki, koszyk i płatności, zamówienia, umowy, odnowienia"},
    {"id": "marketing", "nazwa": "Marketing i komunikacja", "obszary_katalogu": ("marketing",),
     "gdzie": "treści, posty, newsletter, zapisy i zgody, kampanie, opinie klientów"},
    {"id": "obsluga", "nazwa": "Obsługa klienta i dostawa", "obszary_katalogu": ("obsluga", "produkt"),
     "gdzie": "zgłoszenia i pytania klientów, dostępy, wdrożenie klienta, reklamacje, realizacja usługi"},
    {"id": "finanse", "nazwa": "Finanse, prawo i dane", "obszary_katalogu": ("finanse", "prawo"),
     "gdzie": "faktury dla klientów i kosztowe osobno, KSeF, podatki, liczby firmy, regulaminy, ochrona danych"},
    {"id": "zespol", "nazwa": "Zespół i zarządzanie", "obszary_katalogu": ("hr", "operacje"),
     "gdzie": "decyzje, rytm pracy, wiedza firmy, kopie zapasowe, konta zespołu, współpracownicy"},
    {"id": "automaty", "nazwa": "Konfiguracja asystenta i automaty", "obszary_katalogu": (),
     "gdzie": "CLAUDE.md, AGENTS.md, skille, reguły, agenci, polecenia, nazwy hooków, nazwy złączy, "
              "zadania cykliczne, workflow i skrypty z nazwami procesów"},
)
LIMIT_PLIKOW_OBSZARU = 400
LIMIT_MINUT_OBSZARU = 8

DOWOD_RE = re.compile(r"^(?P<plik>[^\n:]{1,400}):(?P<linia>\d{1,7})$")
WYKONAWCY = {"człowiek", "asystent", "automat"}
MAKS_TEKSTU = 200


_POLSKIE = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")


def bez_ogonkow(tekst: str) -> str:
    # Szybka droga (runda 8 oceny: mapa dużego folderu trwała do dwóch minut): polskie litery zamieniamy
    # tabelą, a rozkład Unicode liczymy tylko dla tekstu z innymi znakami spoza ASCII. Wynik jak dotąd.
    tekst = tekst.translate(_POLSKIE)
    if tekst.isascii():
        return tekst.lower()
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", tekst) if not unicodedata.combining(c)).lower()


# Rodzaj pliku i kolejność ------------------------------------------------------------------------

def wlasny_plik_czujki(nazwa: str) -> bool:
    """Pliki i katalogi samej Czujki (skill, katalog tropów, kopie testowe) opisują wszystkie procesy naraz,
    więc nie są dowodem żadnego procesu firmy."""
    return nazwa.lower().startswith("czujka")


def katalog_dozwolony(czesci: tuple[str, ...]) -> bool:
    """Ścieżka katalogu względem folderu firmy. Ukryte katalogi tylko z listy i tylko we wskazanych
    podkatalogach; ukryty katalog wewnątrz dozwolonego jest pomijany."""
    if czesci and wlasny_plik_czujki(czesci[-1]):
        return False
    for i, czesc in enumerate(czesci):
        if not czesc.startswith("."):
            continue
        if czesc not in UKRYTE_DOZWOLONE or any(c.startswith(".") for c in czesci[i + 1:]):
            return False
        nastepny = czesci[i + 1] if i + 1 < len(czesci) else None
        return nastepny is None or nastepny in UKRYTE_DOZWOLONE[czesc]
    return True


def plik_w_ukrytym_dozwolony(czesci: tuple[str, ...]) -> bool:
    """Plik w dozwolonym ukrytym katalogu: w samym `.claude/` i `.codex/` tylko pliki ustawień (same nazwy)
    i AGENTS.md, w `.master/` wyłącznie bezpieczne pliki dokumentacyjne z `UKRYTE_PLIKI_DOZWOLONE`
    (bez stanu, tokenów i podkatalogów), w dozwolonych podkatalogach reszty wszystko tekstowe."""
    if wlasny_plik_czujki(czesci[-1]):
        return False
    idx = next((i for i, c in enumerate(czesci[:-1]) if c.startswith(".")), None)
    if idx is None:
        return True
    if not katalog_dozwolony(czesci[:-1]):
        return False
    ukryty = czesci[idx]
    if ukryty in UKRYTE_PLIKI_DOZWOLONE:
        return len(czesci) - idx == 2 and czesci[-1].lower() in UKRYTE_PLIKI_DOZWOLONE[ukryty]
    if len(czesci) - idx == 2:  # plik bezpośrednio w `.claude/`, `.codex/`, `.github/`
        return czesci[-1] in TYLKO_NAZWY or czesci[-1].lower() == "agents.md"
    return True


def klasa_pliku(rel: str) -> str:
    sciezka = bez_ogonkow(rel.replace("\\", "/"))
    nazwa = sciezka.rsplit("/", 1)[-1]
    suffix = PurePosixPath(nazwa).suffix
    if ARCHIWUM_RE.search(sciezka):
        return REJESTR
    if suffix in ROZSZERZENIA_NAZW or "/.github/workflows/" in "/" + sciezka:
        # Skrypty i workflow to automaty: dowodzą, że coś dzieje się samo, ale opis pracy jest zwykle w dokumentach.
        return AUTOMAT
    if KONFIG_RE.search(sciezka):
        return KONFIG
    if REJESTR_RE.search(sciezka):
        return REJESTR
    if suffix in {".json", ".csv", ".yaml", ".yml", ".toml"}:
        return DANE
    if nazwa in INDEKSY or OPIS_RE.search(sciezka):
        return OPIS
    return INNY


def jest_indeksem(rel: str) -> bool:
    return bez_ogonkow(rel).rsplit("/", 1)[-1] in INDEKSY and rel.count("/") <= 2


ODWOLANIE_RE = re.compile(r"`([A-Za-z0-9_./ -]{3,160}/?)`|\]\(([^)\s]{3,160})\)")


def odwolania(tekst: str) -> list[str]:
    """Ścieżki, które indeks (CLAUDE.md, AGENTS.md, README) wskazuje jako źródła: czytamy je wcześniej."""
    wynik = []
    for m in ODWOLANIE_RE.finditer(tekst):
        s = (m.group(1) or m.group(2) or "").strip().lstrip("./")
        if "/" in s and not s.startswith(("http", "#", "~", "/")) and ".." not in s:
            wynik.append(s.rstrip("/"))
    return wynik


def klucz_kolejnosci(rel: str, klasa: str, wskazane: tuple[str, ...], zrodla: tuple[str, ...] = ()) -> tuple:
    priorytet = PRIORYTET[klasa]
    if klasa in (INNY, DANE, OPIS) and wskazane and any(rel == w or rel.startswith(w + "/") for w in wskazane):
        priorytet = min(priorytet, PRIORYTET[OPIS]) - 0.5
    # Źródła prawdy z instrukcji firmy (krok 0 śledztwa) czytamy przed resztą opisów.
    if klasa in (INNY, OPIS) and zrodla and any(rel.startswith(z + "/") for z in zrodla):
        priorytet = min(priorytet, PRIORYTET[OPIS]) - 0.75
    return (priorytet, rel.count("/"), rel)


def linie_tylko_nazw(rel: str, tekst: str) -> tuple[list[str], list[str]]:
    """Plik ustawień albo złączy: zostają wyłącznie nazwy skryptów hooków i nazwy serwerów złączy,
    na tych samych numerach linii; każda inna linia jest pusta. Zwraca (linie, nazwy serwerów)."""
    nazwa = rel.rsplit("/", 1)[-1]
    linie, serwery = [], []
    w_serwerach = False
    for linia in tekst.splitlines():
        wynik = ""
        if '"mcpServers"' in linia or '"mcp_servers"' in linia:
            w_serwerach = True
        m_toml = re.match(r"^\s*\[mcp_servers\.([A-Za-z0-9_.-]{1,60})\]", linia)
        m_json = re.match(r'^\s{2,8}"([A-Za-z0-9_.-]{1,60})"\s*:\s*\{', linia) if (w_serwerach or nazwa == ".mcp.json") else None
        if m_toml or m_json:
            s = (m_toml or m_json).group(1)
            if s not in ("mcpServers", "mcp_servers"):
                serwery.append(s)
                wynik = f"zlacze {bez_ogonkow(s)}"
        elif '"command"' in linia:
            skrypty = re.findall(r"([A-Za-z0-9_.-]{2,80})\.(?:py|sh|js|mjs|ts)\b", linia)
            if skrypty:
                wynik = "hook " + " ".join(bez_ogonkow(s).replace("_", " ").replace("-", " ") for s in skrypty)
        linie.append(wynik)
    return linie, serwery


def linia_nazwy(rel: str) -> str:
    """Skrypt albo zadanie cykliczne: do dopasowania liczy się sama nazwa pliku i jego katalogu."""
    p = PurePosixPath(rel)
    slowa = f"{p.parent.name} {p.stem}"
    return "automat " + bez_ogonkow(re.sub(r"[_.\-]+", " ", slowa)).strip()


def nazwa_skryptu_pomijana(rel: str) -> bool:
    nazwa = PurePosixPath(rel).name.lower()
    return nazwa.startswith(("test_", "__init__", "conftest", "setup.")) or ".test." in nazwa or ".spec." in nazwa


def sekcje(linie: list[str]) -> list[int]:
    """Numer linii (od 1) nagłówka sekcji dla każdej linii; 0 gdy przed pierwszym nagłówkiem."""
    wynik, biezacy = [], 0
    for nr, linia in enumerate(linie, start=1):
        if linia.lstrip().startswith("#"):
            biezacy = nr
        wynik.append(biezacy)
    return wynik


def glowa_pliku(rel: str, linie: list[str]) -> str:
    """Nazwa pliku, pierwszy nagłówek i pierwsze zdanie pierwszego akapitu: intencja całego pliku."""
    naglowek = next((l for l in linie if l.lstrip().startswith("#")), "")
    akapit = next((l for l in linie if l.strip() and not l.lstrip().startswith(("#", "|", "-", "*", ">", "```", "---"))), "")
    zdanie = re.split(r"(?<=[.!?])\s", akapit.strip(), maxsplit=1)[0]
    return " ".join((bez_ogonkow(PurePosixPath(rel).stem.replace("_", " ").replace("-", " ")), naglowek, zdanie))


def wykluczony(pid: str, tekst: str) -> bool:
    return any(w in tekst for w in WYKLUCZENIA.get(pid, ()))


MAKS_LINII_DOKUMENTU_O_PROCESIE = 150


def sygnaly_w_oknie(linie: list[str], nr: int, sek: list[int], *, caly_dokument: bool = False,
                    tylko_linia: bool = False) -> dict[str, int]:
    """Sygnały opisu procesu w sekcji linii `nr` (od 1), najwyżej OKNO linii w każdą stronę.
    `caly_dokument`: krótki dokument o tym procesie jest jednym oknem. `tylko_linia`: wzmianka w dokumencie
    o czymś innym liczy się tylko swoją linią. Zwraca pole sygnału → numer linii najbliższej linii procesu."""
    # Pusta notatka (Obsidian tworzy ją z niewyjaśnionego linku) nie ma linii ani sekcji: brak sygnałów.
    # Do 0.1.19 pełny przegląd sejfu z 4,5 tys. plików padał tu na IndexError (zgłoszenie 18.10.2026).
    if not 0 < nr <= min(len(linie), len(sek)):
        return {}
    start_sekcji = sek[nr - 1]
    if caly_dokument and len(linie) <= MAKS_LINII_DOKUMENTU_O_PROCESIE:
        od, do = 1, len(linie)
    elif tylko_linia:
        od = do = nr
    else:
        od = max(start_sekcji or 1, nr - OKNO)
        do = min(len(linie), nr + OKNO)
        # Koniec sekcji: następny nagłówek przerywa okno.
        for i in range(nr + 1, do + 1):
            if sek[i - 1] != start_sekcji:
                do = i - 1
                break
    wynik: dict[str, int] = {}
    kolejnosc = sorted(range(od, do + 1), key=lambda i: abs(i - nr))
    for klucz, wzor in SYGNALY.items():
        for i in kolejnosc:
            if linie[i - 1] and wzor.search(linie[i - 1]):
                wynik[klucz] = i
                break
    return wynik


def wykonawca(tekst: str, klasa: str) -> str:
    if klasa == AUTOMAT or AUTOMAT_RE.search(tekst):
        return "automat"
    if klasa == KONFIG or ASYSTENT_RE.search(tekst):
        return "asystent"
    return "człowiek"


# Wyniki przeszukania po obszarach ---------------------------------------------------------------

def bezpieczna_rel(rel: str) -> PurePosixPath | None:
    rel = str(rel or "").strip().replace("\\", "/")
    if not rel or rel.startswith(("/", "~")) or re.match(r"^[A-Za-z]:", rel):
        return None
    p = PurePosixPath(rel)
    if any(c in ("..", "") for c in p.parts):
        return None
    return p


def wczytaj_obszary(sciezka: Path) -> dict:
    try:
        dane = json.loads(Path(sciezka).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dane if isinstance(dane, dict) and dane.get("contract") == CONTRACT_OBSZAROW else {}


def opis_obszarow(katalog: dict) -> list[dict]:
    """Obszary przeszukania z procesami katalogu, do zlecenia zespołowi agentów."""
    procesy = katalog.get("procesy") or []
    wynik = []
    for o in OBSZARY_PRZESZUKANIA:
        lista = [{"id": p["id"], "nazwa": p["nazwa"], "w_zdaniu": p.get("w_zdaniu", "")}
                 for p in procesy if p["obszar"] in o["obszary_katalogu"]]
        if not o["obszary_katalogu"]:
            lista = [{"id": p["id"], "nazwa": p["nazwa"], "w_zdaniu": p.get("w_zdaniu", "")} for p in procesy]
        wynik.append({"id": o["id"], "nazwa": o["nazwa"], "gdzie_szukac": o["gdzie"], "procesy": lista,
                      "limit_plikow": LIMIT_PLIKOW_OBSZARU, "limit_minut": LIMIT_MINUT_OBSZARU})
    return wynik


# Rysowanie powiązań ------------------------------------------------------------------------------

def lancuchy(powiazania: list[dict], maks: int = 8, dlugosc: int = 6) -> list[list[str]]:
    """Łańcuchy procesów z krawędzi (z → do): od procesów bez wejścia, każdą krawędź rysujemy raz.
    Krawędź spoza łańcuchów zostaje osobną parą."""
    nast: dict[str, list[str]] = {}
    wchodzace: set[str] = set()
    for p in powiazania:
        nast.setdefault(p["z"], []).append(p["do"])
        wchodzace.add(p["do"])
    uzyte: set[tuple[str, str]] = set()
    wynik: list[list[str]] = []
    starty = [z for z in nast if z not in wchodzace] + [z for z in nast if z in wchodzace]
    for start in starty:
        while len(wynik) < maks:
            droga, biezacy = [start], start
            while len(droga) < dlugosc:
                kolejny = next((d for d in nast.get(biezacy, []) if (biezacy, d) not in uzyte and d not in droga), None)
                if kolejny is None:
                    break
                uzyte.add((biezacy, kolejny))
                droga.append(kolejny)
                biezacy = kolejny
            if len(droga) < 2:
                break
            wynik.append(droga)
    return wynik


# Mapa źródeł prawdy (decyzja lidera sesji 13.10.2026 po teście Mirka: „Czujka powinna szybko przy analizie
# zobaczyć, gdzie są dane (u nas numer 1 miejscem aktualnych danych jest MEMORY) … powinna zacząć tam, gdzie są
# najaktualniejsze dane”). Krok 0 śledztwa: z instrukcji asystenta i indeksów Czujka ustala, gdzie firma trzyma
# aktualną wiedzę, i tam zaczyna. Wszystko po treści linii, bez zakładania nazw folderów.

SLOWA_WIEDZY_RE = re.compile(
    r"pamiec[a-z]* firmy|baz[a-z]* wiedzy|zrodl[a-z]* prawdy|\bssot\b|memory|wiedz[a-z]* firmy|knowledge|"
    r"indeks[a-z]* (?:pamieci|wiedzy)|_index\.md|\bindex\.md")
NAJPIERW_RE = re.compile(r"najpierw|numer 1|nr 1|\bfirst\b|zawsze zaczyn|jedyne zrodlo")
WYSZUKIWANIE_RE = re.compile(r"wyszuk|szuka|search|odczyt|read[ -]?only|lookup|\bquery\b|\bfind\b")
ZAPIS_RE = re.compile(r"write|zapis|wysyl|wyslij|send|ingest|delete|usun|update|upload|apply|deploy|publish|"
                      r"\bput\b|reset|rotat|merge|sync|import|create|\brm\b")
KOMENDA_RE = re.compile(r"`((?:python3?|py -3|node|bash|sh)\s+\"?([A-Za-z0-9_./-]+\.(?:py|js|mjs|sh))\"?[^`]{0,120})`")
OGOLNE_KATALOGI = {"docs", "doc", "scripts", "script", "cloud", "ops", "src", "lib", "bin", "tools", "narzedzia",
                   "backend", "contracts", "core", "references"}
ZLACZA_WIEDZY = (("notion", "Notion"), ("google_drive", "Dysk Google"), ("gdrive", "Dysk Google"),
                 ("drive", "Dysk Google"), ("dysk", "Dysk Google"), ("confluence", "Confluence"),
                 ("sharepoint", "SharePoint"), ("obsidian", "Obsidian"))
CRM_RE = re.compile(r"\bcrm\b")
NAZWA_WIEDZY_RE = re.compile(r"memory|wiedz|pamiec|knowledge|baza|_index|\bindex|ssot|brain|mozg")
MAKS_ZRODEL = 4


def plik_instrukcji(rel: str) -> bool:
    """Instrukcje asystenta i indeksy: CLAUDE.md, AGENTS.md, README na górze folderu, reguły asystenta
    i pliki indeksu (`*_INDEX.md`, `INDEX.md`) do czterech poziomów w głąb."""
    nazwa = bez_ogonkow(rel).rsplit("/", 1)[-1]
    if jest_indeksem(rel):
        return True
    if rel.startswith((".claude/rules/", ".codex/")) and rel.count("/") <= 3:
        return True
    return (nazwa == "index.md" or nazwa.endswith("_index.md")) and rel.count("/") <= 4


def _katalog_zrodla(sciezka: str) -> str:
    """Katalog, który nazywa źródło: pierwszy od dołu, który nie jest ogólny (docs, scripts, cloud…)."""
    czesci = [c for c in sciezka.strip("/").split("/") if c]
    if czesci and "." in czesci[-1]:
        czesci = czesci[:-1]
    while czesci and bez_ogonkow(czesci[-1]) in OGOLNE_KATALOGI:
        czesci = czesci[:-1]
    return "/".join(czesci)


def _konfiguracja(katalog: str) -> bool:
    """Konfiguracja asystenta (reguły, skille, agenci) nie jest miejscem wiedzy firmy, tylko instrukcją."""
    return bez_ogonkow(katalog.split("/", 1)[0]).lstrip(".") in ("claude", "codex", "github")


def _narzedzie(komenda: str, skrypt: str, linia: str) -> dict:
    nazwa = bez_ogonkow(skrypt.rsplit("/", 1)[-1])
    opis = bez_ogonkow(linia)
    pisze = bool(ZAPIS_RE.search(nazwa) or ZAPIS_RE.search(bez_ogonkow(komenda)))
    szuka = bool(WYSZUKIWANIE_RE.search(nazwa) or WYSZUKIWANIE_RE.search(opis))
    powod = ("nazwa albo polecenie wskazuje zapis albo wysyłkę" if pisze
             else "" if szuka else "instrukcja nie opisuje go jako wyszukiwania ani odczytu")
    return {"komenda": komenda.strip(), "skrypt": skrypt, "dozwolone": szuka and not pisze, "powod": powod}


def zrodla_prawdy(pliki: list[tuple[str, str]], serwery: list[str] | None = None,
                  zlacza: list[str] | None = None) -> list[dict]:
    """Gdzie firma trzyma aktualną wiedzę, od najważniejszego. `pliki` to (ścieżka, treść) instrukcji i indeksów.
    Każde źródło ma nazwę, rodzaj, katalog, dowód plik:linia i, gdy instrukcja je podaje, narzędzie wyszukiwania."""
    grupy: dict[str, dict] = {}

    def dodaj(klucz: str, nazwa: str, rodzaj: str, dowod: str, punkty: float, katalog: str = "") -> dict:
        # Jedna nazwa to jedno źródło: CRM z polecenia i CRM z dokumentu w jego katalogu to to samo miejsce.
        klucz = bez_ogonkow(nazwa)
        g = grupy.setdefault(klucz, {"nazwa": nazwa, "rodzaj": rodzaj, "katalog": katalog, "dowody": [],
                                      "punkty": 0.0, "narzedzie": None})
        g["katalog"] = g["katalog"] or katalog
        g["punkty"] += punkty
        if dowod not in g["dowody"]:
            g["dowody"].append(dowod)
        return g

    for rel, tekst in pliki:
        for nr, surowa in enumerate(tekst.splitlines(), start=1):
            linia = bez_ogonkow(surowa)
            wiedza = bool(SLOWA_WIEDZY_RE.search(linia))
            najpierw = 3.0 if NAJPIERW_RE.search(linia) else 0.0
            dowod = f"{rel}:{nr}"
            for m in KOMENDA_RE.finditer(surowa):
                katalog = _katalog_zrodla(m.group(2))
                narzedzie = _narzedzie(m.group(1), m.group(2), surowa)
                if not (wiedza or CRM_RE.search(linia) or WYSZUKIWANIE_RE.search(bez_ogonkow(m.group(2)))):
                    continue
                nazwa = ("CRM" if CRM_RE.search(linia) and not wiedza
                         else katalog.rsplit("/", 1)[-1] if katalog else Path(m.group(2)).stem)
                if _konfiguracja(katalog):
                    continue
                klucz = "crm" if nazwa == "CRM" else katalog
                g = dodaj(klucz, nazwa, "crm" if nazwa == "CRM" else "pamiec", dowod, 2.0 + najpierw, katalog)
                if narzedzie["dozwolone"] and not (g["narzedzie"] or {}).get("dozwolone"):
                    g["narzedzie"] = {**narzedzie, "dowod": dowod}
                elif g["narzedzie"] is None:
                    g["narzedzie"] = {**narzedzie, "dowod": dowod}
            if not wiedza:
                continue
            sciezki = [x for x in odwolania(surowa) if not KOMENDA_RE.search(f"`{x}`")]
            # Długa linia z wieloma ścieżkami (opis ról, lista folderów) mówi o wiedzy przy okazji: liczy się
            # wtedy tylko ścieżka, która sama nazywa pamięć albo bazę wiedzy. Wiersz tabeli nawigacji liczy się cały.
            if len(sciezki) > 2 and not surowa.lstrip().startswith("|"):
                sciezki = [x for x in sciezki if NAZWA_WIEDZY_RE.search(bez_ogonkow(x))]
            for katalog in dict.fromkeys(_katalog_zrodla(x) for x in sciezki):
                if katalog and not _konfiguracja(katalog):
                    dodaj(katalog, katalog.rsplit("/", 1)[-1], "pamiec", dowod, 1.0 + najpierw, katalog)
            for klucz, nazwa in ZLACZA_WIEDZY:
                if re.search(r"(?<![a-z])" + klucz, linia):
                    dodaj("zlacze:" + nazwa, nazwa, "zlacze", dowod, 1.0 + najpierw)
    for nazwa_serwera in list(serwery or []) + list(zlacza or []):
        n = bez_ogonkow(nazwa_serwera)
        for klucz, nazwa in ZLACZA_WIEDZY:
            if klucz in n:
                dodaj("zlacze:" + nazwa, nazwa, "zlacze", f"złącze {nazwa_serwera}", 2.0)
                break
    wynik = sorted(grupy.values(), key=lambda g: (-g["punkty"], g["nazwa"]))[:MAKS_ZRODEL]
    for g in wynik:
        g["dowody"] = g["dowody"][:3]
        g["punkty"] = round(g["punkty"], 1)
    return wynik
