"""Silnik Czujki firmy, ocena procesów katalogu z plików (z indeksem fraz), pokrycie i miejsca do poprawy.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import re
from pathlib import Path

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
import czujka_przeglad as cpz  # przegląd dużego folderu, konfiguracja asystenta, obszary
from czujka_silnik_podstawy import (
    bez_ogonkow, ETYKIETY, MAKS_DOWODOW, MAKS_MIEJSC, NIEZNANY, odmiana, OSOBA_RE, SLAD, slowa_procesu,
    WYMAGANE_DO_ZNANEGO, ZNANY,
)
from czujka_silnik_wspolne import DOWOD_PLIKU_RE, _wielka
from czujka_silnik_folder import Plik, Przeglad, skrot_sciezki
from czujka_silnik_krok import _trojka_z_pol


def _etykiety_w_pliku(plik: Plik) -> set[str]:
    znalezione = set()
    for linia in plik.linie:
        s = linia.strip()
        if not s:
            continue
        kandydat = None
        if s.startswith("#"):
            kandydat = s.lstrip("#").strip()
        elif "**" in s:
            m = re.search(r"\*\*([^*]{2,40})\*\*", s)
            kandydat = m.group(1) if m else None
        else:
            m = re.match(r"^[-*|\s]*([a-z ]{3,30})\s*[:|]", s)
            kandydat = m.group(1) if m else None
        if not kandydat:
            continue
        kandydat = kandydat.strip().rstrip(":").strip()
        for klucz, nazwy in ETYKIETY.items():
            if any(kandydat.startswith(n) for n in nazwy):
                znalezione.add(klucz)
    return znalezione


_WZORY: dict[str, re.Pattern] = {}


def _od_poczatku_slowa(fraza: str) -> re.Pattern:
    """Fraza od początku słowa: „faktu” pasuje do „faktury”, ale nie do „artefaktu” (0.1.6 tak mylił)."""
    w = _WZORY.get(fraza)
    if w is None:
        w = _WZORY[fraza] = re.compile(r"(?<![a-z0-9])" + re.escape(fraza))
    return w


ROLA_RE = re.compile(r"@[a-z0-9_-]+")


def _bez_rol(linia: str) -> str:
    """„@support” to nazwa roli asystenta, nie słowo o obsłudze zgłoszeń: do dopasowania procesu jej nie liczymy."""
    return ROLA_RE.sub(" ", linia) if "@" in linia else linia


# Tabela narzędzi z kosztem (opinia ze skilla 16.10.2026: „mamy w dwóch miejscach tabele ze spisanymi narzędziami
# i ich kosztami”, a mapa pokazała koszty narzędzi bez opisu). Wiersz nagłówka tabeli z kolumną narzędzia i osobną
# kolumną kosztu to lista subskrypcji z kosztem, czyli wynik procesu kosztów narzędzi. Cennik usług („usługa, cena”)
# i sama lista programów bez kosztu tego nie dają. Liczy się wiersz nagłówka: komórki obu kolumn bez cyfr (wiersz
# cennika „Aplikacja mobilna | od 20 000 PLN” to nie nagłówek) i linia zamknięta znakiem „|” (polecenie w kodzie
# z „|” nie jest tabelą).
KOLUMNA_NARZEDZIA_RE = re.compile(r"(narzedz|aplikacj|subskrypc|abonament|licencj|\btools?\b|software|\bsaas\b)")
KOLUMNA_KOSZTU_RE = re.compile(r"(koszt|oplat|\bcost|\bcena\b|\bceny\b|\bprice|kwot|miesiecznie|\bmonthly\b"
                               r"|\bpln\b|\bzl\b|\busd\b|\beur\b)")


def tabela_kosztow_narzedzi(linia: str) -> bool:
    """Wiersz nagłówka tabeli z kolumną narzędzia i inną kolumną kosztu (linia bez polskich znaków, małymi literami)."""
    s = linia.strip()
    if not s.startswith("|") or not s.endswith("|") or len(s) < 5:
        return False
    komorki = [k.strip() for k in s[1:-1].split("|")]
    bez_cyfr = [i for i, k in enumerate(komorki) if not re.search(r"\d", k)]
    narzedzia = {i for i in bez_cyfr if KOLUMNA_NARZEDZIA_RE.search(komorki[i])}
    koszty = {i for i in bez_cyfr if KOLUMNA_KOSZTU_RE.search(komorki[i])}
    return any(i != j for i in narzedzia for j in koszty)


# Linie, które nazywają proces kształtem, a nie słowem (tabela kosztów narzędzi), i szybki test całego pliku przed
# czytaniem linii: w dużym folderze plik bez słów obu kolumn nie jest dzielony na linie.
LINIE_PROCESU = {"fin_narzedzia": tabela_kosztow_narzedzi}
SZYBKI_TEST_LINII = {"fin_narzedzia": (
    ("narzedz", "aplikacj", "subskrypc", "abonament", "licencj", "tool", "software", "saas"),
    ("koszt", "oplat", "cost", "cen", "price", "kwot", "miesiecz", "monthly", "pln", "zl", "usd", "eur"),
)}


def _ma_linie_procesu(pid: str | None, tekst: str) -> bool:
    if pid not in LINIE_PROCESU or "|" not in tekst:
        return False
    if not all(any(slowo in tekst for slowo in grupa) for grupa in SZYBKI_TEST_LINII.get(pid, ())):
        return False
    return any(LINIE_PROCESU[pid](l) for l in tekst.splitlines() if l.lstrip().startswith("|"))


def _linia_pasuje(
    linia: str,
    rd: list[str],
    mocne: tuple[str, ...],
    pid: str | None = None,
    *,
    bez_rol: bool = False,
) -> bool:
    if not bez_rol:
        linia = _bez_rol(linia)
    if pid in LINIE_PROCESU and LINIE_PROCESU[pid](linia):
        return True
    if any(_od_poczatku_slowa(m).search(linia) for m in mocne if m in linia):
        return True
    if not rd:
        return False
    potrzebne = min(2, len(rd))
    return sum(1 for r in rd if r in linia and _od_poczatku_slowa(r).search(linia)) >= potrzebne


# Słowa kontekstu dla procesów, których nazwa ma jedno słowo albo słowa wieloznaczne: linia opisu musi
# mieć jedno z nich, żeby liczyła się jako opis tego procesu, nie tylko ślad.
KONTEKST_OPISU = {
    "fin_fakturowanie": ("klient", "sprzedaz", "zakup", "zamowien", "nabywc", "checkout", "koszyk", "wystaw", "platnos"),
    "fin_koszty": ("koszt", "dostawc", "zobowiazan", "rachunk", "do zaplaty", "oplac"),
    "obs_onboarding": ("klient", "kursant", "uczestnik", "powitan"),
    "hr_onboarding": ("pracownik", "nowej osoby", "nowa osoba", "nowego czlonka", "rekrut", "pierwszy dzien",
                      "zatrudn"),
    "fin_ksef": ("ksef",),
}


def _mocna_linia(
    pid: str,
    linia: str,
    rd: list[str],
    mocne: tuple[str, ...],
    *,
    bez_rol: bool = False,
) -> bool:
    """Linia, która nazywa proces wprost: mocne słowo, komplet słów z nazwy albo słowo z nazwy z kontekstem."""
    if not bez_rol:
        linia = _bez_rol(linia)
    if pid in LINIE_PROCESU and LINIE_PROCESU[pid](linia):
        return True
    if any(_od_poczatku_slowa(m).search(linia) for m in mocne if m in linia):
        return pid not in KONTEKST_OPISU or any(k in linia for k in KONTEKST_OPISU[pid])
    trafione = [r for r in rd if r in linia and _od_poczatku_slowa(r).search(linia)]
    if pid in KONTEKST_OPISU:
        return bool(trafione) and any(k in linia for k in KONTEKST_OPISU[pid])
    return len(rd) >= 2 and len(trafione) == len(rd)


def _najlepsze_dowody(dowody: list[tuple[tuple, str]], opis: dict[str, dict]) -> list[str]:
    """Najpierw dowody opisu (jak, kto, po czym widać), potem pozostałe ślady według rodzaju pliku:
    konfiguracja asystenta i dokumenty opisowe przed notatkami, rejestrami i danymi."""
    wynik = []
    for klucz in ("jak", "kto", "wynik", "wejscie"):
        d = (opis.get(klucz) or {}).get("dowod")
        if d and DOWOD_PLIKU_RE.match(d) and d not in wynik:
            wynik.append(d)
    for _, d in sorted(dowody, key=lambda x: x[0]):
        if d not in wynik:
            wynik.append(d)
    return wynik[:MAKS_DOWODOW]
# Kto, jak i po czym widać, że gotowe: komplet z plików daje proces „znaleziony w plikach” (decyzja Mirka
# 12.10.2026). Część kompletu daje część procentu, nie zero.
TROJKA = ("kto", "jak", "wynik")


def _plik_moze_pasowac(tekst: str, rd: list[str], mocne: tuple[str, ...], pid: str | None = None) -> bool:
    if any(m in tekst for m in mocne):
        return True
    if _ma_linie_procesu(pid, tekst):
        return True
    if not rd:
        return False
    potrzebne, trafione = min(2, len(rd)), 0
    for r in rd:
        if r in tekst:
            trafione += 1
            if trafione >= potrzebne:
                return True
    return False


# Indeks fraz dla `ocen_procesy()` (plan 020 krok 10): zamiast sprawdzać każde słowo każdego procesu w każdym pliku
# (102 procesy razy setki plików, każde `in` czyta cały tekst), jeden przebieg wyrażenia z drzewem fraz na plik
# zwraca w każdym miejscu tekstu najdłuższą frazę, która tam się zaczyna. Każda krótsza fraza zaczynająca się w tym
# samym miejscu jest jej początkiem, więc zbiór trafień jest dokładnie taki jak przy `fraza in tekst` dla każdej
# frazy. Wynik dla procesu liczy się tak samo jak w `_plik_moze_pasowac`: mocne słowo albo co najmniej dwa
# (albo wszystkie, gdy są mniej niż dwa) rdzenie z nazwy, z powtórzeniami rdzeni liczonymi jak w liście.
_INDEKS_FRAZ_CACHE: dict[tuple[str, ...], tuple[re.Pattern, dict[str, tuple[str, ...]]]] = {}


def _wzor_drzewa_fraz(frazy: list[str]) -> str:
    drzewo: dict = {}
    for fraza in frazy:
        wezel = drzewo
        for znak in fraza:
            wezel = wezel.setdefault(znak, {})
        wezel[""] = True

    def _wezel(w: dict) -> str:
        galezie = []
        for znak, dalej in sorted(w.items()):
            if znak == "":
                continue
            # Łańcuch bez rozgałęzień i bez końca frazy to zwykły napis: krótszy wzór kompiluje się wielokrotnie szybciej.
            napis = znak
            while len(dalej) == 1 and "" not in dalej:
                (nastepny, dalej), = dalej.items()
                napis += nastepny
            galezie.append(re.escape(napis) + _wezel(dalej))
        if not galezie:
            return ""
        if "" in w:
            galezie.append("")  # koniec frazy na końcu: dłuższa fraza ma pierwszeństwo
        return "(?:" + "|".join(galezie) + ")" if len(galezie) > 1 else galezie[0]

    return "(?=(" + _wezel(drzewo) + "))"


def _indeks_fraz(frazy: tuple[str, ...]) -> tuple[re.Pattern, dict[str, tuple[str, ...]]]:
    """Skompilowane drzewo fraz i dla każdej frazy lista fraz, które są jej początkiem (razem z nią)."""
    zbuforowany = _INDEKS_FRAZ_CACHE.get(frazy)
    if zbuforowany is None:
        zbior = set(frazy)
        prefiksy = {f: tuple(f[:i] for i in range(1, len(f) + 1) if f[:i] in zbior) for f in frazy}
        zbuforowany = _INDEKS_FRAZ_CACHE[frazy] = (re.compile(_wzor_drzewa_fraz(list(frazy))), prefiksy)
    return zbuforowany


class _IndeksProcesow:
    """Indeks fraz wszystkich procesów katalogu dla jednego przebiegu `ocen_procesy()`.

    `pasujace(tekst)` zwraca numery procesów (w kolejności katalogu), dla których tekst ma mocne słowo albo dość
    rdzeni z nazwy, czyli dokładnie warunki podłańcucha z `_plik_moze_pasowac` i konieczny warunek `_linia_pasuje`
    (tam dochodzi jeszcze sprawdzenie od początku słowa, które robi dalej sama `_linia_pasuje`)."""

    def __init__(self, slowa: list[tuple[list[str], tuple[str, ...]]]) -> None:
        self.frazy = tuple(sorted({f for rd, mocne in slowa for f in (*rd, *mocne) if f}))
        self.mocne_frazy: dict[str, list[int]] = {}
        self.rd_frazy: dict[str, list[int]] = {}
        self.zawsze_mocne: set[int] = set()
        self.puste_rd: dict[int, int] = {}
        self.potrzebne = [min(2, len(rd)) for rd, _ in slowa]
        self.z_rdzeniami = [bool(rd) for rd, _ in slowa]
        for j, (rd, mocne) in enumerate(slowa):
            for m in dict.fromkeys(mocne):
                if m:
                    self.mocne_frazy.setdefault(m, []).append(j)
                else:
                    self.zawsze_mocne.add(j)  # pusta fraza jest w każdym tekście
            for r in rd:
                if r:
                    self.rd_frazy.setdefault(r, []).append(j)  # każde powtórzenie rdzenia liczy się osobno
                else:
                    self.puste_rd[j] = self.puste_rd.get(j, 0) + 1
        self.wzor, self.prefiksy = _indeks_fraz(self.frazy) if self.frazy else (None, {})

    def pasujace(self, tekst: str) -> set[int]:
        trafione: set[str] = set()
        if self.wzor is not None:
            for najdluzsza in set(self.wzor.findall(tekst)):
                trafione.update(self.prefiksy[najdluzsza])
        wynik = set(self.zawsze_mocne)
        rd_licz = dict(self.puste_rd)
        for f in trafione:
            wynik.update(self.mocne_frazy.get(f, ()))
            for j in self.rd_frazy.get(f, ()):
                rd_licz[j] = rd_licz.get(j, 0) + 1
        wynik.update(j for j, n in rd_licz.items() if self.z_rdzeniami[j] and n >= self.potrzebne[j])
        return wynik

    def linie_kandydaci(self, linie: list[str], linie_czyste: list[str]) -> dict[int, list[int]]:
        """Dla każdego procesu numery linii (od 1, rosnąco), które mogą przejść `_linia_pasuje`."""
        wynik: dict[int, list[int]] = {}
        for nr, l in enumerate(linie, start=1):
            if not l:
                continue
            for j in self.pasujace(linie_czyste[nr - 1]):
                wynik.setdefault(j, []).append(nr)
        return wynik
def _naglowek_sekcji(plik: Plik, nr: int) -> str:
    start = plik.sek[nr - 1] if 0 < nr <= len(plik.sek) else 0
    return plik.linie[start - 1] if start else ""


OKNO_DOKUMENT, OKNO_SEKCJA, OKNO_LINIA = 0, 1, 2


def _sygnaly_pliku(pid: str, plik: Plik, trafienia: list[int], rd: list[str], mocne: tuple[str, ...]) -> list[tuple[dict[str, int], int]]:
    """Okna z sygnałami opisu w jednym pliku, tylko tam, gdzie plik albo sekcja jest o tym procesie: proces
    w nazwie, nagłówku albo pierwszym zdaniu pliku, w nagłówku sekcji, albo dwie linie sekcji nazywają go wprost.
    Skrypt, zadanie cykliczne i hook dowodzą kto (automat) i jak samą nazwą; skill, reguła, agent i workflow
    dowodzą kto (asystent) i jak linią z procesem."""
    if plik.klasa not in cpz.OPISOWE:
        return []
    mocne_linie = [nr for nr in trafienia if _mocna_linia(pid, plik.linie[nr - 1], rd, mocne)]
    if plik.tylko_nazwa:
        # Nazwa skryptu, hooka albo zadania cyklicznego mówi, że coś dzieje się automatem, nie kto odpowiada.
        return [({"jak": nr}, OKNO_LINIA) for nr in mocne_linie[:1]]
    # Plik jest o procesie, gdy mówi to jego nazwa albo pierwszy nagłówek; pierwsze zdanie służy tylko wykluczeniom,
    # bo w regułach często wylicza wiele tematów naraz („wyjątki CRM, support, mailing”).
    nazwa = bez_ogonkow(Path(plik.sciezka).stem.replace("_", " ").replace("-", " "))
    zdanie = plik.glowa.split(plik.naglowek, 1)[-1] if plik.naglowek else ""
    # Pierwsze zdanie mówi o temacie tylko w krótkim pliku i tylko wtedy, gdy nie wylicza wielu tematów naraz.
    krotki = len(plik.linie) <= 60 and 0 < len(zdanie) <= 160 and zdanie.count(",") <= 2
    # Proces ze słowami z katalogu (od 1.4.0) jest tematem pliku tylko z nazwy albo nagłówka: jego słowa są krótkie
    # i w pierwszym zdaniu dokumentu o czymś innym padają przy okazji (złoty test 13.10.2026).
    temat_pliku = (_linia_pasuje(nazwa, rd, mocne) or _linia_pasuje(plik.naglowek, rd, mocne)
                   or (krotki and bool(rd) and _mocna_linia(pid, zdanie, rd, mocne)))
    w_sekcji: dict[int, int] = {}
    for nr in mocne_linie:
        w_sekcji[plik.sek[nr - 1]] = w_sekcji.get(plik.sek[nr - 1], 0) + 1
    okna = []
    for nr in mocne_linie[:cpz.MAKS_TRAFIEN_NA_PLIK]:
        start = plik.sek[nr - 1]
        o_sekcji = w_sekcji[start] >= 2 or bool(start and _linia_pasuje(plik.linie[start - 1], rd, mocne))
        rodzaj = OKNO_DOKUMENT if temat_pliku else OKNO_SEKCJA if o_sekcji else OKNO_LINIA
        s = cpz.sygnaly_w_oknie(plik.linie, nr, plik.sek, caly_dokument=temat_pliku, tylko_linia=rodzaj == OKNO_LINIA)
        if plik.klasa == cpz.KONFIG and temat_pliku:
            # Skill, reguła albo agent o tym procesie: asystent to robi i wie jak.
            s.setdefault("kto", nr)
            s.setdefault("jak", nr)
        if pid in LINIE_PROCESU and LINIE_PROCESU[pid](plik.linie[nr - 1]):
            # Tabela kosztów narzędzi jest wynikiem procesu: widać po niej, że lista z kosztem istnieje.
            s.setdefault("wynik", nr)
        if s:
            okna.append((s, rodzaj))
        if temat_pliku:
            break  # cały dokument to jedno okno
    return okna


def _w_indeksach(przeglad: Przeglad, rd: list[str], mocne: tuple[str, ...], pid: str) -> bool:
    """Proces nazwany wprost w pliku opisu firmy w głównym katalogu (CLAUDE.md, AGENTS.md, README)."""
    return any(cpz.jest_indeksem(pl.sciezka) and pl.sciezka.count("/") == 0
               and any(_mocna_linia(pid, l, rd, mocne) or _linia_pasuje(l, rd, mocne) for l in pl.linie if l)
               for pl in przeglad.pliki)


def ocen_procesy(katalog: dict, przeglad: Przeglad, dodatki: dict[str, dict] | None = None,
                 procedury_zlaczy: dict[str, list[str]] | None = None) -> list[dict]:
    """Status każdego procesu katalogu z przejrzanych plików, wyników przeszukania obszarów (`dodatki`,
    już sprawdzonych) i tytułów procedur ze złączy. Proces jest znany, gdy w folderze jest plik jego opisu
    z etykietami właściciela, wejścia i wyjścia albo gdy pliki opisują kto, jak i po czym widać, że gotowe."""
    dodatki = dodatki or {}
    procedury_zlaczy = procedury_zlaczy or {}
    wynik = []
    # Jednorazowe oczyszczenie linii i nazw plików z nazw ról (`@rola`) w obrębie przebiegu.
    pliki_bez_rol: dict[int, tuple[str, str, list[str]]] = {}
    # Indeks fraz (plan 020 krok 10): jeden przebieg na plik i na linię zamiast słowo po słowie dla każdego procesu.
    slowa_katalogu = [slowa_procesu(p) for p in katalog["procesy"]]
    indeks = _IndeksProcesow(slowa_katalogu)
    pasujace_pliki = [indeks.pasujace(plik.tekst) for plik in przeglad.pliki]
    linie_procesow: dict[int, dict[int, list[int]]] = {}
    for j_procesu, p in enumerate(katalog["procesy"]):
        pid = p["id"]
        rd, mocne = slowa_katalogu[j_procesu]
        dowody: list[tuple[tuple, str]] = []
        opis: dict | None = None
        czesciowy: dict | None = None
        osoba: tuple[str, int] | None = None
        sygnaly: dict[str, dict] = {}
        spojny = False
        okna_pelne: list[tuple[tuple, Plik, dict]] = []
        z_opisu: set[str] = set()   # kto, jak, po czym widać z dokumentu albo sekcji o tym procesie
        ze_wzmianek: set[str] = set()  # to samo z pojedynczej linii w dokumencie o czymś innym
        trafienia_plikow: dict[str, list[int]] = {}
        for kolejnosc, plik in enumerate(przeglad.pliki):
            if (j_procesu not in pasujace_pliki[kolejnosc] and not _ma_linie_procesu(pid, plik.tekst)) \
                    or cpz.wykluczony(pid, plik.glowa):
                continue
            cached = pliki_bez_rol.get(kolejnosc)
            if cached is None:
                nazwa_pliku = _bez_rol(bez_ogonkow(Path(plik.sciezka).stem.replace("_", " ").replace("-", " ")))
                naglowek_czysty = _bez_rol(plik.naglowek)
                linie_czyste = [_bez_rol(l) if l else "" for l in plik.linie]
                cached = pliki_bez_rol[kolejnosc] = (nazwa_pliku, naglowek_czysty, linie_czyste)
            nazwa_pliku, naglowek_czysty, linie_czyste = cached
            w_nazwie = (
                _linia_pasuje(nazwa_pliku, rd, mocne, bez_rol=True)
                or _linia_pasuje(naglowek_czysty, rd, mocne, bez_rol=True)
            )
            if pid in LINIE_PROCESU:
                kandydaci_linii = range(1, len(plik.linie) + 1)
            else:
                if kolejnosc not in linie_procesow:
                    linie_procesow[kolejnosc] = indeks.linie_kandydaci(plik.linie, linie_czyste)
                kandydaci_linii = linie_procesow[kolejnosc].get(j_procesu, ())
            trafienia = [nr for nr in kandydaci_linii
                         if (l := plik.linie[nr - 1]) and _linia_pasuje(linie_czyste[nr - 1], rd, mocne, pid, bez_rol=True)
                         and not cpz.wykluczony(pid, l) and not cpz.wykluczony(pid, _naglowek_sekcji(plik, nr))]
            if not w_nazwie and not trafienia:
                continue
            nr_dowodu = trafienia[0] if trafienia else 1
            dowody.append(((cpz.PRIORYTET[plik.klasa], -min(len(trafienia), 9), kolejnosc, plik.sciezka, nr_dowodu),
                           f"{plik.sciezka}:{nr_dowodu}"))
            if not plik.tylko_nazwa and plik.klasa in cpz.OPISOWE and trafienia:
                trafienia_plikow[plik.sciezka] = trafienia[:40]
            if osoba is None and not plik.tylko_nazwa:
                nr_osoby = next((nr for nr, l in enumerate(plik.linie, start=1) if OSOBA_RE.match(l)), None)
                # Owner liczy się dla pliku nazwanego procesem albo stoi w linii śladu lub tuż pod nią.
                if nr_osoby and (w_nazwie or any(t in (nr_osoby, nr_osoby - 1) for t in trafienia)):
                    osoba = (plik.sciezka, nr_osoby)
            if w_nazwie and not plik.tylko_nazwa and plik.klasa != cpz.AUTOMAT:
                pola = _etykiety_w_pliku(plik)
                if all(k in pola for k in WYMAGANE_DO_ZNANEGO):
                    przeglad.skroty_trafien.add(skrot_sciezki(plik.sciezka))
                    if opis is None or len(pola) > len(opis["pola"]):
                        opis = {"plik": plik.sciezka, "pola": sorted(pola)}
                if czesciowy is None or len(pola) > len(czesciowy["pola"]):
                    if pola:
                        przeglad.skroty_trafien.add(skrot_sciezki(plik.sciezka))
                    czesciowy = {"plik": plik.sciezka, "pola": sorted(pola)}
            okna_pliku = _sygnaly_pliku(pid, plik, trafienia, rd, mocne)
            if okna_pliku:
                przeglad.skroty_trafien.add(skrot_sciezki(plik.sciezka))
            for okno, rodzaj in okna_pliku:
                # Komplet w jednym dokumencie o tym procesie (nazwa, nagłówek albo krótkie pierwsze zdanie): to opis
                # procesu, nie zbieg słów. Sekcja dokumentu o czymś innym albo wzmianka jedną linią daje najwyżej część.
                if rodzaj == OKNO_DOKUMENT and all(k in okno for k in TROJKA):
                    spojny = True
                    # Najpierw dokument o procesie, potem procedura (runbook, proces, instrukcja), potem ten, który
                    # nazywa proces najczęściej, potem rodzaj pliku.
                    gestosc = sum(
                        1 for nr in trafienia
                        if _mocna_linia(pid, linie_czyste[nr - 1], rd, mocne, bez_rol=True)
                    )
                    klucz_okna = (rodzaj, not cpz.PROCEDURA_RE.search(bez_ogonkow(plik.sciezka)), -min(gestosc, 12),
                                  cpz.PRIORYTET[plik.klasa], kolejnosc)
                    okna_pelne.append((klucz_okna, plik, okno))
                (ze_wzmianek if rodzaj == OKNO_LINIA else z_opisu).update(k for k in okno if k in TROJKA)
                for klucz, nr in okno.items():
                    if klucz in sygnaly:
                        continue
                    linia = plik.linie[nr - 1] if 0 < nr <= len(plik.linie) else ""
                    sygnaly[klucz] = {"dowod": f"{plik.sciezka}:{nr}", "rodzaj": plik.klasa, "zrodlo": "pliki",
                                      "wykonawca": cpz.wykonawca(linia, plik.klasa)}
        if okna_pelne:
            # Dowód opisu z jednego miejsca: plik opisu procesu z etykietami (na przykład zatwierdzony przez
            # właściciela), potem najlepszy dokument o procesie z kompletem kto, jak, po czym widać.
            plik_opisu = (opis or {}).get("plik")
            _, plik_okna, okno = min(okna_pelne, key=lambda x: (x[1].sciezka != plik_opisu, x[0]))
            for klucz, nr in okno.items():
                linia = plik_okna.linie[nr - 1] if 0 < nr <= len(plik_okna.linie) else ""
                sygnaly[klucz] = {"dowod": f"{plik_okna.sciezka}:{nr}", "rodzaj": plik_okna.klasa, "zrodlo": "pliki",
                                  "wykonawca": cpz.wykonawca(linia, plik_okna.klasa)}
        z_obszaru = {k: v for k, v in (dodatki.get(pid) or {}).items() if k in cpz.SYGNALY}
        if all(k in z_obszaru for k in TROJKA):
            # Agent obszaru przeczytał dokumenty i potwierdził komplet z dowodem: jego dowód ma pierwszeństwo.
            spojny = True
            sygnaly.update({k: dict(v) for k, v in z_obszaru.items()})
        else:
            for klucz, v in z_obszaru.items():
                sygnaly.setdefault(klucz, dict(v))
        odrzucony = (dodatki.get(pid) or {}).get("_odrzucony") if not all(k in z_obszaru for k in TROJKA) else None
        odrzucenie_pominiete = ""
        if odrzucony and opis:
            # Plik opisu procesu z etykietami (na przykład karta zatwierdzona przez właściciela) jest mocniejszy niż
            # ocena agenta, który widział słabszych kandydatów (ocena ręczna 13.10.2026: Codex odrzucił fakturowanie
            # klientów i zapisy na listę mimo kart procesu w folderze).
            odrzucony, odrzucenie_pominiete = None, (dodatki.get(pid) or {}).get("_odrzucony")
        if odrzucony:
            # Agent obszaru sprawdził ślady i uznał, że dotyczą czegoś innego (na przykład firmy klienta).
            # Ślady zostają poza mapą: proces zależny od rodzaju firmy znika z niej, a proces z katalogu podstawowego
            # wraca do „Czego u Ciebie nie widać”.
            sygnaly, spojny, opis, dowody, osoba, czesciowy = {}, False, None, [], None, None
            trafienia_plikow = {}
        for zlacze in procedury_zlaczy.get(pid, []):
            sygnaly.setdefault("jak", {"dowod": DOWOD_ZLACZA_PROCEDURY.format(zlacze=zlacze), "rodzaj": "złącze",
                                       "zrodlo": "złącze", "wykonawca": ""})
        trojka = [k for k in TROJKA if k in sygnaly]
        z_plikow = sorted({cpz.POLE_SYGNALU[k] for k in sygnaly}
                          | ({"narzedzia"} if any(v.get("wykonawca") in ("automat", "asystent") for v in sygnaly.values()) else set()))
        zrodlo_opisu = ""
        if opis:
            status = ZNANY
            poziom = 3 if len(opis["pola"]) == len(ETYKIETY) else 2
            zrodlo_opisu = "plik opisu"
        elif len(trojka) == 3 and spojny and (not p.get("typy_firm") or _w_indeksach(przeglad, rd, mocne, pid)
                                               or all(sygnaly[k].get("zrodlo") == "przeszukanie obszarów" for k in TROJKA)):
            # Proces zależny od rodzaju firmy (na przykład rezerwacje, magazyn) jest znany dopiero, gdy opis firmy
            # w głównym katalogu mówi, że firma to robi, albo gdy potwierdził to agent obszaru.
            status, poziom = ZNANY, 3 if "wejscie" in sygnaly else 2
            zrodlo_opisu = "przeszukanie obszarów" if any(sygnaly[k].get("zrodlo") == "przeszukanie obszarów"
                                                          for k in TROJKA) else "pliki"
            plik_jak = sygnaly["jak"]["dowod"].rsplit(":", 1)[0] if DOWOD_PLIKU_RE.match(sygnaly["jak"]["dowod"]) else ""
            opis = {"plik": plik_jak or sygnaly["kto"]["dowod"].rsplit(":", 1)[0], "pola": z_plikow}
        elif dowody or sygnaly:
            status, poziom = SLAD, 1
        else:
            status, poziom = NIEZNANY, 0
        # Część procentu: pola z dokumentu albo sekcji o procesie liczą się w pełni, pojedyncze wzmianki
        # w innych dokumentach najwyżej jako jedna trzecia. Pola z przeszukania obszarów i złączy jak z opisu.
        spoza_plikow = {k for k in TROJKA if k in sygnaly and sygnaly[k].get("zrodlo") != "pliki"}
        z_opisu |= spoza_plikow
        czesc = len(z_opisu & set(trojka)) + (1 if (ze_wzmianek & set(trojka)) - z_opisu else 0)
        udzial = 1.0 if status == ZNANY else round(min(czesc, 2) / 3, 4)
        kto = sygnaly.get("kto") or sygnaly.get("jak") or {}
        wynik.append({
            "id": pid, "obszar": p["obszar"], "nazwa": p["nazwa"], "w_zdaniu": p.get("w_zdaniu", ""),
            "status": status,
            "poziom_dojrzalosci": poziom, "plik_opisu": opis["plik"] if opis else None,
            "pola_opisu": opis["pola"] if opis else [],
            "udzial": udzial, "znaleziony_w_plikach": status == ZNANY and zrodlo_opisu != "",
            "zrodlo_opisu": zrodlo_opisu, "wykonawca": kto.get("wykonawca", ""),
            "odrzucony_przez_obszar": odrzucony or "", "odrzucenie_pominiete": odrzucenie_pominiete or "",
            "opis_z_plikow": {k: {"dowod": v["dowod"], "wykonawca": v.get("wykonawca", ""), "zrodlo": v.get("zrodlo", "")}
                              for k, v in sygnaly.items()},
            "pola_z_plikow": z_plikow,
            "liczba_dowodow": len(dowody), "dowody": _najlepsze_dowody(dowody, sygnaly),
            "kluczowy_na_start": bool(p.get("kluczowy_na_start")),
            "rodzaje_tropow": [t["rodzaj"] for t in p.get("tropy") or []],
            "typowa_luka": (p.get("typowe_luki") or [""])[0],
            "typowy_wlasciciel": p.get("typowy_wlasciciel", ""),
            "wejscie": p.get("wejscie", ""), "wyjscie": p.get("wyjscie", ""),
            # Plik nazwany procesem bez kompletu pól i linia z osobą: wejście pętli następnego kroku.
            "_czesciowy": None if status == ZNANY else czesciowy, "_osoba": osoba, "_trafienia": trafienia_plikow,
        })
    return wynik


DOWOD_ZLACZA_PROCEDURY = "złącze {zlacze}, tytuł strony z opisem tej pracy"


STATUSY_NIE_DOTYCZY = frozenset({
    "nie_dotyczy", "nie dotyczy", "nie_prowadzony", "nie prowadzony", "nie_istnieje", "nie istnieje",
})


def proces_nie_dotyczy(p: dict) -> bool:
    """Proces oznaczony jako nieistniejący w firmie (nie dotyczy): wyłączony z mianownika pokrycia."""
    return bool(p.get("nie_dotyczy")) or bez_ogonkow(str(p.get("status") or "")).strip() in STATUSY_NIE_DOTYCZY


def pokrycie(procesy: list[dict], obszary: list[dict]) -> dict:
    """Pokrycie = suma udziałów / wszystkie aktywne procesy: proces znany liczy się w całości, proces opisany
    częściowo (kto albo jak albo po czym widać) w części, sam ślad i proces nieznany jako zero. Proces oznaczony
    jako nieistniejący w firmie (`nie_dotyczy`) jest wyłączony z mianownika i nie zaniża pokrycia."""
    def pct(suma: float, wszystkie: int) -> float:
        return round(100.0 * suma / wszystkie, 1) if wszystkie else 0.0

    def udzial(p: dict) -> float:
        return 1.0 if p["status"] == ZNANY else float(p.get("udzial") or 0.0)

    aktywne = [p for p in procesy if not proces_nie_dotyczy(p)]
    znane = sum(p["status"] == ZNANY for p in aktywne)
    per = {}
    for o in obszary:
        w = [p for p in aktywne if p["obszar"] == o["id"]]
        z = sum(p["status"] == ZNANY for p in w)
        per[o["id"]] = {
            "nazwa": o["nazwa"], "znane": z, "slady": sum(p["status"] == SLAD for p in w),
            "czesciowe": sum(p["status"] == SLAD and udzial(p) > 0 for p in w),
            "nieznane": sum(p["status"] == NIEZNANY for p in w), "wszystkie": len(w),
            "procent": pct(sum(udzial(p) for p in w), len(w)),
        }
    return {
        "znane": znane, "slady": sum(p["status"] == SLAD for p in aktywne),
        "czesciowe": sum(p["status"] == SLAD and udzial(p) > 0 for p in aktywne),
        "znalezione_w_plikach": sum(bool(p.get("znaleziony_w_plikach")) for p in aktywne),
        "nieznane": sum(p["status"] == NIEZNANY for p in aktywne),
        "wszystkie": len(aktywne), "procent": pct(sum(udzial(p) for p in aktywne), len(aktywne)), "obszary": per,
    }


# Test czytelnika 0.1.28 (CZYT-0128-J039): mapa do pokazania podawała nazwę z listy („Faktury kosztowe
# i zobowiązania”), a `MAPA_FIRMY.md` samą czynność („Opłacanie faktur od dostawców”), więc to samo miejsce do poprawy
# wyglądało na dwa różne procesy. Oba pliki podają teraz nazwę z listy, a obok tę samą pracę w zdaniu.
def tytul_miejsca(m: dict) -> str:
    """Tytuł miejsca do poprawy: nazwa procesu z listy Czujki, a gdy czynność brzmi inaczej, „, czyli CZYNNOŚĆ”."""
    nazwa = str(m.get("proces") or "").strip()
    if not nazwa:
        return f"**Obszar {m['obszar']}**"
    co = str(m.get("w_zdaniu") or "").strip()
    if co and not co.startswith("proces „") and bez_ogonkow(co).lower() != bez_ogonkow(nazwa).lower():
        return f"**{_wielka(nazwa)}**, czyli {co}"
    return f"**{_wielka(nazwa)}**"


# Test czytelnika 0.1.27 (CZYT-0127-J128): „Trzy miejsca do poprawy” mówiły „nigdzie nie jest spisane, kto to robi …”
# także przy procesie opisanym częściowo. Zdanie mówi teraz, co już widać w plikach i czego temu procesowi brakuje.
RZECZY_OPISU = {"kto": "kto to robi", "jak": "jak to przebiega", "wynik": "po czym widać, że gotowe"}


def _lista_i(rzeczy: list[str]) -> str:
    """„a”, „a i b”, „a, b i c”."""
    rzeczy = [r for r in rzeczy if r]
    return rzeczy[0] if len(rzeczy) == 1 else ", ".join(rzeczy[:-1]) + " i " + rzeczy[-1] if rzeczy else ""


def zrodla_rzeczy(p: dict) -> dict[str, list[str]]:
    """Skąd Czujka zna każdą z trzech rzeczy opisu: {"pliki": [...], "program": [...], "rozmowa": [...],
    "brakuje": [...]}, w kolejności kto, jak, po czym widać. Recenzja 0.1.29: udział podnosi też odpowiedź z rozmowy
    startowej i z serii, więc samo `opis_z_plikow` dawało fałszywe zdanie o plikach."""
    sygnaly = p.get("opis_z_plikow") or {}
    z_rozmowy = _trojka_z_pol(set(p.get("pola_z_odpowiedzi") or []))
    wynik: dict[str, list[str]] = {"pliki": [], "program": [], "rozmowa": [], "brakuje": []}
    for k in TROJKA:
        if k in z_rozmowy:
            wynik["rozmowa"].append(RZECZY_OPISU[k])
        elif k in sygnaly:
            wynik["program" if (sygnaly[k] or {}).get("zrodlo") == "złącze" else "pliki"].append(RZECZY_OPISU[k])
        else:
            wynik["brakuje"].append(RZECZY_OPISU[k])
    return wynik


def brakujace_rzeczy(p: dict) -> tuple[list[str], list[str]]:
    """(rzeczy opisu, które Czujka już zna, rzeczy, których brakuje) w kolejności kto, jak, po czym widać."""
    z = zrodla_rzeczy(p)
    return z["pliki"] + z["program"] + z["rozmowa"], z["brakuje"]


def zdanie_braku(p: dict) -> tuple[str, str]:
    """(co widać, propozycja) dla miejsca do poprawy przy procesie ze śladem w plikach."""
    co = nk.co_w_zdaniu(p)
    pliki = odmiana(p["liczba_dowodow"], "pliku", "plikach", "plikach")
    z = zrodla_rzeczy(p)
    pelne = (f"Widzę to w {pliki}, ale nigdzie nie jest spisane, kto to robi, jak i po czym widać, że gotowe.",
             f"Opiszmy razem {co}: kto to robi, jak i po czym widać, że gotowe. Zapiszę to w jednym pliku.")
    if not float(p.get("udzial") or 0) > 0 or len(z["brakuje"]) == len(TROJKA):
        return pelne
    if len(z["pliki"]) == len(TROJKA):
        return (f"Widzę to w {pliki} i proces jest opisany częściowo: kto to robi, jak i po czym widać, że gotowe, "
                "widać tylko w pojedynczych wzmiankach, nie w jednym opisie tego procesu.",
                "Zbierzmy to razem w jeden opis: kto to robi, jak i po czym widać, że gotowe. Zapiszę go w jednym pliku.")
    czesci = []
    if z["pliki"]:
        czesci.append(f"{'w tym pliku' if p['liczba_dowodow'] == 1 else 'w plikach'} widać, {_lista_i(z['pliki'])}")
    if z["program"]:
        czesci.append(f"w podłączonym programie widać, {_lista_i(z['program'])}")
    if z["rozmowa"]:
        czesci.append(f"z naszej rozmowy wiem, {_lista_i(z['rozmowa'])}")
    znane = "; ".join(czesci)
    if not z["brakuje"]:
        return (f"Widzę to w {pliki} i proces jest opisany częściowo: {znane}, ale nie w jednym opisie tego procesu.",
                "Zbierzmy to razem w jeden opis. Zapiszę go w jednym pliku.")
    return (f"Widzę to w {pliki} i proces jest opisany częściowo: {znane}, ale brakuje tego, {_lista_i(z['brakuje'])}.",
            f"Dopiszmy razem, {_lista_i(z['brakuje'])}. Zapiszę to w jednym pliku.")


# Znaleziska z 14.11.2026 (wybór Mirka „go”): zanim cokolwiek zautomatyzujesz albo poprawisz, najpierw przez tydzień
# policz sprawy, czekanie i poprawki. Pierwszy krok każdego wzorca automatyzacji i każdego z trzech miejsc do poprawy.
PIERWSZY_KROK_POMIARU = "Przez tydzień policz sprawy, czekanie i poprawki."


def _ranga_obszarow(obszary_priorytet, procesy: list[dict]) -> dict[str, int]:
    """Mapa obszar_id -> ranga priorytetu (0 = główne ograniczenie firmy). Zachowuje kolejność listy."""
    kolejnosc: list[str] = []
    for oid in obszary_priorytet or ():
        if oid and oid not in kolejnosc:
            kolejnosc.append(oid)
    for p in procesy:
        if p.get("z_bolu") and p["obszar"] not in kolejnosc:
            kolejnosc.append(p["obszar"])
    return {oid: idx for idx, oid in enumerate(kolejnosc)}


def miejsca_do_poprawy(procesy: list[dict], pokr: dict, obszary_priorytet=None) -> list[dict]:
    nazwy_obszarow = {oid: o["nazwa"] for oid, o in pokr["obszary"].items()}
    ranga = _ranga_obszarow(obszary_priorytet, procesy)
    poza = len(ranga)
    """Trzy miejsca: najpierw procesy z głównego ograniczenia firmy i ślady bez opisu, potem obszary bez śladu."""
    miejsca = []
    slady = sorted(
        (p for p in procesy if p["status"] == SLAD),
        key=lambda p: (ranga.get(p["obszar"], poza), not p.get("z_bolu"), not p["kluczowy_na_start"], -p["liczba_dowodow"], p["id"]),
    )
    for p in slady[:MAKS_MIEJSC]:
        co = nk.co_w_zdaniu(p)
        if p.get("z_bolu"):
            co_widac = "Według naszej rozmowy to boli najbardziej."
        elif p["liczba_dowodow"]:
            co_widac = zdanie_braku(p)[0]
        else:
            co_widac = "Wiem o tym z rozmowy albo z podłączonego programu. W plikach nie ma opisu."
        if p.get("z_bolu") and p["liczba_dowodow"]:
            # Recenzja 0.1.29: to samo zdanie o brakach co bez bólu, żeby MAPA_FIRMY.md i mapa do pokazania się zgadzały.
            co_widac += " " + zdanie_braku(p)[0]
        miejsca.append({
            "rodzaj": "ślad bez opisu", "proces": p["nazwa"], "w_zdaniu": co,
            "obszar": nazwy_obszarow.get(p["obszar"], p["obszar"]),
            "co_widac": co_widac,
            # Recenzja 0.1.29, runda 2: także bez śladu w plikach propozycja nie prosi o rzecz, którą właściciel już podał.
            "propozycja": zdanie_braku(p)[1],
            "pierwszy_krok": PIERWSZY_KROK_POMIARU,
            "brakuje": (brakujace_rzeczy(p)[1] if float(p.get("udzial") or 0) > 0 else list(RZECZY_OPISU.values())),
            "typowa_luka": p["typowa_luka"], "dowod": p["dowody"],
        })
    if len(miejsca) < MAKS_MIEJSC:
        puste = sorted(
            ((oid, o) for oid, o in pokr["obszary"].items() if o["znane"] == 0 and o["slady"] == 0),
            key=lambda para: (-para[1]["wszystkie"], para[1]["nazwa"]),
        )
        for oid, o in puste[: MAKS_MIEJSC - len(miejsca)]:
            nazwy = [nk.co_w_zdaniu(p) for p in procesy if p["obszar"] == oid and p["kluczowy_na_start"]]
            miejsca.append({
                "rodzaj": "obszar bez śladu", "proces": None, "obszar": o["nazwa"],
                "co_widac": f"W plikach nie widzę nic z obszaru {o['nazwa']}.",
                "propozycja": "Powiedz, gdzie to się dzieje: w pliku, w programie albo u kogoś z zespołu."
                              + (f" Zacznijmy od jednej rzeczy: {nazwy[0]}." if nazwy else ""),
                "pierwszy_krok": PIERWSZY_KROK_POMIARU,
                "typowa_luka": "", "dowod": ["brak śladów w przejrzanych plikach"],
            })
    return miejsca


# Blok „Czego u Ciebie nie widać” (decyzja Mirka 12.10.2026: „brakuje np. u Ciebie procesu zbierania
# opinii po wdrożeniu albo dostarczeniu produktu”). Bez oceniania firmy, bez obietnic w godzinach
# i złotych, bez rekomendacji naszych produktów: tylko nazwa procesu i zdanie `po_co` z katalogu.
NAGLOWEK_NIEWIDOCZNYCH = "Czego u Ciebie nie widać"
WSTEP_NIEWIDOCZNYCH = ("To rzeczy do sprawdzenia, nie braki. Nie widzę ich w plikach ani w naszej rozmowie. "
                       "Jeśli którąś robicie, powiedz, gdzie to się dzieje, a dopiszę ją do mapy. "
                       "Jeśli nie, wystarczy odpowiedzieć „nie prowadzimy”.")


# Twoje procesy spoza listy (Mirek 13.10.2026: „mieliśmy dodać w chuj procesów, aby Czujka szukała”). Mapa liczy
# procent wyłącznie z typowych procesów katalogu, ale firma ma też własne: Czujka pokazuje je osobną grupą z dowodem
# plik:linia. Ten sam mechanizm co kandydaci do katalogu u nas (`czujka_kandydaci.py`): proces opisany w plikach albo
# konfiguracji asystenta, którego nie ma w katalogu. Tylko z opisem, kto i jak, albo z automatem w harmonogramie.
# Nie wchodzą do mianownika procentu, bo procent zostaje miarą typowych procesów.
# Mirek 13.10.2026: „co to znaczy spoza listy? Jakiej listy?”. Użytkownik nie zna katalogu, więc w tekstach dla niego
# nie ma słowa „lista” w tym znaczeniu.
NAGLOWEK_DO_POTWIERDZENIA = "Znalezione w plikach, do potwierdzenia"
WSTEP_DO_POTWIERDZENIA = ("Czujka znalazła opis tych procesów w Twoich plikach, ale pliki nazywają je po swojemu. "
                          "Liczą się do procentu, gdy potwierdzisz je w rozmowie z Czujką.")
# Mirek 20.10.2026: „40 ponad te 73, tylko w Twojej firmie” i „40 Waszych procesów spoza typowej listy” były dla niego
# niezrozumiałe, a „tylko Twoja firma” nieprawdziwe (inne firmy też je mają). Mówimy: nowe procesy, których Czujka
# wcześniej nie znała.
NAGLOWEK_SPOZA_LISTY = "Nowe procesy, których Czujka wcześniej nie znała"
WSTEP_SPOZA_LISTY = "Nie było ich na liście Czujki. Czujka znalazła je w Twoich plikach."
MAKS_SPOZA_LISTY = 60
MAKS_SPOZA_LISTY_NA_EKRANIE = 12
# Skill, polecenie i agent asystenta opisują pracę; reguła asystenta to zwykle zasada, nie proces.
KONFIG_PROCESU_RE = re.compile(r"(^|/)(skills/[^/]+/skill\.md|commands/[^/]+\.md|agents/[^/]+\.md)$")
# Dokument nazwany procesem, procedurą albo runbookiem („processing” to nie proces). Bez audytów, treści maili,
# indeksów i plików pomocniczych skilla: to raporty i materiały, nie opisy pracy.
PROCEDURA_SPOZA_RE = re.compile(r"(proces(?!sing)|runbook|procedur|checklist|czeklist|instrukcj|playbook|(^|/)sop\b|(^|/)jak[-_ ])")
POMIN_SPOZA_RE = re.compile(r"(audyt|audit|(^|/)[^/]*content[^/]*/|(^|/)index\.md$|(^|/)skills/[^/]+/(?!skill\.md$))")
OGOLNE_NAGLOWKI = {"proces", "opis", "cel", "kroki", "setup", "przeglad", "overview", "wstep", "instrukcja", "zasady"}
# Porządki listy (lider 13.10.2026: 93 pozycje na naszym folderze wyglądały jak liczenie każdego skilla i automatu).
# Narzędzia techniczne, testy, bramki jakości, monitoring i diagnostyka to nie procesy firmy; sprawdzamy nazwę, nazwę
# pliku i opis skilla. Dokument z datą w tytule to jednorazowy plan albo raport, nie powtarzalny proces.
TECHNICZNE_RE = re.compile(
    r"(\btest|lint|debug|diagnost|health|zdrowi[ae] automat|hygien|higien|\bdisk\b|cleanup|sprzatani|durable|runner"
    r"|probe|drift|parity|stale|worktree|governance|\bgit\b|\bpr\b|pull request|contributor|release|deploy|pipeline"
    r"|\bci\b|\bbuild\b|migrat|migrac|canonical|schema|infra|serverless|\baws\b|\bami\b|terraform|\bdns\b|\bssl\b"
    r"|cache|embed|reconcil|observer|watch|monitor|alarm|alert|guard|\bgate\b|bramk|quality|review|audit|audyt"
    r"|codebase|architect|refactor|\bsetup\b|install|instalac|frontend|design system|\bimage|\bimg\b|\bloop\b"
    r"|niezawodn|reliability|security|bezpieczenstw|rescue|shadow|pilot|dashboard|proof|\bprod\b|czujk|codex"
    r"|kompilator|\bagent(ow|ów)? ai\b)")
DATA_W_NAZWIE_RE = re.compile(r"(\d{1,2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2}|\b(styczen|luty|marzec|kwiecien|maj|czerwiec"
                              r"|lipiec|sierpien|wrzesien|pazdziernik|listopad|grudzien) \d{4}|\bw\d{2}\b)")
# Słowa częstotliwości i rodzaju dokumentu nie odróżniają procesów: „raport dzienny” i „raport tygodniowy” z jednego
# automatu to jeden proces, „SALES_CAMPAIGN_SEND_RUNBOOK” w dwóch folderach też.
SLOWA_WARIANTU = {"daily", "hourly", "weekly", "monthly", "nightly", "dzienny", "dzienna", "tygodniowy", "tygodniowa",
                  "miesieczny", "miesieczna", "codzienny", "codzienna", "poniedzialek", "run", "job", "runbook",
                  "checklist", "checklista", "playbook", "process", "proces", "procedura", "procedure", "v1", "v2"}
MAKS_DOWODOW_SPOZA = 5
# Nazwa do pokazania właścicielowi (lider 13.10.2026: „3 taski”, „Pulse”, „Ads last day delivery runbook”,
# „Application decision”, „Social weekly” to nazwy plików, nie procesy). Proces pokazujemy z nazwy tylko, gdy nazwa
# jest polskim opisem czynności, ma co najmniej trzy słowa i nie jest techniczna. Pozostałe liczymy w linii
# „I jeszcze N procesów do nazwania przy „Szukaj dalej””; nazwę z dowodów nadaje agent obszaru.
ANGIELSKIE = {
    "the", "and", "of", "for", "to", "with", "in", "on", "an", "by", "from", "how", "all", "daily", "hourly", "weekly",
    "monthly", "nightly", "runbook", "process", "checklist", "playbook", "review", "report", "send", "sends", "sales",
    "sale", "ads", "last", "day", "delivery", "decision", "application", "social", "auto", "import", "knowledge",
    "mail", "source", "expansion", "pulse", "status", "desk", "meta", "cmo", "cso", "lab", "club", "deal", "simulator",
    "synthetic", "audience", "live", "event", "offline", "talking", "head", "campaign", "venture", "human", "excluded",
    "transcripts", "board", "autonomy", "scheduled", "run", "notes", "digest", "reply", "assemble", "graphics",
    "research", "task", "tasks", "taski", "design", "improve", "guide", "flow", "workflow", "update", "sync", "check",
    "team", "cloud", "concierge", "story", "starter", "global", "set", "owner", "command", "customer", "journey",
    "handoff", "plan", "planner", "manager", "tool", "tools", "skill", "skills", "agent", "agents", "loop", "job",
    "lista", "list", "weekly", "new", "post", "posts", "content", "ops",
}
PREFIKS_RODZAJU_RE = re.compile(r"^(runbook|checklista|checklist|czeklista|procedura|procedury|protokol|playbook|instrukcja)"
                                r"\s*[:,]\s*", re.IGNORECASE)
MIN_SLOW_NAZWY = 3
RODZAJE_DOKUMENTU = {"checklista", "checklisty", "czeklista", "checklist", "runbook", "wzorzec", "procedura", "procedury",
                     "protokol", "playbook", "instrukcja", "szablon", "dokument", "notatka"}
HARMONOGRAM_RE = re.compile(r"^\s*(schedule\s*:|-?\s*cron\s*:)")
WORKFLOW_NAZWA_RE = re.compile(r"^name\s*:\s*[\"']?([^\"'#]{3,80})")
FRONTMATTER_NAZWA_RE = re.compile(r"^name\s*:\s*[\"']?([^\"'#]{2,80})")
