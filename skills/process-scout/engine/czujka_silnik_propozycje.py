"""Silnik Czujki firmy, odkrywanie powtarzalnych tematów spoza katalogu, przeliczenie mapy i procesy, których
firma nie prowadzi.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
import czujka_przeglad as cpz  # przegląd dużego folderu, konfiguracja asystenta, obszary
from czujka_silnik_podstawy import (
    bez_ogonkow, CONTRACT, DATA_W_SCIEZCE_RE, EMAIL_RE, FOLDER_WYNIKU, MAKS_NIEWIDOCZNYCH, NIEZNANY, odmiana, SLAD,
    slowa_procesu, TELEFON_RE, wczytaj_katalog, WSTRZYKNIECIE_RE, ZNANY,
)
from czujka_silnik_wspolne import (
    DOWOD_PLIKU_RE, jest_planem, KLUCZ_SERII, _krotki_tekst, liczba_do_nazwania, oznacz_do_potwierdzenia, RODZAJ_RZADKI,
    rodzaje_sladow, stan_serii, wczytaj_dobor, wczytaj_stan, _wielka, zapisz_stan, ZLACZA_APLIKACJI,
)
from czujka_silnik_folder import Plik, Przeglad
from czujka_silnik_krok import zastosuj_pamiec
from czujka_silnik_procesy import (
    _bez_rol, DATA_W_NAZWIE_RE, HARMONOGRAM_RE, MAKS_DOWODOW_SPOZA, MAKS_SPOZA_LISTY, miejsca_do_poprawy,
    _od_poczatku_slowa, pokrycie, _ranga_obszarow,
)
from czujka_silnik_rozmowa import wczytaj_wywiad
from czujka_silnik_spoza import _nazwa_procesu_z_pliku, _wspolny_poczatek, _zdaniem
from czujka_silnik_obszary import _czytaj_dowod, _rel_dowodu
from czujka_silnik_wzorce import gdzie_szukamy_dalej, podsumowanie, pokazane_dla_mapy
from czujka_silnik_mostki import odpowiedz_po_mapie
from czujka_silnik_html import ocen_test_autobusu, zapisz


# Silnik odkrywania nowych, powtarzalnych tematów poza katalogiem 100+ (polecenie Mirka 26.11.2026) ---------
# Wyłapuje powtarzalne tematy z plików, podfolderów, skryptów (wyłącznie nazwy plików), szablonów i harmonogramów,
# filtruje szum (pliki tymczasowe, cache, notatki jednorazowe, pojedyncze luźne pliki), deduplikuje względem całego
# katalogu 100+ i pyta właściciela jednym zdaniem: „Czy dodać ten temat jako stały proces na mapie?”.
PYTANIE_PROPOZYCJI_SPOZA = "Czy dodać ten temat jako stały proces na mapie?"
KLUCZ_ZATWIERDZONYCH_SPOZA = "zatwierdzone_spoza_katalogu"
KLUCZ_ODRZUCONYCH_PROPOZYCJI = "odrzucone_propozycje_spoza"
MAKS_PROPOZYCJI_SPOZA = 12
MIN_SLADOW_PROPOZYCJI = 2

SZUM_PROPOZYCJI_SCIEZKA_RE = re.compile(
    r"(^|/)(te?mp|cache|__pycache__|\.cache|node_modules|\.venv|venv|dist|build|logs?|backup|archiw\w*|archive"
    r"|drafts?|szkic\w*|brudnopis\w*|scratch|notatk\w*|luzn\w*|jednorazow\w*|test[ys]?|fixtures?|mocks?|demo"
    r"|examples?|przyklad\w*|kopi[ae]|copy|downloads?|pobrane|private|prywatn\w*|czujka)(/|$)"
)
SZUM_PROPOZYCJI_PLIK_RE = re.compile(
    r"(^|[/_ -])(tmp|temp|cache|draft|szkic|brudnopis|notatk\w*|luzn\w*|jednorazow\w*|todo|pomysl\w*|idea\w*"
    r"|scratch|kopi[ae]|copy|sample|example|przyklad\w*|mock|fixture|test\w*|spec|debug|backup)([/_ .-]|$)"
    r"|\.(tmp|bak|swp|log|pyc|lock|cache)$"
)
SZUM_TECHNICZNY_PROPOZYCJI_RE = re.compile(
    r"(\btest\w*|\blint|\bdebug|diagnost|hygien|higien|cleanup|sprzatani|worktree|\bgit\b|\bpr\b|pull request"
    r"|deploy|pipeline|\bci\b|\bbuild\b|terraform|serverless|pytest|mypy|ruff|eslint|webpack|docker|kube)"
)
SZUM_PROPOZYCJI_TOKENY = {
    "docs", "doc", "pliki", "files", "folder", "skrypty", "scripts", "skrypt", "script",
    "szablony", "templates", "template", "szablon", "wzor", "wzory", "procedury", "procesy",
    "processes", "process", "procedura", "proces", "narzedzia", "tools", "data", "dane",
    "projekty", "projects", "work", "praca", "firmy", "firma", "inne", "other", "misc",
    "ogolne", "general", "nowy", "nowe", "lista", "listy", "raport", "raporty", "report",
    "reports", "harmonogram", "harmonogramy", "schedule", "cron", "runbook", "playbook",
    "checklist", "checklista", "instrukcja", "instrukcje", "workflow", "workflows", "github",
    "claude", "codex", "skills", "commands", "agents", "rules", "prompts", "zasady",
    "standardy", "config", "konfiguracja", "eksport", "eksporty", "export", "exports",
    "zadania", "tasks", "notes", "notatki", "wspolne", "shared", "common", "utils", "helper",
    "helpers", "bin", "src", "lib", "app", "main", "index", "readme", "jak", "pracuje",
    "pracujemy", "dla", "oraz", "przez", "przy", "bez", "pod", "nad", "wlasne", "marketing",
    "sprzedaz", "obsluga", "operacje", "produkt", "finanse", "prawo", "zespol", "klient",
    "klienta", "klientow", "miesieczny", "tygodniowy", "dzienny", "roczny", "kwartalny",
    "przeglad", "przeglady", "kontrola", "zarzadzanie", "obsluga", "plan", "planowanie",
    "analiza", "rozliczenie", "rozliczanie", "ewidencja", "rejestr", "katalog", "baza",
    "system", "panel", "plik", "dokument", "dokumenty", "materialy", "arkusz", "tabela",
}

# Rodziny powtarzalnych tematów spoza katalogu 100+, które często łączą podfolder, szablon, skrypt i harmonogram.
# Każda rodzina i tak przechodzi pełną deduplikację względem katalogu 100+ (gdy katalog ją kiedyś wchłonie, znika).
RODZINY_TEMATOW_SPOZA: tuple[tuple[str, str, str, re.Pattern[str]], ...] = (
    (
        "koszty_i_narzedzia_ai",
        "Zarządzanie narzędziami i kosztami AI",
        "Kontrola zużycia modeli, tokenów, limitów oraz kosztów narzędzi AI w firmie.",
        re.compile(
            r"(koszt\w*[_ -]+ai\b|budzet\w*[_ -]+ai\b|zuzyci\w*[_ -]+(token\w*|ai\b|model\w*)"
            r"|limit\w*[_ -]+(ai\b|model\w*|token\w*)|token\w*[_ -]+ai\b|narzedzi\w*[_ -]+ai\b"
            r"|prompt[_ -]+eval|koszty[_ -]+modeli|limity[_ -]+modeli)"
        ),
    ),
    (
        "partnerstwa_i_kanaly",
        "Partnerstwa i kanały poleceń B2B",
        "Pozyskiwanie partnerów, wspólne działania kanałowe oraz rozliczanie prowizji partnerskich.",
        re.compile(
            r"(partnerstw\w*|program\w*[_ -]+partnersk\w*|kanal\w*[_ -]+polecen\w*"
            r"|prowizj\w*[_ -]+partner\w*|afiliacj\w*|co[-_ ]?marketing|umow\w*[_ -]+partnersk\w*"
            r"|partner\w*[_ -]+b2b|rozlicz\w*[_ -]+partner\w*)"
        ),
    ),
    (
        "badania_i_rozwoj",
        "Badania i rozwój oraz prototypy",
        "Prowadzenie eksperymentów badawczych, prototypów i przeglądów prac rozwojowych.",
        re.compile(
            r"(badani\w*[_ -]+i[_ -]+rozwoj\w*|(^|[/_ -])r&?d([/_ -]|$)"
            r"|eksperyment\w*[_ -]+(badawcz\w*|rozwoj\w*|rd\b|now\w*|produkt\w*)"
            r"|prototyp\w*[_ -]+(badawcz\w*|proces\w*|rd\b|koncepcj\w*)|szablon[_ -]+eksperyment"
            r"|przeglad[_ -]+rd\b|laboratorium[_ -]+rozwoj|proof[_ -]+of[_ -]+concept)"
        ),
    ),
    (
        "audyty_bezpieczenstwa",
        "Audyty bezpieczeństwa i przeglądy uprawnień",
        "Okresowe przeglądy zabezpieczeń, skany uprawnień i testy odporności systemów firmy.",
        re.compile(
            r"(audyt\w*[_ -]+bezpieczenstw\w*|przeglad\w*[_ -]+uprawnien\w*"
            r"|pentest\w*|test\w*[_ -]+penetracyjn\w*|kontrola[_ -]+bezpieczenstw\w*"
            r"|skan\w*[_ -]+(uprawnien\w*|podatnosc\w*|bezpieczenstw\w*)"
            r"|lista[_ -]+kontrolna[_ -]+bezpieczenstw|harmonogram[_ -]+bezpieczenstw)"
        ),
    ),
    (
        "targi_i_konferencje",
        "Organizacja targów i konferencji branżowych",
        "Przygotowanie stoiska, logistyki, materiałów i harmonogramu wyjazdów na targi branżowe.",
        re.compile(
            r"(targi\b|targow\w*|stoisk\w*[_ -]+targow\w*|konferencj\w*[_ -]+branzow\w*"
            r"|wyjazd\w*[_ -]+targow\w*|wystawiennic\w*)"
        ),
    ),
    (
        "dotacje_i_granty",
        "Obsługa dotacji i grantów",
        "Przygotowanie wniosków grantowych, rozliczanie dotacji i sprawozdawczość do instytucji.",
        re.compile(
            r"(dotacj\w*|grant\w*|dofinansowani\w*|wnios\w*[_ -]+(grant\w*|dotacj\w*)"
            r"|sprawozdani\w*[_ -]+(grant\w*|dotacj\w*))"
        ),
    ),
    (
        "flota_pojazdow",
        "Zarządzanie flotą pojazdów firmowych",
        "Pilnowanie przeglądów technicznych, ubezpieczeń, kart paliwowych i szkód pojazdów firmowych.",
        re.compile(
            r"(flot\w*[_ -]+pojazd\w*|pojazd\w*[_ -]+firmow\w*|samochod\w*[_ -]+sluzbow\w*"
            r"|kart\w*[_ -]+paliwow\w*|przeglad\w*[_ -]+aut\w*)"
        ),
    ),
)

SZABLON_ARTEFAKT_RE = re.compile(r"(szablon|template|wzor|formularz|brief|checklista|checklist)")
HARMONOGRAM_ARTEFAKT_RE = re.compile(r"(harmonogram|cykliczn|schedule|cron)")


def _rodzaj_artefaktu_propozycji(plik: Plik, sciezka_norm: str) -> str:
    nazwa = sciezka_norm.rsplit("/", 1)[-1]
    if nazwa.endswith(".plist") or ("/.github/workflows/" in "/" + sciezka_norm and any(HARMONOGRAM_RE.match(l) for l in plik.linie)):
        return "harmonogram"
    if plik.tylko_nazwa or Path(nazwa).suffix in cpz.ROZSZERZENIA_NAZW:
        return "skrypt"
    if HARMONOGRAM_ARTEFAKT_RE.search(nazwa):
        return "harmonogram"
    if SZABLON_ARTEFAKT_RE.search(sciezka_norm):
        return "szablon"
    if plik.klasa == cpz.KONFIG:
        return "konfiguracja"
    if "/" in sciezka_norm:
        return "podfolder"
    return "dokument"


def _jest_szumem_propozycji(plik: Plik, sciezka_norm: str) -> bool:
    nazwa = sciezka_norm.rsplit("/", 1)[-1]
    if (plik.sciezka.startswith("plik z danymi kontaktowymi")
            or nazwa in cpz.INDEKSY
            or plik.klasa in (cpz.REJESTR, cpz.DANE)
            or cpz.ARCHIWUM_RE.search(sciezka_norm)
            or SZUM_PROPOZYCJI_SCIEZKA_RE.search(sciezka_norm)
            or SZUM_PROPOZYCJI_PLIK_RE.search(nazwa)
            or DATA_W_NAZWIE_RE.search(sciezka_norm)
            or (plik.klasa == cpz.KONFIG and "/skills/" in "/" + sciezka_norm and nazwa != "skill.md")):
        return True
    if SZUM_TECHNICZNY_PROPOZYCJI_RE.search(re.sub(r"[_.\-/]+", " ", nazwa)):
        return True
    if not plik.tylko_nazwa and plik.naglowek and DATA_W_NAZWIE_RE.search(plik.naglowek):
        return True
    return False


GENERIC_KATALOG_MOCNE = {"harmonogram", "roadmap", "szablon umowy", "szablonu umowy", "szablony umow", "wzor umowy"}


def _przygotuj_slowa_katalogu(katalog_procesy: list[dict]) -> list[tuple[list[str], tuple[str, ...]]]:
    return [slowa_procesu(p) for p in katalog_procesy]


def _pasuje_do_katalogu_100(
    teksty: list[str],
    katalog_procesy: list[dict],
    *,
    dopusc_ogolne: bool = False,
    katalog_slowa: list[tuple[list[str], tuple[str, ...]]] | None = None,
) -> bool:
    """Deduplikacja względem pełnego katalogu 100+ procesów: nie proponuj tematu, który już jest w katalogu.
    Wymaga specyficznej frazy katalogowej (nie pojedynczego ogólnego słowa typu „harmonogram” albo „koszt”)
    albo co najmniej dwóch rdzeni tego samego procesu katalogu."""
    znormalizowane = [_bez_rol(bez_ogonkow(t)) for t in teksty if t and str(t).strip()]
    if not znormalizowane:
        return False
    pary = katalog_slowa if katalog_slowa is not None else _przygotuj_slowa_katalogu(katalog_procesy)
    for rd, mocne in pary:
        for n in znormalizowane:
            for m in mocne:
                if not dopusc_ogolne and m in GENERIC_KATALOG_MOCNE:
                    continue
                if m in n and _od_poczatku_slowa(m).search(n):
                    return True
            if len(rd) >= 2 and sum(1 for r in rd if r in n and _od_poczatku_slowa(r).search(n)) >= 2:
                return True
    return False


def _slug_propozycji(tekst: str) -> str:
    czysty = re.sub(r"[^a-z0-9]+", "_", bez_ogonkow(tekst)).strip("_")
    return f"prop_{czysty[:48]}" if czysty else "prop_temat"


def _nazwa_dynamicznej_propozycji(klucz_tematu: str, pliki_klastra: list[tuple[Plik, str, str]],
                                  czytaj: "Callable[[str], str | None]") -> str:
    """Czytelna polska nazwa dla dynamicznie zgrupowanego tematu bez PII, żargonu i nazw technicznych."""
    kandydaci: list[str] = []
    for plik, _rodzaj, _norm in pliki_klastra:
        if not plik.tylko_nazwa:
            oryg = (czytaj(plik.sciezka) or "").splitlines()
            nazwa_p, _ = _nazwa_procesu_z_pliku(plik.sciezka, oryg or plik.linie, plik)
            nazwa_p = " ".join(nazwa_p.split())[:80]
            if nazwa_p and not EMAIL_RE.search(nazwa_p) and not TELEFON_RE.search(DATA_W_SCIEZCE_RE.sub(" ", nazwa_p)):
                kandydaci.append(nazwa_p)
    # Preferuj wspólny początek nagłówków albo nazwę podfolderu, jeśli jest czytelna.
    if len(kandydaci) >= 2:
        wsp = _wspolny_poczatek(kandydaci)
        if len(re.findall(r"[0-9a-ząćęłńóśźż]+", wsp.lower())) >= 2:
            return _zdaniem(wsp)
    # Z podfolderu, jeśli wszystkie albo większość plików ma sensowną nazwę podfolderu.
    etykieta = klucz_tematu.replace("_", " ").replace("-", " ").strip()
    if etykieta:
        return _wielka(etykieta)
    return _zdaniem(kandydaci[0]) if kandydaci else ""


def _opis_powodu_propozycji(liczba: int, rodzaje: list[str]) -> str:
    etykiety = {
        "podfolder": "podfolder",
        "dokument": "dokumenty",
        "szablon": "szablon",
        "skrypt": "skrypt",
        "harmonogram": "harmonogram",
        "konfiguracja": "konfiguracja asystenta",
    }
    unikalne = [etykiety[r] for r in ("podfolder", "dokument", "szablon", "skrypt", "harmonogram", "konfiguracja")
                if r in rodzaje]
    slady = odmiana(liczba, "powtarzalny ślad", "powtarzalne ślady", "powtarzalnych śladów")
    return f"{slady} ({', '.join(unikalne)})" if unikalne else slady


def odkryj_propozycje_spoza_katalogu(
    przeglad: Przeglad,
    procesy: list[dict],
    katalog: dict,
    czytaj: "Callable[[str], str | None]",
    *,
    istniejace_spoza: list[dict] | None = None,
    odrzucone_ids: set[str] | None = None,
) -> list[dict]:
    """Aktywnie wykrywa i grupuje powtarzalne tematy poza katalogiem 100+ z plików, podfolderów, skryptów,
    szablonów i harmonogramów. Wymaga co najmniej 2 powtarzalnych śladów, twardo odrzuca szum i deduplikuje
    względem całego katalogu oraz procesów już obecnych na mapie."""
    katalog_wszystkie = list(katalog.get("procesy") or [])
    katalog_slowa = _przygotuj_slowa_katalogu(katalog_wszystkie)
    pliki_katalogu: set[str] = {p.get("plik_opisu") for p in procesy if p.get("plik_opisu")}
    for p in procesy:
        opis_z = p.get("opis_z_plikow") or {}
        if len(opis_z) >= 2 or p.get("status") == ZNANY:
            for v in opis_z.values():
                if DOWOD_PLIKU_RE.match(v.get("dowod") or ""):
                    pliki_katalogu.add(v["dowod"].rsplit(":", 1)[0])
        if p.get("status") == ZNANY:
            for d in p.get("dowody") or []:
                if DOWOD_PLIKU_RE.match(str(d or "")):
                    pliki_katalogu.add(str(d).rsplit(":", 1)[0])

    istniejace_nazwy = {bez_ogonkow(str(x.get("nazwa") or "")) for x in (istniejace_spoza or []) if isinstance(x, dict)}
    istniejace_pliki = {
        str(d).rsplit(":", 1)[0]
        for x in (istniejace_spoza or []) if isinstance(x, dict)
        for d in (x.get("dowody") or ([x.get("dowod")] if x.get("dowod") else []))
        if d
    }
    odrzucone = {str(x) for x in (odrzucone_ids or set())}

    # 1. Zbierz kandydatów niebędących szumem ani plikami już opisanymi w katalogu / na mapie.
    kandydaci: list[tuple[Plik, str, str, str]] = []  # (plik, rodzaj, sciezka_norm, tekst_sygnalu)
    for plik in sorted(przeglad.pliki, key=lambda pl: (cpz.PRIORYTET[pl.klasa], pl.sciezka)):
        rel = plik.sciezka
        sciezka_norm = bez_ogonkow(rel)
        if rel in pliki_katalogu or rel in istniejace_pliki or _jest_szumem_propozycji(plik, sciezka_norm):
            continue
        rodzaj = _rodzaj_artefaktu_propozycji(plik, sciezka_norm)
        stem = Path(sciezka_norm).parent.name if Path(sciezka_norm).name == "skill.md" else Path(sciezka_norm).stem
        czytelny_stem = re.sub(r"[_.\-/]+", " ", stem).strip()
        naglowek = "" if plik.tylko_nazwa else (plik.naglowek or "")
        czesc_sciezki = re.sub(r"[_.\-/]+", " ", sciezka_norm.rsplit(".", 1)[0])
        tekst_sygnalu = " ".join(x for x in (czesc_sciezki, naglowek) if x)
        if WSTRZYKNIECIE_RE.search(tekst_sygnalu):
            continue
        # Wyklucz pliki, których nazwa, podfolder albo nagłówek specyficznie odpowiada procesowi z katalogu 100+
        # (nie blokując jednak rodzin tematów z `RODZINY_TEMATOW_SPOZA` przez ogólne słowo typu „harmonogram”).
        pasuje_do_rodziny = any(wzorzec.search(tekst_sygnalu) for _, _, _, wzorzec in RODZINY_TEMATOW_SPOZA)
        if not pasuje_do_rodziny and _pasuje_do_katalogu_100(
            [czesc_sciezki, czytelny_stem, naglowek], katalog_wszystkie, katalog_slowa=katalog_slowa
        ):
            continue
        kandydaci.append((plik, rodzaj, sciezka_norm, tekst_sygnalu))

    propozycje: list[dict] = []
    uzyte_pliki: set[str] = set()
    uzyte_ids: set[str] = set()

    # 2. Warstwa 1: rozpoznane rodziny tematów powtarzalnych (łączą podfolder + skrypt + szablon + harmonogram).
    for klucz_rodziny, nazwa_pl, opis_pl, wzorzec in RODZINY_TEMATOW_SPOZA:
        dopasowane = [
            (plik, rodzaj, sciezka_norm)
            for plik, rodzaj, sciezka_norm, tekst_sygnalu in kandydaci
            if plik.sciezka not in uzyte_pliki and wzorzec.search(tekst_sygnalu)
        ]
        if len(dopasowane) < MIN_SLADOW_PROPOZYCJI:
            continue
        pid = f"prop_{klucz_rodziny}"
        if pid in odrzucone or bez_ogonkow(nazwa_pl) in istniejace_nazwy:
            continue
        # Deduplikacja względem całego katalogu 100+ (gdyby katalog objął ten temat w przyszłości).
        if _pasuje_do_katalogu_100([nazwa_pl], katalog_wszystkie, katalog_slowa=katalog_slowa):
            continue
        rodzaje = sorted({r for _, r, _ in dopasowane})
        dowody = [f"{p.sciezka}:1" for p, _, _ in dopasowane][:MAKS_DOWODOW_SPOZA]
        uzyte_pliki.update(p.sciezka for p, _, _ in dopasowane)
        uzyte_ids.add(pid)
        propozycje.append({
            "id": pid,
            "nazwa": nazwa_pl,
            "opis": opis_pl,
            "powod": _opis_powodu_propozycji(len(dopasowane), rodzaje),
            "zrodla_rodzaje": rodzaje,
            "dowody": dowody,
            "liczba_sladow": len(dopasowane),
            "pytanie": PYTANIE_PROPOZYCJI_SPOZA,
            "zrodlo_wykrycia": "rodzina_tematow",
        })

    # 3. Warstwa 2: dynamiczne grupowanie po podfolderze tematycznym oraz po współwystępujących rdzeniach.
    reszta = [(p, r, s, t) for p, r, s, t in kandydaci if p.sciezka not in uzyte_pliki]
    grupy_folderow: dict[str, list[tuple[Plik, str, str]]] = {}
    for plik, rodzaj, sciezka_norm, _tekst in reszta:
        czesci = [c for c in sciezka_norm.split("/")[:-1] if c and not c.startswith(".")]
        # Pierwszy nietrywialny podfolder tematyczny (np. `wydawnictwo_ksiazek`, `catering_eventowy`).
        tematyczny = next(
            (c for c in reversed(czesci) if len(c) >= 4 and c not in SZUM_PROPOZYCJI_TOKENY
             and not all(tok in SZUM_PROPOZYCJI_TOKENY for tok in re.findall(r"[a-z0-9]+", c))),
            "",
        )
        if tematyczny:
            grupy_folderow.setdefault(tematyczny, []).append((plik, rodzaj, sciezka_norm))

    for folder_klucz in sorted(grupy_folderow):
        klaster = grupy_folderow[folder_klucz]
        # Dołącz pasujące skrypty / harmonogramy z innych folderów (np. `skrypty/` albo `.github/workflows/`),
        # których nazwa zawiera ten sam tematyczny rdzeń folderu.
        rdzenie_f = [tok for tok in re.findall(r"[a-z]{5,}", folder_klucz) if tok not in SZUM_PROPOZYCJI_TOKENY]
        klaster_pliki = {p.sciezka for p, _, _ in klaster}
        if rdzenie_f:
            for plik, rodzaj, sciezka_norm, _tekst in reszta:
                if plik.sciezka in uzyte_pliki or plik.sciezka in klaster_pliki:
                    continue
                if rodzaj in ("skrypt", "harmonogram", "szablon") and any(rd in sciezka_norm for rd in rdzenie_f):
                    klaster.append((plik, rodzaj, sciezka_norm))
                    klaster_pliki.add(plik.sciezka)
        if len(klaster) < MIN_SLADOW_PROPOZYCJI:
            continue
        nazwa_dyn = _nazwa_dynamicznej_propozycji(folder_klucz, klaster, czytaj)
        if not nazwa_dyn or len(nazwa_dyn) < 5 or EMAIL_RE.search(nazwa_dyn) or TELEFON_RE.search(nazwa_dyn):
            continue
        pid = _slug_propozycji(nazwa_dyn)
        if pid in odrzucone or pid in uzyte_ids or bez_ogonkow(nazwa_dyn) in istniejace_nazwy:
            continue
        if _pasuje_do_katalogu_100(
            [nazwa_dyn, folder_klucz.replace("_", " ").replace("-", " ")], katalog_wszystkie, katalog_slowa=katalog_slowa
        ):
            continue
        rodzaje = sorted({r for _, r, _ in klaster})
        dowody = [f"{p.sciezka}:1" for p, _, _ in klaster][:MAKS_DOWODOW_SPOZA]
        uzyte_pliki.update(p.sciezka for p, _, _ in klaster)
        uzyte_ids.add(pid)
        propozycje.append({
            "id": pid,
            "nazwa": nazwa_dyn,
            "opis": f"Powtarzalny temat wykryty w folderze firmy ({_opis_powodu_propozycji(len(klaster), rodzaje)}).",
            "powod": _opis_powodu_propozycji(len(klaster), rodzaje),
            "zrodla_rodzaje": rodzaje,
            "dowody": dowody,
            "liczba_sladow": len(klaster),
            "pytanie": PYTANIE_PROPOZYCJI_SPOZA,
            "zrodlo_wykrycia": "klaster_folderu",
        })

    # 4. Warstwa 3: dopasowanie przekrojowe (szablon + skrypt + harmonogram w różnych folderach o wspólnym rdzeniu).
    reszta2 = [(p, r, s, t) for p, r, s, t in reszta if p.sciezka not in uzyte_pliki]
    indeks_tokenow: dict[str, list[tuple[Plik, str, str]]] = {}
    for plik, rodzaj, sciezka_norm, _tekst in reszta2:
        stem = Path(sciezka_norm).stem
        tokeny = {tok for tok in re.findall(r"[a-z]{5,}", stem) if tok not in SZUM_PROPOZYCJI_TOKENY}
        for tok in tokeny:
            indeks_tokenow.setdefault(tok, []).append((plik, rodzaj, sciezka_norm))
    for tok in sorted(indeks_tokenow, key=lambda k: (-len(indeks_tokenow[k]), k)):
        klaster = [(p, r, s) for p, r, s in indeks_tokenow[tok] if p.sciezka not in uzyte_pliki]
        rodzaje = sorted({r for _, r, _ in klaster})
        # Wymagaj co najmniej 2 różnych rodzajów artefaktów (np. szablon + skrypt albo dokument + harmonogram),
        # żeby pojedyncze podobne notatki nigdy nie tworzyły szumu.
        if len(klaster) < MIN_SLADOW_PROPOZYCJI or len(rodzaje) < 2:
            continue
        nazwa_dyn = _nazwa_dynamicznej_propozycji(tok, klaster, czytaj)
        if not nazwa_dyn or len(nazwa_dyn) < 5 or EMAIL_RE.search(nazwa_dyn) or TELEFON_RE.search(nazwa_dyn):
            continue
        pid = _slug_propozycji(nazwa_dyn)
        if pid in odrzucone or pid in uzyte_ids or bez_ogonkow(nazwa_dyn) in istniejace_nazwy:
            continue
        if _pasuje_do_katalogu_100([nazwa_dyn, tok], katalog_wszystkie, katalog_slowa=katalog_slowa):
            continue
        dowody = [f"{p.sciezka}:1" for p, _, _ in klaster][:MAKS_DOWODOW_SPOZA]
        uzyte_pliki.update(p.sciezka for p, _, _ in klaster)
        uzyte_ids.add(pid)
        propozycje.append({
            "id": pid,
            "nazwa": nazwa_dyn,
            "opis": f"Powtarzalny temat łączący różne rodzaje plików ({_opis_powodu_propozycji(len(klaster), rodzaje)}).",
            "powod": _opis_powodu_propozycji(len(klaster), rodzaje),
            "zrodla_rodzaje": rodzaje,
            "dowody": dowody,
            "liczba_sladow": len(klaster),
            "pytanie": PYTANIE_PROPOZYCJI_SPOZA,
            "zrodlo_wykrycia": "klaster_artefaktow",
        })

    propozycje.sort(key=lambda x: (-int(x.get("liczba_sladow") or 0), str(x.get("id") or "")))
    return propozycje[:MAKS_PROPOZYCJI_SPOZA]


def pytanie_o_propozycje_spoza(propozycje: list[dict]) -> str:
    """Czytelna propozycja dla właściciela po polsku, bez żargonu i zwrotów zakazanych w teście czytelności."""
    lista = [p for p in (propozycje or []) if isinstance(p, dict) and p.get("nazwa")]
    if not lista:
        return ""
    if len(lista) == 1:
        p = lista[0]
        return (f"Znalazłem powtarzalny temat, którego nie było na liście Czujki: „{p['nazwa']}” "
                f"({p.get('powod') or 'powtarzalne ślady w plikach'}). {PYTANIE_PROPOZYCJI_SPOZA}")
    linie = ["Znalazłem powtarzalne tematy, których nie było na liście Czujki:"]
    for nr, p in enumerate(lista, start=1):
        linie.append(f"{nr}. {p['nazwa']} ({p.get('powod') or 'powtarzalne ślady w plikach'}).")
    linie.append(PYTANIE_PROPOZYCJI_SPOZA)
    return "\n".join(linie)


def _znajdz_propozycje(propozycje: list[dict], identyfikator: str) -> dict | None:
    szukany = str(identyfikator or "").strip()
    if not szukany:
        return None
    szukany_norm = bez_ogonkow(szukany)
    for p in propozycje or []:
        if not isinstance(p, dict):
            continue
        if str(p.get("id") or "") == szukany or bez_ogonkow(str(p.get("nazwa") or "")) == szukany_norm:
            return p
    return None


def zatwierdz_propozycje_spoza(
    folder: Path,
    folder_wyniku: Path,
    katalog: dict,
    identyfikator: str,
    *,
    nazwa_wlasna: str = "",
    wykonawca: str = "",
    opis: str = "",
) -> dict:
    """Zatwierdza proponowany temat jako stały proces na mapie i zapisuje go w PROCESY_FIRMY.md oraz stan.json."""
    mapa_path = folder_wyniku / "mapa.json"
    if not mapa_path.is_file():
        return {"contract": CONTRACT, "status": "BRAK_MAPY", "komunikat": "Najpierw zbuduj mapę firmy."}
    mapa = json.loads(mapa_path.read_text(encoding="utf-8"))
    propozycje = list(mapa.get("propozycje_spoza_katalogu") or [])
    prop = _znajdz_propozycje(propozycje, identyfikator)
    if not prop:
        return {"contract": CONTRACT, "status": "NIE_ZNALEZIONO",
                "komunikat": "Nie znalazłem takiej propozycji na bieżącej mapie."}
    nazwa_koncowa = _krotki_tekst(nazwa_wlasna, 80) if nazwa_wlasna.strip() else str(prop["nazwa"])
    if not nazwa_koncowa or EMAIL_RE.search(nazwa_koncowa) or TELEFON_RE.search(nazwa_koncowa) or WSTRZYKNIECIE_RE.search(nazwa_koncowa):
        return {"contract": CONTRACT, "status": "NIEPOPRAWNA_NAZWA",
                "komunikat": "Nazwa procesu zawiera niedozwolone znaki albo dane kontaktowe."}
    dowody = list(prop.get("dowody") or [])
    pierwszy_dowod = dowody[0] if dowody else ""
    nowy_proces = {
        "id": prop["id"],
        "nazwa": nazwa_koncowa,
        "w_zdaniu": nazwa_koncowa,
        "opis": _krotki_tekst(opis, 160) if opis.strip() else str(prop.get("opis") or ""),
        "obszar": "inne",
        "status": SLAD,
        "udzial": 0,
        "dowod": pierwszy_dowod,
        "dowody": dowody,
        "kroki": [],
        "wykonawca": _krotki_tekst(wykonawca, 60) if wykonawca.strip() else "",
        "rodzaj": "zatwierdzony przez właściciela jako stały proces",
        "potwierdzony_przez_wlasciciela": True,
        "rodzaje_sladow": rodzaje_sladow({"dowody": dowody}),
    }
    stan = wczytaj_stan(folder_wyniku)
    zatwierdzone = [x for x in (stan.get(KLUCZ_ZATWIERDZONYCH_SPOZA) or [])
                    if isinstance(x, dict) and x.get("id") != prop["id"]
                    and bez_ogonkow(str(x.get("nazwa") or "")) != bez_ogonkow(nazwa_koncowa)]
    zatwierdzone.append(nowy_proces)
    stan[KLUCZ_ZATWIERDZONYCH_SPOZA] = zatwierdzone[:MAKS_SPOZA_LISTY]
    stan[KLUCZ_ODRZUCONYCH_PROPOZYCJI] = [
        x for x in (stan.get(KLUCZ_ODRZUCONYCH_PROPOZYCJI) or []) if x != prop["id"]
    ]

    lista_spoza = [x for x in (mapa.get("procesy_spoza_katalogu") or [])
                   if isinstance(x, dict) and bez_ogonkow(str(x.get("nazwa") or "")) != bez_ogonkow(nazwa_koncowa)]
    lista_spoza.append(nowy_proces)
    mapa["procesy_spoza_katalogu"] = lista_spoza[:MAKS_SPOZA_LISTY]
    mapa["liczba_spoza_katalogu"] = len(mapa["procesy_spoza_katalogu"]) + liczba_do_nazwania(mapa)
    mapa["propozycje_spoza_katalogu"] = [p for p in propozycje if p.get("id") != prop["id"]]
    mapa["_stan"] = stan
    pamiec = nk.wczytaj_pamiec(folder_wyniku)
    zapisane = zapisz(mapa, katalog, folder_wyniku, pamiec)
    return {
        "contract": CONTRACT,
        "status": "DODANO",
        "proces": nowy_proces,
        "liczba_spoza_katalogu": mapa["liczba_spoza_katalogu"],
        "pozostale_propozycje": len(mapa["propozycje_spoza_katalogu"]),
        "zapisane_pliki": zapisane,
        "komunikat": f"Dodałem „{nazwa_koncowa}” jako stały proces na mapie i zapisałem w PROCESY_FIRMY.md.",
    }


def odrzuc_propozycje_spoza(folder_wyniku: Path, identyfikator: str) -> dict:
    """Odrzuca proponowany temat spoza katalogu, żeby nie wracał przy kolejnych mapach."""
    mapa_path = folder_wyniku / "mapa.json"
    if not mapa_path.is_file():
        return {"contract": CONTRACT, "status": "BRAK_MAPY", "komunikat": "Najpierw zbuduj mapę firmy."}
    mapa = json.loads(mapa_path.read_text(encoding="utf-8"))
    propozycje = list(mapa.get("propozycje_spoza_katalogu") or [])
    prop = _znajdz_propozycje(propozycje, identyfikator)
    if not prop:
        return {"contract": CONTRACT, "status": "NIE_ZNALEZIONO",
                "komunikat": "Nie znalazłem takiej propozycji na bieżącej mapie."}
    stan = wczytaj_stan(folder_wyniku)
    odrzucone = list(stan.get(KLUCZ_ODRZUCONYCH_PROPOZYCJI) or [])
    if prop["id"] not in odrzucone:
        odrzucone.append(prop["id"])
    stan[KLUCZ_ODRZUCONYCH_PROPOZYCJI] = odrzucone
    zapisz_stan(folder_wyniku, stan)
    mapa["propozycje_spoza_katalogu"] = [p for p in propozycje if p.get("id") != prop["id"]]
    mapa_path.write_text(json.dumps(mapa, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "contract": CONTRACT,
        "status": "ODRZUCONO",
        "id": prop["id"],
        "nazwa": prop["nazwa"],
        "pozostale_propozycje": len(mapa["propozycje_spoza_katalogu"]),
        "komunikat": f"Pominąłem temat „{prop['nazwa']}”. Nie będę o niego pytać ponownie.",
    }


def czego_nie_widac(procesy: list[dict], katalog: dict, obszary_priorytet=None) -> list[dict]:
    """Najwyżej trzy procesy bez żadnego śladu, każdy ze zdaniem, po co jest firmie. Najpierw obszar głównego
    ograniczenia firmy (gdy podany), potem obszary, w których firma już coś prowadzi, po jednym procesie na obszar."""
    po_co = {p["id"]: str(p.get("po_co") or "").strip() for p in katalog.get("procesy") or []}
    nazwy_obszarow = {o["id"]: o["nazwa"] for o in katalog.get("obszary") or []}
    ranga = _ranga_obszarow(obszary_priorytet, procesy)
    poza = len(ranga)
    aktywne = {p["obszar"] for p in procesy if p["status"] != NIEZNANY}
    kandydaci = sorted(
        (p for p in procesy if p["status"] == NIEZNANY and po_co.get(p["id"]) and not p.get("dowody")
         and not p.get("z_rozmowy") and not p.get("ze_zlaczy") and not p.get("pola_z_odpowiedzi")
         and not p.get("planowany")),
        key=lambda p: (ranga.get(p["obszar"], poza), p["obszar"] not in aktywne),
    )
    wybrane = []
    for p in kandydaci:
        if len(wybrane) < MAKS_NIEWIDOCZNYCH and all(w["obszar"] != p["obszar"] for w in wybrane):
            wybrane.append(p)
    for p in kandydaci:
        if len(wybrane) < MAKS_NIEWIDOCZNYCH and p not in wybrane:
            wybrane.append(p)
    return [{"proces": p["nazwa"], "w_zdaniu": nk.co_w_zdaniu(p), "obszar": nazwy_obszarow.get(p["obszar"], p["obszar"]),
             "po_co": po_co[p["id"]]} for p in wybrane]


def _dopasuj_proces_katalogu(nazwa: str, katalog: dict) -> str:
    """Dopasowuje nazwę, identyfikator albo opis czynności z katalogu Czujki do kanonicznej nazwy procesu."""
    szukana = re.sub(r"\s+", " ", nazwa or "").strip()
    if not szukana:
        return ""
    procesy = katalog.get("procesy") or []
    for p in procesy:
        if p.get("nazwa") == szukana or p.get("id") == szukana:
            return str(p["nazwa"])
    norm = bez_ogonkow(szukana)
    for p in procesy:
        if bez_ogonkow(str(p.get("nazwa") or "")) == norm or bez_ogonkow(str(p.get("w_zdaniu") or "")) == norm:
            return str(p["nazwa"])
    return ""


def nie_prowadzimy(folder_wyniku: Path, nazwa: str, sciezka_katalogu: Path, data: str, *, tylko_nie: bool) -> dict:
    """„Nie prowadzimy” o procesie bez kroku, na przykład z bloku „Czego u Ciebie nie widać”.
    Zapis tą samą drogą co odpowiedź na krok, więc kolejna mapa zdejmuje proces z mapy i pokrycia."""
    if not tylko_nie:
        return {"status": "BLAD", "komunikat": "Nazwa procesu przyjmuje tylko odpowiedź „nie prowadzimy”."}
    kan = _dopasuj_proces_katalogu(nazwa, wczytaj_katalog(sciezka_katalogu))
    if not kan:
        return {"status": "BRAK_PROCESU", "komunikat": "Nie ma takiego procesu w katalogu Czujki. Podaj nazwę z mapy."}
    nazwa = kan
    wpisy = nk.wczytaj_pamiec(folder_wyniku)
    if nazwa not in nk.procesy_nie_dotyczy(wpisy):
        # Odpowiedź „kto prowadzi” zostaje: proces i tak schodzi z mapy, a po przywróceniu znów się liczy (recenzja
        # 10.11.2026). Znika czekający krok, plan i wcześniejsze „nie”.
        wpisy = [w for w in wpisy if not (w["proces"] == nazwa and w["pole"] == nk.POLE_PROWADZENIE
                                          and w["status"] not in nk.ZALICZA)]
        id_ = nk.id_kroku(nk.PYTANIE, nazwa, [nk.POLE_PROWADZENIE])
        if any(w["id"] == id_ for w in wpisy):
            # Zostawiona odpowiedź „kto prowadzi” ma ten identyfikator: osobny, żeby plik nie miał dwóch takich nagłówków.
            id_ = nk.id_kroku("nie prowadzimy", nazwa, [nk.POLE_PROWADZENIE])
        wpisy.append({"id": id_, "rodzaj": nk.PYTANIE,
                      "status": nk.NIE_DOTYCZY, "proces": nazwa, "pole": nk.POLE_PROWADZENIE, "data": data})
        nk.zapisz_pamiec(folder_wyniku, wpisy)
    zapamietaj_zdjety(folder_wyniku, nazwa)
    return {"status": "ZAPISANO", "proces": nazwa,
            "komunikat": "Zapisane. Odśwież mapę, a ten proces zniknie z mapy i z pokrycia. " + ZDANIE_PRZYWROCENIA}


KLUCZ_OSTATNIEJ_ODPOWIEDZI_KROKU = "ostatnia_odpowiedz_kroku"


def przygotuj_migawke_odpowiedzi(folder_wyniku: Path, nazwa: str, *, id_kroku: str | None = None,
                                 sciezka_katalogu: Path | None = None) -> dict:
    """Migawka stanu jednego procesu sprzed komendy `odpowiedz`, żeby `--cofnij` mogło przywrócić poprzedni stan."""
    if sciezka_katalogu is not None:
        try:
            kan = _dopasuj_proces_katalogu(nazwa, wczytaj_katalog(sciezka_katalogu))
            if kan:
                nazwa = kan
        except (OSError, ValueError):
            pass
    wpisy_przed = [dict(w) for w in nk.wczytaj_pamiec(folder_wyniku) if w.get("proces") == nazwa]
    proces_mapa_przed = None
    try:
        mapa = json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
        for idx, p in enumerate(mapa.get("procesy") or []):
            if p.get("nazwa") == nazwa:
                proces_mapa_przed = {"index": idx, "proces": json.loads(json.dumps(p))}
                break
    except (OSError, ValueError, TypeError):
        proces_mapa_przed = None
    stan = wczytaj_stan(folder_wyniku)
    return {
        "proces": nazwa,
        "id_kroku": id_kroku,
        "wpisy_przed": wpisy_przed,
        "proces_mapa_przed": proces_mapa_przed,
        "ostatni_zdjety": stan_serii(stan).get("ostatni_zdjety"),
    }


def zapisz_migawke_odpowiedzi(folder_wyniku: Path, migawka: dict) -> None:
    stan = wczytaj_stan(folder_wyniku)
    stan[KLUCZ_OSTATNIEJ_ODPOWIEDZI_KROKU] = migawka
    zapisz_stan(folder_wyniku, stan)


def cofnij_ostatnia_odpowiedz_kroku(folder_wyniku: Path, katalog: dict, data: str) -> dict:
    """Cofa ostatnią odpowiedź zapisaną komendą `odpowiedz` i przywraca pamięć, proces na mapie i procent pokrycia."""
    stan = wczytaj_stan(folder_wyniku)
    mig = stan.get(KLUCZ_OSTATNIEJ_ODPOWIEDZI_KROKU)
    if not isinstance(mig, dict) or not mig.get("proces"):
        return {"status": "BRAK_DO_COFNIECIA", "komunikat": "Nie mam ostatniej odpowiedzi do cofnięcia."}
    nazwa = str(mig["proces"])
    pozostale = [w for w in nk.wczytaj_pamiec(folder_wyniku) if w.get("proces") != nazwa]
    wpisy_przed = [dict(w) for w in (mig.get("wpisy_przed") or []) if isinstance(w, dict)]
    nk.zapisz_pamiec(folder_wyniku, pozostale + wpisy_przed)
    s = stan_serii(stan)
    s["ostatni_zdjety"] = mig.get("ostatni_zdjety") if isinstance(mig.get("ostatni_zdjety"), str) else None
    stan[KLUCZ_SERII] = s
    stan[KLUCZ_OSTATNIEJ_ODPOWIEDZI_KROKU] = None
    zapisz_stan(folder_wyniku, stan)
    procent = None
    wszystkie = None
    mapa_path = folder_wyniku / "mapa.json"
    if mapa_path.is_file():
        try:
            mapa = json.loads(mapa_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            mapa = None
        if isinstance(mapa, dict):
            procesy = list(mapa.get("procesy") or [])
            wpis_m = mig.get("proces_mapa_przed")
            if isinstance(wpis_m, dict) and isinstance(wpis_m.get("proces"), dict):
                kopia = json.loads(json.dumps(wpis_m["proces"]))
                idx = next((i for i, p in enumerate(procesy) if p.get("nazwa") == nazwa), None)
                if idx is not None:
                    procesy[idx] = kopia
                else:
                    cel_idx = min(max(0, int(wpis_m.get("index") or 0)), len(procesy))
                    procesy.insert(cel_idx, kopia)
                mapa["procesy"] = procesy
            nowa = przelicz_mape(folder_wyniku, katalog, data, stan, mapa=mapa, nazwy={nazwa})
            procent = nowa["pokrycie"]["procent"]
            wszystkie = nowa["pokrycie"]["wszystkie"]
    return {
        "status": "COFNIETO",
        "proces": nazwa,
        "procent": procent,
        "wszystkie": wszystkie,
        "komunikat": f"Cofnąłem ostatnią odpowiedź dla procesu „{nazwa}” i przywróciłem poprzedni stan.",
    }


def oznacz_nie_dotyczy(folder_wyniku: Path, nazwa: str, sciezka_katalogu: Path, data: str) -> dict:
    """Oznacza proces jako nieistniejący w firmie (`nie_dotyczy`), wyłącza go z mianownika i od razu przelicza mapę."""
    wynik = nie_prowadzimy(folder_wyniku, nazwa, sciezka_katalogu, data, tylko_nie=True)
    if wynik["status"] != "ZAPISANO":
        return wynik
    kan = wynik["proces"]
    wpisy = nk.wczytaj_pamiec(folder_wyniku)
    zmiana_czeka = False
    for w in wpisy:
        if w.get("proces") == kan and w.get("status") == nk.CZEKA:
            w.update({"status": nk.NIE_DOTYCZY if w.get("pole") == nk.POLE_PROWADZENIE else nk.ODRZUCONE, "data": data})
            zmiana_czeka = True
    if zmiana_czeka:
        nk.zapisz_pamiec(folder_wyniku, wpisy)
    procent = None
    wszystkie = None
    if (folder_wyniku / "mapa.json").is_file():
        nowa = przelicz_mape(folder_wyniku, wczytaj_katalog(sciezka_katalogu), data, nazwy={kan})
        procent = nowa["pokrycie"]["procent"]
        wszystkie = nowa["pokrycie"]["wszystkie"]
    return {
        "status": "ZAPISANO",
        "proces": kan,
        "nie_dotyczy": True,
        "wykluczony_z_mianownika": True,
        "procent": procent,
        "wszystkie": wszystkie,
        "komunikat": (f"Oznaczyłem proces „{kan}” jako nieistniejący w firmie. "
                      f"Został wyłączony z pokrycia mapy. {ZDANIE_PRZYWROCENIA}"),
    }


# Cofnięcie „nie prowadzimy” (zgłoszenie z Czujki 0.1.31 z 07.11.2026, `TASK#wf-c65ad204140d`, i uwaga z 22.10.2026):
# wpis „nie dotyczy” zdejmował proces z mapy na stałe, także gdy właściciel opisał go później w plikach firmy.
ZDANIE_PRZYWROCENIA = ("Sam opis w plikach firmy go nie przywróci. Gdy zaczniecie to robić, napisz „przywróć proces” "
                       "i jego nazwę.")
PRZYWROCONO_NIE = ("Przywróciłem na mapę: {co}, zapisane wcześniej jako „nie prowadzimy”. Za chwilę odświeżę mapę, "
                   "a jeśli w opisie czegoś brakuje, zapytam o to.")
PRZYWROCONO_PLAN = "Przywróciłem do pytań serii: {co}, zapisane wcześniej jako plan."
BRAK_DO_PRZYWROCENIA = ("Nie ma takiego procesu wśród zapisanych jako „nie prowadzimy” ani wśród planowanych. "
                        "Podaj nazwę z mapy.")


def zapamietaj_zdjety(folder_wyniku: Path, nazwa: str) -> None:
    """Nazwa procesu z ostatniej odpowiedzi „nie prowadzimy” albo planu. Wpisy pamięci mają tylko dzień, a „nie” na
    krok zmienia wpis w miejscu, więc kolejność w pliku nie mówi, co było ostatnie (recenzja 10.11.2026)."""
    stan = wczytaj_stan(folder_wyniku)
    s = stan_serii(stan)
    s["ostatni_zdjety"] = nazwa
    stan[KLUCZ_SERII] = s
    zapisz_stan(folder_wyniku, stan)


def jest_nie_prowadzimy(w: dict) -> bool:
    """Wpis „nie prowadzimy” (także odpowiedź „nie” na krok), bez sytuacji rzadkiej, która ma `--cofnij-rzadki`."""
    return w["pole"] == nk.POLE_PROWADZENIE and w["status"] == nk.NIE_DOTYCZY and w.get("rodzaj") != RODZAJ_RZADKI


def przywroc_proces(folder_wyniku: Path, katalog: dict, nazwa: str | None = None, data: str | None = None) -> dict:
    """„Przywróć proces”: cofa odpowiedź „nie prowadzimy” albo plan jednego procesu, wskazanego nazwą albo ostatnio
    zapisanego. Proces zdjęty odpowiedzią „nie prowadzimy” wraca na mapę po odświeżeniu (mapa z pamięci zdjęła go
    z listy), plan od razu, bo proces cały czas jest na mapie. W obu przypadkach proces staje się pierwszym pytaniem
    serii, także po doborze braków (`przywrocony` w stanie serii). Ta sama droga w serii i poza nią."""
    data = data or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    wpisy = nk.wczytaj_pamiec(folder_wyniku)
    try:
        opisane = {str(x.get("nazwa")) for x in json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
                   .get("procesy") or [] if isinstance(x, dict) and x.get("status") == ZNANY}
    except (OSError, ValueError, AttributeError):
        opisane = set()
    # Plan procesu opisanego już do końca nie ma czego przywracać (recenzja 10.11.2026).
    kandydaci = [(str(w.get("data") or ""), i, w["proces"], jest_planem(w)) for i, w in enumerate(wpisy)
                 if jest_nie_prowadzimy(w) or (jest_planem(w) and w["proces"] not in opisane)]
    if nazwa is not None:
        nazwa = re.sub(r"\s+", " ", nazwa).strip()
        kandydaci = [k for k in kandydaci if k[2] == nazwa]
    if not kandydaci:
        return {"status": "BRAK_PROCESU", "tekst": BRAK_DO_PRZYWROCENIA, "komunikat": BRAK_DO_PRZYWROCENIA}
    ostatni = stan_serii(wczytaj_stan(folder_wyniku)).get("ostatni_zdjety")
    _, _, cel, plan = max(kandydaci, key=lambda k: (k[2] == ostatni, k[0], k[1]))
    pasuje = jest_planem if plan else jest_nie_prowadzimy
    usuwane = {w["id"] for w in wpisy if w["proces"] == cel and pasuje(w)}
    # „Nie” na kroku z kilkoma częściami zapisało pozostałe części tego kroku jako odrzucone: wracają razem z procesem,
    # inaczej następny krok nigdy by o nie nie zapytał (recenzja 10.11.2026).
    nk.zapisz_pamiec(folder_wyniku, [w for w in wpisy if not (w["proces"] == cel and (
        pasuje(w) or (not plan and w["id"] in usuwane and w["status"] == nk.ODRZUCONE)))])
    p = next((x for x in katalog.get("procesy") or [] if x.get("nazwa") == cel), None)
    co = nk.co_w_zdaniu(p) if p else cel
    stan = wczytaj_stan(folder_wyniku)
    s = stan_serii(stan)
    if s.get("ostatni_zdjety") == cel:
        s["ostatni_zdjety"] = None
    if p and p.get("id"):
        s["biezacy"] = s["przywrocony"] = p["id"]
        s["koniec_kolejki"] = [x for x in s["koniec_kolejki"] if x != p["id"]]
    if plan and (folder_wyniku / "mapa.json").is_file():
        przelicz_po_serii(folder_wyniku, katalog, cel, data, {**stan, KLUCZ_SERII: s})
        stan = wczytaj_stan(folder_wyniku)
    stan[KLUCZ_SERII] = s
    zapisz_stan(folder_wyniku, stan)
    tekst = (PRZYWROCONO_PLAN if plan else PRZYWROCONO_NIE).format(co=co)
    return {"status": "PRZYWROCONO", "proces": cel, "odswiez_mape": not plan, "tekst": tekst, "komunikat": tekst}


def przelicz_po_serii(folder_wyniku: Path, katalog: dict, nazwa: str, data: str, stan: dict | None = None) -> dict:
    return przelicz_mape(folder_wyniku, katalog, data, stan, nazwy={nazwa})


def przelicz_mape(folder_wyniku: Path, katalog: dict, data: str, stan: dict | None = None, *, mapa: dict | None = None,
                  nazwy=()) -> dict:
    """Odpowiedź z serii albo z doboru braków od razu w mapie, bez nowego przeglądu folderu: pamięć odpowiedzi na
    procesach zapisanej mapy, nowe pokrycie i pliki mapy (w tym opis procesu w PROCESY_FIRMY.md)."""
    if mapa is None:
        mapa = json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
    nazwy = set(nazwy)
    pamiec = nk.wczytaj_pamiec(folder_wyniku)
    procesy, nie_dotyczy = zastosuj_pamiec(mapa.get("procesy") or [], pamiec, dowod_w_folderze(folder_wyniku))
    mapa["data"] = data
    mapa["procesy"] = procesy
    mapa["pokrycie"] = pokrycie(procesy, katalog["obszary"])
    mapa["miejsca_do_poprawy"] = miejsca_do_poprawy(procesy, mapa["pokrycie"])
    mapa["czego_nie_widac"] = czego_nie_widac(procesy, katalog)
    if mapa.get("jezyk", "pl") == "pl":
        mapa["test_autobusu"] = ocen_test_autobusu(mapa)
    oznacz_do_potwierdzenia(procesy, wczytaj_dobor(folder_wyniku))
    krok = mapa.setdefault("nastepny_krok", {})
    # Krok o proces z tej odpowiedzi i krok, na który właściciel już odpowiedział, nie wracają jako czekające:
    # `zapisz` odtwarza z kroków mapy wpisy „czeka” w pamięci odpowiedzi (recenzja 0.1.24, tak samo jak komenda `krok`).
    odpowiedziane = {w["id"] for w in pamiec if w["status"] != nk.CZEKA}
    krok["kroki"] = [k for k in krok.get("kroki") or [] if k.get("proces") not in nazwy and k.get("id") not in odpowiedziane]
    for n, k in enumerate(krok["kroki"], start=1):
        k["numer"] = n
    krok["linia"] = nk.linia_startowa(krok["kroki"])
    # Dawna lista zostaje dla procesów zdjętych wcześniej (nie ma ich już w procesach mapy), ale tylko dopóki pamięć
    # odpowiedzi je zdejmuje: cofnięte „nie prowadzimy” nie liczy się dalej jako zdjęte z procentu.
    krok["nie_dotyczy"] = sorted((set(krok.get("nie_dotyczy") or []) | set(nie_dotyczy)) & nk.procesy_nie_dotyczy(pamiec))
    krok["planowane"] = sorted(p["nazwa"] for p in procesy if p.get("planowany"))
    mapa["podsumowanie"] = podsumowanie(mapa)
    stan = stan if stan is not None else wczytaj_stan(folder_wyniku)
    wywiad = wczytaj_wywiad(folder_wyniku)
    # Opcje „gdzie szukać” od nowa, tą samą funkcją co komenda `krok`, bez czytania folderu (recenzja 2).
    mapa["gdzie_szukamy_dalej"] = gdzie_szukamy_dalej(
        mapa, katalog, wywiad, krok["kroki"],
        do_podlaczenia=[z for z in mapa.get("zlacza_do_podlaczenia") or [] if z in ZLACZA_APLIKACJI],
        pokazane=pokazane_dla_mapy(stan))
    mapa["odpowiedz_po_mapie"] = odpowiedz_po_mapie({**mapa, "_stan": stan}, mapa["gdzie_szukamy_dalej"])
    zapisz(mapa, katalog, folder_wyniku, pamiec, wywiad, w_trakcie=True)
    return mapa


def dowod_w_folderze(folder_wyniku: Path | None, folder: Path | None = None) -> "Callable[[str], bool] | None":
    """Sprawdzenie dowodu `plik:linia` tą samą bramką co dowody mapy: plik w folderze firmy, bez sekretów po nazwie
    i po treści, bez folderów i plików do pominięcia. Bez znanego folderu firmy (wynik spoza `FOLDER/czujka`) nic nie
    odrzuca, żeby nie zgubić potwierdzonych opisów (recenzja 0.1.31, runda 2)."""
    if folder is None and folder_wyniku is not None and folder_wyniku.name == FOLDER_WYNIKU:
        folder = folder_wyniku.parent
    if folder is None or folder_wyniku is None:
        return None
    pamiec: dict = {}

    def ok(dowod: str) -> bool:
        if not DOWOD_PLIKU_RE.match(dowod or ""):
            return False
        rel = _rel_dowodu(dowod.rsplit(":", 1)[0])
        return bool(rel) and _czytaj_dowod(folder, folder_wyniku, rel, pamiec) is not None
    return ok
