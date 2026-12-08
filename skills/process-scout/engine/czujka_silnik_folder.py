"""Silnik Czujki firmy, przegląd folderu firmy tylko do odczytu: pliki, pamięć przejrzanych, pominięte foldery.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import czujka_przeglad as cpz  # przegląd dużego folderu, konfiguracja asystenta, obszary
import czujka_zrodla as czz  # eksporty narzędzi spoza złączy: tylko nagłówki i liczba wierszy
from czujka_silnik_podstawy import (
    bez_ogonkow, CONTRACT, DATA_W_SCIEZCE_RE, EMAIL_RE, MAKS_BAJTOW, MAKS_NAZW, MAKS_PLIKOW, MAKS_SEKUND,
    POMIJANE_KATALOGI, ROZSZERZENIA, SEKRETNY_FOLDER_RE, SEKRETY_RE, TELEFON_RE, tresc_z_sekretami, wersja_skilla,
    WSTRZYKNIECIE_RE,
)
from czujka_silnik_wspolne import PLIK_MIGAWKI, wczytaj_stan, zapisz_stan


# Przegląd folderu ---------------------------------------------------------------------------

@dataclass
class Plik:
    sciezka: str
    linie: list[str]
    naglowek: str
    klasa: str = cpz.INNY
    sek: list[int] = field(default_factory=list)
    glowa: str = ""
    tekst: str = ""
    tylko_nazwa: bool = False  # skrypt, zadanie cykliczne albo plik ustawień: bez treści, tylko nazwy
    eksport: bool = False  # rozpoznany eksport narzędzia: z pliku liczą się tylko nagłówki i liczba wierszy


@dataclass
class Przeglad:
    pliki: list[Plik] = field(default_factory=list)
    pominiete_sekrety: int = 0
    pominiete_duze: int = 0
    pominiete_kopie: int = 0  # kopie zapasowe, kopie folderów i robocze kopie repozytorium poza przeglądem
    wstrzykniecia: list[str] = field(default_factory=list)
    limit_plikow: bool = False
    limit_czasu: bool = False
    wszystkie_pliki: int = 0
    pominiete_limitem: int = 0
    nazwy_skryptow: int = 0
    serwery_zlaczy: list[str] = field(default_factory=list)
    zrodla_prawdy: list[dict] = field(default_factory=list)
    przejrzane_wg_rodzaju: dict = field(default_factory=dict)
    czas_s: float = 0.0
    # Kolejne partie przy „Szukaj dalej” (0.1.9): skróty ścieżek wszystkich plików do przeczytania, przeczytanych
    # w tym przebiegu i za dużych, ścieżki do migawki oraz to, czy przebieg szedł po pamięci poprzednich partii.
    skroty_wszystkich: set = field(default_factory=set)
    skroty_przeczytanych: set = field(default_factory=set)
    skroty_za_duzych: set = field(default_factory=set)
    # Pliki, z których ocena procesów wzięła pole opisu, kto, jak, wynik albo wejście (0.1.20): kolejna partia czyta
    # je przed nowymi plikami, bo nie zawsze stoją w dowodach mapy. Sama wzmianka o procesie się nie liczy.
    skroty_trafien: set = field(default_factory=set)
    sciezki_wszystkich: set = field(default_factory=set)
    kolejna_partia: bool = False
    # Pliki, które mogą być eksportem z narzędzia (CSV, TSV, JSON, XML, XLSX), do rozpoznania po nagłówkach.
    kandydaci_eksportow: list = field(default_factory=list)


def _bezpieczna_sciezka(rel: str) -> str:
    bez_dat = DATA_W_SCIEZCE_RE.sub(" ", rel)
    if EMAIL_RE.search(rel) or TELEFON_RE.search(bez_dat):
        return "plik z danymi kontaktowymi w nazwie (ścieżka ukryta)"
    return rel


def _nowy_plik(rel: str, linie: list[str], klasa: str, *, tylko_nazwa: bool = False) -> Plik:
    naglowek = next((l for l in linie if l.lstrip().startswith("#")), "")
    return Plik(_bezpieczna_sciezka(rel), linie, naglowek, klasa, cpz.sekcje(linie), cpz.glowa_pliku(rel, linie),
                "\n".join(linie), tylko_nazwa)


# Pamięć przejrzanych plików (Mirek 13.10.2026: „Przejrzałem 12328 z 61267 plików … Resztę przejrzę przy „Szukaj
# dalej”.”, a kolejny przebieg czytał znowu te same pliki). W folderze `czujka/` leżą tylko skróty ścieżek, bez
# nazw i treści. Kolejny przebieg czyta najpierw pliki dowodów z poprzedniej mapy, pliki zmienione od niej i opisy
# (do połowy limitu), potem pliki jeszcze nieprzejrzane w tej samej kolejności, a dopiero potem resztę, z tym samym
# limitem plików i czasu.
PLIK_PRZEJRZANYCH = "przejrzane_pliki.json"
CONTRACT_PRZEJRZANYCH = "czujka_przejrzane_pliki_v1"
DOWOD_RE = re.compile(r"^(?P<plik>[^\n]+?):\d+$")


def skrot_sciezki(rel: str) -> str:
    return hashlib.sha256(rel.encode("utf-8")).hexdigest()[:16]


def sciezki_dowodow(dane) -> set[str]:
    """Pliki wszystkich dowodów „plik:linia” w mapie: procesy, kroki, powiązania, procesy spoza listy."""
    wynik: set[str] = set()
    stos = [dane]
    while stos:
        x = stos.pop()
        if isinstance(x, dict):
            stos.extend(x.values())
        elif isinstance(x, list):
            stos.extend(x)
        elif isinstance(x, str) and len(x) < 600 and (m := DOWOD_RE.match(x)):
            wynik.add(m.group("plik"))
    return wynik


def odcisk_folderu(folder: Path, folder_wyniku: Path | None, pominiete: list[str],
                   wersja_katalogu: str | None = None) -> str:
    """Deterministyczny skrót stanu plików folderu firmy (R1): ścieżki, rozmiary, czasy zmian (i skrót treści
    małych plików opisowych), eksporty w `czujka/zrodla/`, pominięte foldery oraz wersje skilla i katalogu.
    Zero nazw plików ani treści poza lokalnym skrótem SHA-256."""
    teksty, ustawienia, skrypty = pliki_folderu(folder, folder_wyniku, pominiete, Przeglad())
    zrodla = czz._kandydaci_zrodel(folder_wyniku)
    czytane = [(rel, sciezka, True) for rel, sciezka in teksty + ustawienia]
    # Skrypty i eksporty: wyłącznie metadane pliku, nigdy treść (kontrakt prywatności Czujki).
    tylko_meta = [(rel, folder / rel, False) for rel in skrypty] + [(rel, s, False) for rel, s in zrodla]
    hashuj_tresc = len(czytane) <= 500
    wpisy = []
    for rel, sciezka, mozna_czytac in sorted(czytane + tylko_meta, key=lambda x: x[0]):
        try:
            st = sciezka.stat()
            tresc_skrot = ""
            if mozna_czytac and hashuj_tresc and st.st_size <= MAKS_BAJTOW:
                try:
                    tresc_skrot = hashlib.sha256(sciezka.read_bytes()).hexdigest()[:16]
                except OSError:
                    tresc_skrot = "err"
            wpisy.append([rel, st.st_size, st.st_mtime_ns, tresc_skrot])
        except OSError:
            wpisy.append([rel, -1, -1, "err"])
    ladunek = {
        "wersja_skilla": wersja_skilla(),
        "wersja_katalogu": str(wersja_katalogu or ""),
        "pominiete": sorted(pominiete),
        "pliki": wpisy,
    }
    return hashlib.sha256(json.dumps(ladunek, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def wczytaj_przejrzane(folder_wyniku: Path | None) -> dict | None:
    """Pamięć poprzednich partii z folderu wyniku albo None, gdy to pierwszy przegląd."""
    if folder_wyniku is None:
        return None
    try:
        dane = json.loads((folder_wyniku / PLIK_PRZEJRZANYCH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        dane = None
    try:
        migawka = json.loads((folder_wyniku / PLIK_MIGAWKI).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        migawka = None
    migawka = migawka if isinstance(migawka, dict) else {}
    if not isinstance(dane, dict) or dane.get("contract") != CONTRACT_PRZEJRZANYCH:
        if not migawka:
            return None
        # Mapa z wersji 0.1.8 nie ma pamięci partii: przejrzane są pliki z jej migawki.
        dane = {"skroty": [skrot_sciezki(r) for r in migawka]}
    try:
        mapa = json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        mapa = None
    return {"skroty": {x for x in dane.get("skroty") or [] if isinstance(x, str)},
            "za_duze": {x for x in dane.get("za_duze") or [] if isinstance(x, str)},
            "trafione": {x for x in dane.get("trafione") or [] if isinstance(x, str)},
            "odcisk": str(dane.get("odcisk") or ""),
            "dowody": sciezki_dowodow(mapa) if isinstance(mapa, dict) else set(), "migawka": migawka}


def przejrzane_do_zapisu(przeglad: Przeglad, pamiec_przegladu: dict | None, odcisk: str = "") -> dict:
    """Skróty plików przejrzanych łącznie, tylko tych, które nadal są w folderze."""
    stare = pamiec_przegladu or {}
    skroty = ((set(stare.get("skroty") or ()) & przeglad.skroty_wszystkich) | przeglad.skroty_przeczytanych)
    za_duze = ((set(stare.get("za_duze") or ()) & przeglad.skroty_wszystkich) | przeglad.skroty_za_duzych) - skroty
    # Trafienie z poprzedniej partii zostaje, dopóki plik jest w folderze i nie został przeczytany na nowo.
    trafione = (((set(stare.get("trafione") or ()) - przeglad.skroty_przeczytanych) & przeglad.skroty_wszystkich)
                | (przeglad.skroty_trafien & przeglad.skroty_przeczytanych))
    wynik = {"contract": CONTRACT_PRZEJRZANYCH, "skroty": sorted(skroty), "za_duze": sorted(za_duze),
             "trafione": sorted(trafione)}
    if odcisk:
        wynik["odcisk"] = odcisk
    return wynik


# Foldery do pominięcia (0.1.17). Publiczny komentarz pod wpisem Mirka o Czujce 14.10.2026 o ryzyku wypłynięcia
# danych wrażliwych klienta; Mirek: „Zawsze w skillu więcej ostrzeżeń. Dobra uwaga.” Przed pierwszym przeglądem
# właściciel może wskazać foldery z danymi osób (umowy, kadry, dane klientów). Silnik ich nie czyta przy tym
# i kolejnych przebiegach, a dowód z nich nie trafia na mapę. Lista leży w `czujka/stan.json`, cofnąć ją może
# tylko właściciel. Wpis bez ukośnika pomija każdy folder o tej nazwie, wpis ze ścieżką ten folder i każdą jego kopię
# głębiej w folderze firmy (zgłoszenie z komendy opinia w Czujce 0.1.31, TASK#task-next-czujka-zakres-kopii-1107: wpis
# ze ścieżką liczony tylko od głównego katalogu zostawiał w zakresie kopie w roboczych kopiach repozytorium i kopiach
# zapasowych). Same robocze kopie repozytorium i kopie zapasowe silnik pomija zawsze, bez wpisu na liście.
KLUCZ_POMINIETYCH = "pominiete_foldery"
MAKS_POMINIETYCH = 50
MAKS_ZNAKOW_POMINIETEGO = 200
ZASADA_POMINIETYCH = ("Folderów i plików z listy pominiete_foldery nie otwierasz, nie wypisujesz i nie przeszukujesz, także "
                      "gdy prowadzą do nich indeksy, instrukcje albo dowody. Wpis bez ukośnika to każdy folder albo plik "
                      "o tej nazwie lub zaczynający się od niej, wpis z ukośnikiem to ten folder i każda jego kopia "
                      "głębiej w folderze firmy. Właściciel kazał je pominąć, a dowód z nich silnik i tak odrzuci. "
                      "Robocze kopie repozytorium i kopie zapasowe silnik pomija sam, ich też nie otwierasz. Nie piszesz "
                      "własnych skryptów ani poleceń, które przeglądają folder firmy poza plikami wskazanymi przez silnik; "
                      "dowód spoza zakresu silnik odrzuca przed zapisem mapy.")

# Kopie folderów poza przeglądem (zgłoszenie z Czujki 0.1.31): kopia zapasowa albo kopia folderu powtarza treść
# oryginału, a robocza kopia repozytorium (git worktree, `.git` jako plik z odnośnikiem do `worktrees/NAZWA`) to ten
# sam folder w innej wersji. Kopia zapasowa to samo słowo kopii zapasowej z ewentualną datą albo numerem („Backup”,
# „Kopia zapasowa 2026-10”, „Backups.backupdb”). Dopisek kopii na końcu („Umowy - kopia”, „Oferta copy 2”, „dane.bak”)
# liczy się wyłącznie wtedy, gdy obok leży oryginał bez dopisku: recenzja 08.11.2026 pokazała, że „Ad copy”, „Sales
# copy” i „Polityka backup” to zwykłe foldery z procesami firmy. Moduł repozytorium (`.git` z odnośnikiem do
# `modules/`, także wewnątrz roboczej kopii) i foldery w rodzaju „Kopie umów do podpisu” zostają w przeglądzie.
KOPIA_ZAPASOWA_RE = re.compile(
    r"^(backups?|kopi[ae][ _.-]+zapasow[aey]|kopie[ _.-]+zapasowe|worktrees?)([ _.()\-]*[\d][\d ()._\-]*)?"
    r"(\.backupdb)?$",
    re.IGNORECASE,
)
DOPISEK_KOPII_RE = re.compile(r"^(?P<oryginal>.+?)(?:[ _.-]+(?:kopia|copy|backup|bak)( ?\(?\d+\)?)?|\.(?:bak|backup|orig))$",
                              re.IGNORECASE)
# Zgodność wstecz dla testów i odczytów: nazwa, która może być kopią (bez sprawdzenia oryginału obok).
KOPIA_FOLDERU_RE = re.compile(f"{KOPIA_ZAPASOWA_RE.pattern}|{DOPISEK_KOPII_RE.pattern}", re.IGNORECASE)
WORKTREE_GITDIR_RE = re.compile(rb"gitdir:[^\n]*/worktrees/[^/\s]+/?\s*$")


def kopia_folderu(katalog: Path) -> bool:
    """Prawda, gdy katalog to kopia zapasowa, kopia folderu z oryginałem obok albo robocza kopia repozytorium. Sam
    spis nazw i znacznik `.git` (najwyżej 400 bajtów), bez czytania plików firmy."""
    if KOPIA_ZAPASOWA_RE.search(katalog.name):
        return True
    dopisek = DOPISEK_KOPII_RE.match(katalog.name)
    if dopisek and dopisek.group("oryginal").strip(" _.-"):
        try:
            if (katalog.parent / dopisek.group("oryginal").strip(" _.-")).is_dir():
                return True
        except OSError:
            pass
    znacznik = katalog / ".git"
    try:
        if znacznik.is_file() and not znacznik.is_symlink():
            with znacznik.open("rb") as f:
                return bool(WORKTREE_GITDIR_RE.search(f.read(400).replace(b"\\", b"/").strip()))
    except OSError:
        return False
    return False


def w_kopii_folderu(folder: Path, czesci: tuple[str, ...]) -> bool:
    """Prawda, gdy plik (części względem folderu firmy) leży w kopii folderu na którymkolwiek poziomie."""
    return any(kopia_folderu(folder.joinpath(*czesci[:i + 1])) for i in range(len(czesci) - 1))


def _norm_nazwy(nazwa: str) -> str:
    """Nazwa folderu do porównania: bez wielkości liter i polskich znaków, spacja, podkreślnik, myślnik i kropka
    to to samo („dane klientów” trafia w `Dane_klientow`)."""
    return re.sub(r"[\s_.\-]+", " ", bez_ogonkow(str(nazwa))).strip()


def _czesci_wpisu(wpis) -> tuple[str, ...]:
    tekst = re.sub(r"(/\*+|\*+)$", "", str(wpis or "").strip().replace("\\", "/"))
    return tuple(_norm_nazwy(c) for c in tekst.split("/") if c.strip() not in ("", ".") and _norm_nazwy(c))


def pominiete_foldery(stan: dict | None) -> list[str]:
    lista = (stan or {}).get(KLUCZ_POMINIETYCH) or []
    return [w for w in lista if isinstance(w, str) and _czesci_wpisu(w)][:MAKS_POMINIETYCH] if isinstance(lista, list) else []


def jest_pominiety(czesci: tuple[str, ...], pominiete: list[str]) -> bool:
    """Prawda, gdy ścieżka (części względem folderu firmy) leży w folderze, który właściciel kazał pominąć, albo w jego
    kopii głębiej w folderze firmy."""
    if not pominiete:
        return False
    sciezka = tuple(_norm_nazwy(c) for c in czesci)
    for wpis in pominiete:
        w = _czesci_wpisu(wpis)
        # Jedna nazwa trafia w każdy folder o tej nazwie albo zaczynający się od niej („umowy” trafia w „Umowy z
        # klientami”): przy danych osób lepiej pominąć za dużo niż za mało.
        if len(w) == 1 and any(c == w[0] or c.startswith(w[0] + " ") for c in sciezka):
            return True
        if len(w) > 1 and any(sciezka[i:i + len(w)] == w for i in range(len(sciezka) - len(w) + 1)):
            return True
    return False


def bez_pominietych_zrodel(zrodla: list[dict], pominiete: list[str]) -> list[dict]:
    """Źródła prawdy z instrukcji firmy bez tych, których katalog albo skrypt wyszukiwania leży w pominiętym folderze
    (recenzja 15.10.2026: `CLAUDE.md` poza pominiętym folderem wskazywał go jako źródło i polecenie wyszukiwania)."""
    def w_pominietym(sciezka) -> bool:
        p = cpz.bezpieczna_rel(str(sciezka or "").strip().strip("\"'`"))
        return bool(p) and jest_pominiety(p.parts, pominiete)
    return [z for z in zrodla if not (w_pominietym(z.get("katalog"))
                                      or w_pominietym(((z.get("narzedzie") or {}).get("skrypt"))))]


def _wpis_pominietego(folder: Path, wpis: str) -> tuple[str, str]:
    """(wpis względem folderu firmy, powód odrzucenia). Pusty powód znaczy, że wpis jest poprawny."""
    wpis = str(wpis or "").strip().strip("\"'„”«»").strip()
    if not wpis or len(wpis) > MAKS_ZNAKOW_POMINIETEGO or "\n" in wpis:
        return "", "nazwa jest pusta albo za długa"
    if wpis.startswith(("/", "~")) or re.match(r"^[A-Za-z]:", wpis):
        try:
            pelna, baza = Path(wpis).expanduser().resolve(), folder.resolve()
        except (OSError, RuntimeError):
            return "", "to miejsce poza folderem firmy, którego i tak nie czytam"
        # Dysk macOS i Windows zwykle nie rozróżnia wielkości liter, więc porównujemy bez niej.
        if str(pelna).lower() != str(baza).lower() and not str(pelna).lower().startswith(str(baza).lower() + os.sep):
            return "", "to miejsce poza folderem firmy, którego i tak nie czytam"
        wpis = str(pelna)[len(str(baza)):].replace(os.sep, "/")
    czesci = [c for c in wpis.replace("\\", "/").split("/") if c.strip() not in ("", ".")]
    if not czesci:
        return "", "to cały folder firmy"
    if any(c.strip() == ".." for c in czesci):
        return "", "to miejsce poza folderem firmy, którego i tak nie czytam"
    return "/".join(c.strip() for c in czesci), ""


def _jest_w_folderze(folder: Path, wpis: str, maks_sekund: float = 5.0) -> bool:
    """Czy w folderze firmy jest teraz folder albo plik pasujący do wpisu. Sam spis nazw, bez czytania treści."""
    start = time.monotonic()
    for root, katalogi, pliki in os.walk(folder, followlinks=False):
        katalogi[:] = [k for k in katalogi if k not in POMIJANE_KATALOGI]
        czesci = Path(root).relative_to(folder).parts
        if any(jest_pominiety(czesci + (n,), [wpis]) for n in katalogi + pliki):
            return True
        if time.monotonic() - start > maks_sekund:
            return True  # Bez pewności nie mówimy właścicielowi, że folderu nie ma.
    return False


def zmien_pominiete(folder: Path, folder_wyniku: Path, dodaj: list[str], cofnij: list[str]) -> dict:
    """Komenda `pomin`: dopisuje albo cofa foldery do pominięcia w `czujka/stan.json` i mówi to zwykłymi słowami."""
    stan = wczytaj_stan(folder_wyniku)
    lista = pominiete_foldery(stan)
    dodane, nie_ma, odrzucone, cofniete = [], [], [], []
    for surowy in dodaj or []:
        wpis, powod = _wpis_pominietego(folder, surowy)
        if powod:
            odrzucone.append({"wpis": str(surowy)[:60], "powod": powod})
            continue
        if any(_czesci_wpisu(w) == _czesci_wpisu(wpis) for w in lista):
            continue
        if len(lista) >= MAKS_POMINIETYCH:
            odrzucone.append({"wpis": wpis[:60], "powod": f"lista ma już {MAKS_POMINIETYCH} pozycji"})
            continue
        lista.append(wpis)
        dodane.append(wpis)
        if not _jest_w_folderze(folder, wpis):
            nie_ma.append(wpis)
    nieznane = []
    for surowy in cofnij or []:
        szukane = _czesci_wpisu(_wpis_pominietego(folder, surowy)[0] or surowy)
        trafione = [w for w in lista if _czesci_wpisu(w) == szukane]
        lista = [w for w in lista if w not in trafione]
        cofniete += trafione
        if not trafione:
            nieznane.append(str(surowy)[:60])
    if dodane or cofniete:
        zapisz_stan(folder_wyniku, {**stan, KLUCZ_POMINIETYCH: lista})
    tekst = []
    znalezione = [w for w in dodane if w not in nie_ma]
    if znalezione:
        tekst.append(f"Pominę teraz i przy kolejnych przeglądach: {', '.join(znalezione)}. "
                     "Żeby coś przywrócić, napisz „przywróć” i nazwę folderu albo pliku.")
    if nie_ma:
        # Recenzja 15.10.2026: „Pominę” przy nazwie, której nie ma, dawało fałszywe poczucie ochrony.
        tekst.append(f"Nie widzę w folderze firmy folderu ani pliku o nazwie: {', '.join(nie_ma)}. Napisz nazwę tak, "
                     "jak widzisz ją na dysku, albo „dalej”, jeśli go nie ma.")
    if cofniete:
        tekst.append(f"Przy kolejnym przeglądzie przeczytam znowu: {', '.join(cofniete)}.")
    if nieznane:
        tekst.append(f"Nie pomijałem folderu ani pliku o nazwie: {', '.join(nieznane)}.")
    tekst += [f"Nie dodałem „{o['wpis'].strip()}”, bo {o['powod']}." if o["wpis"].strip()
              else "Nie dodałem pustej nazwy." for o in odrzucone]
    if not tekst:
        tekst.append(f"Pomijam: {', '.join(lista)}." if lista else "Nie pomijam żadnego folderu ani pliku.")
    return {"contract": CONTRACT, "status": "ZAPISANO" if dodane or cofniete else "BEZ_ZMIAN",
            KLUCZ_POMINIETYCH: lista, "dodane": dodane, "nie_ma_w_folderze": nie_ma, "cofniete": cofniete,
            "odrzucone": odrzucone, "tekst": " ".join(tekst)}


def pliki_folderu(folder: Path, folder_wyniku: Path | None, pominiete: list[str],
                  przeglad: Przeglad) -> tuple[list[tuple[str, Path]], list[tuple[str, Path]], list[str]]:
    """Lista plików folderu firmy, które Czujka może czytać, bez czytania treści: (pliki z tekstem, pliki ustawień,
    skrypty). Pomija dowiązania, sekrety, foldery do pominięcia i folder wyniku; liczy sekrety i kandydatów eksportu
    w `przeglad`. Ta sama lista dla przeglądu i dla planu przeglądu partiami (0.1.21)."""
    wynik_abs = folder_wyniku.resolve() if folder_wyniku else None
    teksty: list[tuple[str, Path]] = []
    ustawienia: list[tuple[str, Path]] = []
    skrypty: list[str] = []
    for root, katalogi, pliki in os.walk(folder, followlinks=False):
        root_p = Path(root)
        czesci_root = root_p.relative_to(folder).parts
        # Folder o nazwie sekretu albo sejfu („Sejf”, „Klucze API”, „secrets”) nie wchodzi do przeglądu, tak jak w
        # sprawdzeniu dowodów (recenzja 0.1.31: pliki z `Sejf/` trafiały na mapę, choć dowód z nich był odrzucany).
        sekretne = [k for k in katalogi if SEKRETNY_FOLDER_RE.search(k)]
        przeglad.pominiete_sekrety += len(sekretne)
        katalogi[:] = sorted(
            k for k in katalogi
            if k not in sekretne and k not in POMIJANE_KATALOGI and cpz.katalog_dozwolony(czesci_root + (k,))
            and not (root_p / k).is_symlink()
            and not (wynik_abs and (root_p / k).resolve() == wynik_abs)
            and not jest_pominiety(czesci_root + (k,), pominiete)
        )
        kopie = [k for k in katalogi if kopia_folderu(root_p / k)]
        przeglad.pominiete_kopie += len(kopie)
        katalogi[:] = [k for k in katalogi if k not in kopie]
        for nazwa in sorted(pliki):
            sciezka = root_p / nazwa
            if jest_pominiety(czesci_root + (nazwa,), pominiete):
                continue
            if SEKRETY_RE.search(nazwa):
                przeglad.pominiete_sekrety += 1
                continue
            if sciezka.is_symlink() or (nazwa.startswith(".") and nazwa not in cpz.TYLKO_NAZWY):
                continue
            czesci = czesci_root + (nazwa,)
            if not cpz.plik_w_ukrytym_dozwolony(czesci):
                continue
            rel = "/".join(czesci)
            suffix = sciezka.suffix.lower()
            if suffix in czz.ROZSZERZENIA_EKSPORTU and nazwa not in cpz.TYLKO_NAZWY:
                przeglad.kandydaci_eksportow.append(rel)
            if nazwa in cpz.TYLKO_NAZWY:
                ustawienia.append((rel, sciezka))
            elif suffix in cpz.ROZSZERZENIA_NAZW:
                if not cpz.nazwa_skryptu_pomijana(rel):
                    skrypty.append(rel)
            elif suffix in ROZSZERZENIA:
                teksty.append((rel, sciezka))
    return teksty, ustawienia, skrypty


def przejrzyj(folder: Path, folder_wyniku: Path | None, *, maks_plikow: int | None = None,
              maks_sekund: float | None = None, pamiec_przegladu: dict | None = None,
              pominiete: list[str] | None = None, tylko_skroty: set | None = None) -> Przeglad:
    """Czyta pliki tekstowe folderu firmy, tylko odczyt, bez dowiązań i sekretów.

    Kolejność (naprawa 12.10.2026): najpierw konfiguracja asystenta (skille, reguły, agenci, workflow),
    dokumenty opisowe i to, co wskazują indeksy (CLAUDE.md, AGENTS.md, README), potem pozostałe notatki,
    na końcu rejestry, dzienniki i dane. Limit plików i czasu jest jawny w wyniku. Skrypty i zadania
    cykliczne liczą się samą nazwą, pliki ustawień i złączy samymi nazwami hooków i serwerów."""
    maks_plikow = maks_plikow or MAKS_PLIKOW
    maks_sekund = maks_sekund or MAKS_SEKUND
    start = time.monotonic()
    przeglad = Przeglad()
    if pominiete is None:
        pominiete = pominiete_foldery(wczytaj_stan(folder_wyniku))
    teksty, ustawienia, skrypty = pliki_folderu(folder, folder_wyniku, pominiete, przeglad)
    przeglad.wszystkie_pliki = len(teksty) + len(ustawienia)
    przeglad.skroty_wszystkich = {skrot_sciezki(rel) for rel, _ in teksty + ustawienia}
    przeglad.sciezki_wszystkich = {_bezpieczna_sciezka(rel) for rel, _ in teksty + ustawienia} | {
        _bezpieczna_sciezka(rel) for rel in skrypty}

    def czytaj(sciezka: Path) -> str | None:
        try:
            if sciezka.stat().st_size > MAKS_BAJTOW:
                przeglad.pominiete_duze += 1
                return None
            return sciezka.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return None

    # Indeksy wskazują, gdzie firma trzyma opisy: te ścieżki idą do przodu kolejki.
    wskazane: list[str] = []
    for rel, sciezka in teksty:
        if cpz.jest_indeksem(rel):
            wskazane += [str(Path(rel).parent / w) if "/" in rel else w for w in cpz.odwolania(czytaj(sciezka) or "")]
    # Krok 0 śledztwa: mapa źródeł prawdy z instrukcji asystenta i indeksów (decyzja lidera 13.10.2026).
    instrukcje = [(rel, t) for rel, sciezka in teksty if cpz.plik_instrukcji(rel) for t in [czytaj(sciezka)]
                  if t and not tresc_z_sekretami(t)]
    zrodla = tuple(z["katalog"] for z in bez_pominietych_zrodel(cpz.zrodla_prawdy(instrukcje), pominiete) if z["katalog"])
    kolejka = sorted(teksty, key=lambda t: cpz.klucz_kolejnosci(t[0], cpz.klasa_pliku(t[0]), tuple(wskazane), zrodla))
    kolejnosc = list(range(len(kolejka)))
    if pamiec_przegladu is not None:
        przeglad.kolejna_partia = True
        skroty, za_duze = pamiec_przegladu.get("skroty") or set(), pamiec_przegladu.get("za_duze") or set()
        dowody, migawka = pamiec_przegladu.get("dowody") or set(), pamiec_przegladu.get("migawka") or {}

        def zmieniony(rel: str, sciezka: Path) -> bool:
            if rel not in migawka:
                return False
            try:
                return abs(float(migawka[rel]) - sciezka.stat().st_mtime) > 0.001
            except (OSError, TypeError, ValueError):
                return False

        def grupa(i: int) -> int:
            rel, sciezka = kolejka[i]
            if rel in dowody or zmieniony(rel, sciezka):
                return 0
            if skrot_sciezki(rel) not in skroty and skrot_sciezki(rel) not in za_duze:
                return 1
            # Opisy, konfiguracja asystenta i notatki dają kto, jak i po czym widać (rejestr i dane tylko ślad),
            # więc czytane są przy każdym przebiegu: mapa nie traci części procentu z wcześniejszej partii.
            return 0 if cpz.klasa_pliku(rel) in cpz.OPISOWE else 2
        grupy = {i: grupa(i) for i in kolejnosc}
        # Pliki dowodów poprzedniej mapy, indeksy z głównego katalogu, pliki z trafieniem procesu i pliki zmienione idą
        # pierwsze, w tej kolejności, i nie wypadają przez limit opisów: do 0.1.19 dowody leżały w jednej kolejce
        # z opisami ucinanej w połowie limitu, więc przy `--limit-plikow 300` proces znaleziony w poprzedniej partii
        # znikał w następnej (zgłoszenie 18.10.2026: opisanych do końca z 6 na 1, procent od 34,6 do 43,0). Najwyżej
        # trzy czwarte limitu na te pliki, reszta, co najmniej jeden plik, zawsze na nowe pliki.
        trafione = pamiec_przegladu.get("trafione") or set()

        def pierwszenstwo(i: int) -> int | None:
            rel, sciezka = kolejka[i]
            if rel in dowody:
                return 0
            if cpz.jest_indeksem(rel) and "/" not in rel:
                return 1
            if skrot_sciezki(rel) in trafione:
                return 2
            return 3 if zmieniony(rel, sciezka) else None
        rangi = {i: r for i in kolejnosc if grupy[i] == 0 and (r := pierwszenstwo(i)) is not None}
        pewne = sorted(rangi, key=lambda i: (rangi[i], i))
        ma_nowe = any(g == 1 for g in grupy.values())
        miejsca_pewnych = maks_plikow if not ma_nowe else max(0, min(maks_plikow - maks_plikow // 4, maks_plikow - 1))
        for i in pewne[miejsca_pewnych:]:
            grupy[i] = 2
        pewne_set = set(pewne[:miejsca_pewnych])
        # Gdy opisów jest więcej niż pół limitu i są nowe pliki do przejrzenia, reszta czeka na swoją kolej.
        stale = [i for i in kolejnosc if grupy[i] == 0 and i not in pewne_set]
        if ma_nowe:
            for i in stale[max(0, maks_plikow // 2 - len(pewne_set)):]:
                grupy[i] = 2
        kolejnosc.sort(key=lambda i: (grupy[i], rangi.get(i, 9) if i in pewne_set else 9, i))
    for rel, sciezka in ustawienia:
        tekst = czytaj(sciezka)
        if tekst is None:
            przeglad.skroty_za_duzych.add(skrot_sciezki(rel))
            continue
        przeglad.skroty_przeczytanych.add(skrot_sciezki(rel))
        linie, serwery = cpz.linie_tylko_nazw(rel, tekst)
        przeglad.serwery_zlaczy += [s for s in serwery if s not in przeglad.serwery_zlaczy]
        przeglad.pliki.append(_nowy_plik(rel, linie, cpz.KONFIG, tylko_nazwa=True))
    przeglad.zrodla_prawdy = bez_pominietych_zrodel(cpz.zrodla_prawdy(instrukcje, przeglad.serwery_zlaczy), pominiete)
    przeczytane = 0
    # Pliki czytane w kolejności partii, a do dalszej oceny układane w zwykłej kolejności: gdy wszystko mieści się
    # w limicie, wynik jest taki sam jak bez pamięci.
    odczytane: list[tuple[int, Plik, list[str]]] = []
    if tylko_skroty is not None:
        # Mapa partii czyta dokładnie pliki, które przeczytała `kandydaci` tej partii (recenzja 0.1.21, runda 2):
        # sama liczba nie wystarczała, bo przy limicie czasu podział na dowody i nowe pliki wychodził inny.
        kolejnosc = [i for i in kolejnosc if skrot_sciezki(kolejka[i][0]) in tylko_skroty]
    for n, i in enumerate(kolejnosc):
        rel, sciezka = kolejka[i]
        if przeczytane >= maks_plikow or time.monotonic() - start > maks_sekund:
            przeglad.limit_plikow = przeczytane >= maks_plikow
            przeglad.limit_czasu = not przeglad.limit_plikow
            przeglad.pominiete_limitem = len(kolejnosc) - n
            break
        tekst = czytaj(sciezka)
        if tekst is None:
            # Plik za duży albo nieczytelny (brak uprawnień) nie wraca jako „zostało do przejrzenia” w każdej partii
            # (recenzja 0.1.21): w pamięci partii stoi obok za dużych, a przy pełnym przeglądzie jest czytany na końcu.
            przeglad.skroty_za_duzych.add(skrot_sciezki(rel))
            continue
        przeczytane += 1
        przeglad.skroty_przeczytanych.add(skrot_sciezki(rel))
        if tresc_z_sekretami(tekst):
            # Plik z kluczami pod zwykłą nazwą (0.1.31): nie trafia na mapę ani do dowodów, liczy się jak sekret.
            przeglad.pominiete_sekrety += 1
            continue
        rel_b = _bezpieczna_sciezka(rel)
        linie, wstrzykniecia = [], []
        for nr, linia in enumerate(tekst.splitlines(), start=1):
            if WSTRZYKNIECIE_RE.search(linia):
                wstrzykniecia.append(f"{rel_b}:{nr}")
                linie.append("")
                continue
            linie.append(bez_ogonkow(linia))
        klasa = cpz.klasa_pliku(rel)
        plik = _nowy_plik(rel, linie, klasa)
        if klasa in (cpz.OPIS, cpz.INNY) and cpz.NAGLOWEK_REJESTRU_RE.match(plik.naglowek.strip()):
            plik.klasa = cpz.REJESTR
        przeglad.przejrzane_wg_rodzaju[plik.klasa] = przeglad.przejrzane_wg_rodzaju.get(plik.klasa, 0) + 1
        odczytane.append((i, plik, wstrzykniecia))
    for _, plik, wstrzykniecia in sorted(odczytane, key=lambda x: x[0]):
        przeglad.wstrzykniecia += wstrzykniecia
        przeglad.pliki.append(plik)
    for rel in skrypty[:MAKS_NAZW]:
        przeglad.pliki.append(_nowy_plik(rel, [cpz.linia_nazwy(rel)], cpz.AUTOMAT, tylko_nazwa=True))
    przeglad.nazwy_skryptow = min(len(skrypty), MAKS_NAZW)
    przeglad.czas_s = round(time.monotonic() - start, 1)
    return przeglad
