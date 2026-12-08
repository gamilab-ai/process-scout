"""Silnik Czujki firmy, procesy spoza listy Czujki znalezione w plikach i ich nazywanie.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import czujka_przeglad as cpz  # przegląd dużego folderu, konfiguracja asystenta, obszary
from czujka_silnik_podstawy import (
    bez_ogonkow, CONTRACT, DATA_W_SCIEZCE_RE, EMAIL_RE, SLAD, slowa_procesu, TELEFON_RE, WSTRZYKNIECIE_RE, ZNANY,
)
from czujka_silnik_wspolne import _bez_sciezki, DOWOD_PLIKU_RE, _krotki_tekst, KWOTA_RE, _mala, rodzaje_sladow, _wielka
from czujka_silnik_folder import Plik, Przeglad
from czujka_silnik_procesy import (
    ANGIELSKIE, _bez_rol, DATA_W_NAZWIE_RE, FRONTMATTER_NAZWA_RE, HARMONOGRAM_RE, KONFIG_PROCESU_RE, MAKS_DOWODOW_SPOZA,
    MAKS_SPOZA_LISTY, MIN_SLOW_NAZWY, _od_poczatku_slowa, OGOLNE_NAGLOWKI, POMIN_SPOZA_RE, PREFIKS_RODZAJU_RE,
    PROCEDURA_SPOZA_RE, RODZAJE_DOKUMENTU, SLOWA_WARIANTU, TECHNICZNE_RE, WORKFLOW_NAZWA_RE,
)


def _nazwa_procesu_z_pliku(rel: str, oryginal: list[str], plik: Plik) -> tuple[str, int]:
    """Nazwa po ludzku z oryginalnego tekstu (z polskimi znakami) i numer linii dowodu."""
    sciezka = Path(rel)
    if sciezka.suffix == ".plist":
        return sciezka.stem.split(".")[-1].replace("-", " ").replace("_", " "), 1
    if plik.klasa == cpz.AUTOMAT:
        for nr, linia in enumerate(oryginal, start=1):
            m = WORKFLOW_NAZWA_RE.match(linia)
            if m:
                return m.group(1).strip(), nr
        return sciezka.stem.replace("-", " ").replace("_", " "), 1
    if sciezka.name.lower() == "skill.md":
        # Skill nazywa się w nagłówku pliku (frontmatter `name:`), pierwszy nagłówek bywa sekcją w środku.
        for nr, linia in enumerate(oryginal[:15], start=1):
            m = FRONTMATTER_NAZWA_RE.match(linia)
            if m:
                return m.group(1).strip().replace("-", " "), nr
        return sciezka.parent.name.replace("-", " ").replace("_", " "), 1
    for nr, linia in enumerate(oryginal, start=1):
        if linia.lstrip().startswith("#"):
            nazwa = linia.lstrip("# \t").strip().lstrip("/").strip().rstrip(":").strip()
            if nazwa and bez_ogonkow(nazwa) not in OGOLNE_NAGLOWKI:
                return nazwa.replace("-", " ") if " " not in nazwa else nazwa, nr
            break
    return sciezka.stem.replace("-", " ").replace("_", " "), 1


# Test czytelnika 0.1.28 (CZYT-0128-J184): proces spoza listy znaleziony w pliku miał stan „opisany”, a strona mapy
# pokazywała tylko pierwsze zdanie („Degustacje w sklepie prowadzi Tomek raz w miesiącu.”), choć plik mówi też, jak
# praca przebiega i po czym widać, że gotowe. Proces spoza listy niesie teraz kroki z listy numerowanej pliku (albo
# linię „jak”, gdy listy nie ma) i zdanie o gotowości z linii „wynik”, bez adresów, telefonów, kwot i poleceń.
KROK_NUMEROWANY_RE = re.compile(r"^\s*(\d+)[.)]\s+(.+?)\s*$")
MAKS_KROKOW_Z_PLIKU = 8
# Recenzja 0.1.28: lista z „Historii zmian” albo z FAQ to nie kroki procesu.
# Recenzja 0.1.28, runda 2: cały nagłówek, nie podciąg, bo „# Zmiany w grafiku” i „## Jak odpowiadamy na pytania”
# to zwykłe opisy procesu. Sekcja tytułowa (pierwsza) nigdy nie jest wykluczana.
SEKCJA_POZA_PRZEBIEGIEM_RE = re.compile(r"^#+\s*(historia( zmian)?|zmiany|changelog|faq|(najczestsze )?pytania"
                                        r"( i odpowiedzi)?|notatki|uwagi|zrodla|linki)\s*:?\s*$")
# Zdanie o gotowości: linia, która zaczyna się od słowa gotowości, nie zwykły krok z „dostaje” albo „status”.
# Runda 2: samo „Gotowe paczki odbiera kurier” to zwykłe zdanie, nie gotowość.
GOTOWE_NA_POCZATKU_RE = re.compile(r"^(gotowe\s*(,|:|\s+(gdy|kiedy|jest|jak)\b)|po czym widac|wynik\s*:|efekt\s*:"
                                   r"|rezultat\s*:|koniec,?\s+gdy|zrobione,?\s+gdy)")
# Etykieta sprawdzana na tekście bez polskich znaków (ta sama długość), więc „Po czym widac, ze gotowe:” też schodzi.
# Runda 3: także „Po czym poznać, że skończone?” i „… gotowe - …”; początek „Gotowe” tylko jako całe słowo
# („Koniecznie” i „Gotowego” to nie etykieta).
ETYKIETA_GOTOWE_RE = re.compile(r"^(po czym (widac|poznac),?\s*ze\s*(jest\s*)?(gotowe|skonczone|zrobione)|wynik|efekt"
                                r"|rezultat)\b\s*[:?.\-\u2013]?\s*")
POCZATEK_GOTOWE_RE = re.compile(r"^(gotowe|koniec|zrobione)\b(\s+jest)?\s*[,:]?\s*")
# Kroki i gotowość trafiają na stronę mapy i do pliku dla agentów: bez kwot (także „25 złotych”, „PLN 25”,
# „2 tys. zł”, „$25”), haseł, kluczy, kodów pocztowych, ulic i adresów stron.
KWOTA_W_KROKU_RE = re.compile(r"(\d[\d\s.,]*\s?(tys\.?\s?|mln\s?)?(zl|zlotych|zloty|pln|eur|euro|usd)(?![a-z]))"
                              r"|((pln|eur|usd)\s?\d)|[$€£]\s?\d|\d\s?[$€£]")
# Runda 2: „słowa kluczowe” i „hasło reklamowe” to zwykła praca, więc hasło i klucz tylko w brzmieniu dostępu.
POUFNE_W_KROKU_RE = re.compile(r"(haslo\s*(:|=|do\b|dostepu|konta|logowania|admin)|hasl(em|o|a)\s*:?\s+(?=\S*[a-z])(?=\S*\d)\S+"
                               r"|klucz\s*(api|dostepu|licencyjn|:|=)|token\s*(:|=|api|dostepu)|\bpin\s*(:|=|\d)"
                               r"|api[ _-]?key|secret|\bsk-[a-z0-9]"
                               r"|\bul\.|www\.|https?://|\b[a-z0-9-]+\.(pl|com|eu|net|org|io)\b)")
# Polecenia w kroku: strona mapy i tak by je usunęła (`_bez_sciezki`), więc plik dla agentów też ich nie dostaje.
# Kod pocztowy sprawdzany na oryginale: dwie cyfry, myślnik, trzy cyfry i nazwa miejscowości wielką literą
# („10-100 sztuk” to zakres, nie adres).
KOD_POCZTOWY_RE = re.compile(r"(?<![\d-])\d{2}-\d{3}(?![\d-])\s*,?\s+[A-ZĄĆĘŁŃÓŚŹŻ]")
POLECENIE_W_KROKU_RE = re.compile(r"(\b(python3?|bash|sudo|npm|npx|pip3?|cu" r"rl|wg" r"et)\s|\brm\s+-|\s--[a-z])")


def _linia_do_mapy(linia: str) -> str:
    tekst = re.sub(r"^\s*(?:#+|[-*>]|\d+[.)])\s*", "", re.sub(r"[`*_]", "", str(linia or ""))).strip()
    male = bez_ogonkow(tekst).lower()
    if (not tekst or EMAIL_RE.search(tekst) or TELEFON_RE.search(DATA_W_SCIEZCE_RE.sub(" ", tekst))
            or KWOTA_RE.search(tekst) or KWOTA_W_KROKU_RE.search(male) or POUFNE_W_KROKU_RE.search(male)
            or POLECENIE_W_KROKU_RE.search(male) or KOD_POCZTOWY_RE.search(tekst) or WSTRZYKNIECIE_RE.search(tekst)
            or not _bez_sciezki(tekst)):
        return ""
    return _krotki_tekst(tekst)


def _sekcje_pliku(linie: list[str]) -> list[tuple[str, int, int]]:
    """Sekcje dokumentu według nagłówków: (nagłówek bez polskich znaków, pierwsza linia, ostatnia linia), od 1."""
    granice = [i for i, l in enumerate(linie, start=1) if l.lstrip().startswith("#")]
    if not granice or granice[0] != 1:
        granice = [1] + granice
    wynik = []
    for n, od in enumerate(granice):
        do = (granice[n + 1] - 1) if n + 1 < len(granice) else len(linie)
        naglowek = bez_ogonkow(linie[od - 1]).lower() if linie and linie[od - 1].lstrip().startswith("#") else ""
        wynik.append((naglowek, od, do))
    return wynik


def _przebieg_z_pliku(linie: list[str], sygnaly: dict[str, int], opis: str = "") -> tuple[list[dict], str]:
    """Kroki po kolei i zdanie, po czym widać, że gotowe, z opisu procesu w pliku (linie liczone od 1 jak sygnały).
    Kroki to pierwsza ciągła lista numerowana w sekcji linii „jak” (bez sekcji historii, FAQ i notatek); gotowość to
    pierwsza linia spoza listy, która zaczyna się od słowa gotowości, a dopiero bez niej linia sygnału „wynik”."""
    if not linie:
        return [], ""
    sekcje = [s for n, s in enumerate(_sekcje_pliku(linie)) if n == 0 or not SEKCJA_POZA_PRZEBIEGIEM_RE.search(s[0])]
    nr_jak = sygnaly.get("jak") or 0
    przy_jak = [s for s in sekcje if s[1] <= nr_jak <= s[2]]
    kolejnosc = przy_jak + [s for s in sekcje if s not in przy_jak]
    kroki: list[dict] = []
    wciecie = None
    for _, od, do in kolejnosc:
        for nr in range(od, do + 1):
            linia = linie[nr - 1]
            m = KROK_NUMEROWANY_RE.match(linia)
            if m:
                glebokosc = len(linia) - len(linia.lstrip())
                if wciecie is None:
                    wciecie = glebokosc
                elif glebokosc > wciecie:
                    continue  # runda 3: zagnieżdżona numeracja pod krokiem to podpunkt, nie koniec listy
                elif m.group(1) == "1":
                    break
                tekst = _linia_do_mapy(m.group(2))
                if tekst and all(k["czynnosc"] != tekst for k in kroki):
                    kroki.append({"czynnosc": tekst})
            elif wciecie is not None and linia.strip() and not linia[:1].isspace():
                # Runda 2: wcięcie (podpunkt, zawinięta linia) i pusta linia należą do listy.
                break
        if wciecie is not None:
            break  # runda 3: pierwsza lista wycięta w całości nie oddaje miejsca innej, niezwiązanej liście
    gotowe = ""
    for _, od, do in sekcje:
        for nr in range(od, do + 1):
            linia = linie[nr - 1]
            if KROK_NUMEROWANY_RE.match(linia) or linia.lstrip().startswith("#"):
                continue
            czysta = re.sub(r"^\s*[-*>]\s*", "", re.sub(r"[`*_]", "", linia)).strip()
            if GOTOWE_NA_POCZATKU_RE.match(bez_ogonkow(czysta).lower()):
                gotowe = _linia_do_mapy(czysta)
                break
        if gotowe:
            break
    nr_wyniku = sygnaly.get("wynik") or 0
    if not gotowe and 0 < nr_wyniku <= len(linie) and not KROK_NUMEROWANY_RE.match(linie[nr_wyniku - 1]) \
            and not linie[nr_wyniku - 1].lstrip().startswith("#") \
            and any(od <= nr_wyniku <= do for _, od, do in sekcje):
        gotowe = _linia_do_mapy(linie[nr_wyniku - 1])
    if not kroki and 0 < nr_jak <= len(linie) and any(od <= nr_jak <= do for _, od, do in sekcje):
        jak = _linia_do_mapy(linie[nr_jak - 1])
        if jak and jak not in (gotowe, str(opis or "").strip()):
            kroki.append({"czynnosc": jak})
    return kroki[:MAKS_KROKOW_Z_PLIKU], gotowe


def _bez_etykiety(tekst: str, wzor: re.Pattern) -> str:
    """Tekst bez etykiety na początku; dopasowanie na tekście bez polskich znaków, cięcie oryginału (ta sama długość)."""
    tekst = unicodedata.normalize("NFC", str(tekst or "")).strip()
    proste = bez_ogonkow(tekst).lower()
    if len(proste) != len(tekst):  # runda 3: bez tej samej długości cięcie trafiłoby w złe miejsce
        return tekst
    m = wzor.match(proste)
    return tekst[m.end():].strip() if m else tekst


def zdanie_gotowe(tekst: str) -> str:
    """Zdanie z pliku o gotowości na stronę mapy; gdy nie zaczyna się od „Gotowe”, „Koniec” albo „Zrobione”,
    z etykietą „Po czym widać, że gotowe:” (bez powtórzonej etykiety z pliku, na przykład „Efekt:”)."""
    tekst = _bez_etykiety(tekst, ETYKIETA_GOTOWE_RE)
    if not tekst:
        return ""
    return (tekst if POCZATEK_GOTOWE_RE.match(bez_ogonkow(tekst).lower())
            else f"Po czym widać, że gotowe: {_mala(tekst)}")


def gotowe_dla_agentow(tekst: str) -> str:
    """Wartość pola „Po czym widać, że gotowe” w pliku dla agentów, bez powtórzonej etykiety („Gotowe, gdy …” daje
    „gdy …”)."""
    tekst = _bez_etykiety(_bez_etykiety(tekst, ETYKIETA_GOTOWE_RE), POCZATEK_GOTOWE_RE)
    return _mala(tekst) if tekst else ""


def _opis_z_pliku(oryginal: list[str]) -> str:
    """Jedno zdanie, co to jest: opis z nagłówka skilla albo pierwsze zdanie pierwszego akapitu, bez znaczników."""
    opis = ""
    for linia in oryginal[:15]:
        m = re.match(r"^description\s*:\s*[\"']?(.+?)[\"']?\s*$", linia)
        if m:
            opis = m.group(1)
            break
    if not opis:
        w_glowie = oryginal[:1] == ["---"]
        for linia in oryginal[:60]:
            s = linia.strip()
            if w_glowie:
                w_glowie = s != "---" or linia is oryginal[0]
                continue
            # Pierwsze zdanie, które mówi, co to jest: bez metryczki (stan, wersja, data), ścieżek i krótkich dopisków.
            if s and not s.startswith(("#", "|", "-", "*", ">", "```", "<", "!", "[")) and not re.match(r"^\d+[.)]", s) \
                    and ":" not in s[:25] and len(s) >= 30 and "/" not in s and not DATA_W_SCIEZCE_RE.search(s) \
                    and not re.match(r"^(stan|wersja|status|data|owner|wlasciciel|sekcje)\b", bez_ogonkow(s)):
                opis = s
                break
    opis = re.split(r"(?<=[.!?])\s", re.sub(r"[`*_]", "", opis).strip(), maxsplit=1)[0][:160].strip()
    if not opis or EMAIL_RE.search(opis) or TELEFON_RE.search(DATA_W_SCIEZCE_RE.sub(" ", opis)) or WSTRZYKNIECIE_RE.search(opis):
        return ""
    return opis if opis.endswith((".", "!", "?")) else opis + "."


def _klucz_wariantu(x: dict) -> str:
    """Automat: pierwsze słowo nazwy (kilka zadań jednego automatu to jeden proces). Dokument: nazwa pliku bez słów
    rodzaju dokumentu (ten sam runbook w dwóch folderach to jeden proces)."""
    plik = x["dowod"].rsplit(":", 1)[0]
    if x.get("rodzaj") == "automat w harmonogramie":
        slowa = [s for s in re.findall(r"[a-z0-9]+", bez_ogonkow(x["nazwa_robocza"])) if s not in SLOWA_WARIANTU]
        return "automat:" + (slowa[0] if slowa else plik)
    stem = Path(plik).parent.name if Path(plik).name.lower() == "skill.md" else Path(plik).stem
    slowa = [s for s in re.findall(r"[a-z0-9]+", bez_ogonkow(stem)) if s not in SLOWA_WARIANTU]
    return "plik:" + (" ".join(slowa) or plik)


def _wspolny_poczatek(nazwy: list[str]) -> str:
    tokeny = [n.split() for n in nazwy]
    wspolne = []
    for grupa in zip(*tokeny):
        if len({bez_ogonkow(g).strip(",:;.()") for g in grupa}) != 1:
            break
        wspolne.append(grupa[0].strip(",:;"))
    return " ".join(wspolne).strip(" ,:")


def _zdaniem(nazwa: str) -> str:
    """Nazwa pisana wersalikami („SALES CAMPAIGN SEND RUNBOOK”) po ludzku: wielka litera tylko na początku."""
    litery = [c for c in nazwa if c.isalpha()]
    if litery and sum(c.isupper() for c in litery) > 0.8 * len(litery):
        return _wielka(nazwa.lower())
    return _wielka(nazwa)


def _scal_warianty(wynik: list[dict]) -> list[dict]:
    grupy: dict[str, list[dict]] = {}
    for x in wynik:
        grupy.setdefault(_klucz_wariantu(x), []).append(x)
    scalone = []
    for klucz, grupa in grupy.items():
        x = dict(grupa[0])
        if len(grupa) > 1:
            nazwa = _wspolny_poczatek([g["nazwa_robocza"] for g in grupa])
            if not nazwa:
                nazwa = klucz.split(":", 1)[1]
            x["nazwa_robocza"] = _zdaniem(nazwa)
            x["nazwa"] = x["w_zdaniu"] = nazwa_do_pokazania(nazwa)
            x["dowody"] = [g["dowod"] for g in grupa][:MAKS_DOWODOW_SPOZA]
            x["warianty"] = len(grupa)
            x["status"] = ZNANY if any(g["status"] == ZNANY for g in grupa) else SLAD
            x["opis"] = next((g["opis"] for g in grupa if g.get("opis")), "")
            # Runda 2: kroki i gotowość z tego samego wariantu, żeby opis się kleił.
            zrodlo = next((g for g in grupa if g.get("kroki")), None) or next((g for g in grupa if g.get("gotowe")), {})
            x["kroki"] = list(zrodlo.get("kroki") or [])
            gotowe = zrodlo.get("gotowe") or ""
            if gotowe:
                x["gotowe"] = gotowe
            else:
                x.pop("gotowe", None)
        scalone.append(x)
    return scalone


def nazwa_do_pokazania(nazwa: str) -> str:
    """Polska nazwa czynności do pokazania właścicielowi albo pusty tekst, gdy to nazwa pliku, angielska, techniczna
    albo krótsza niż trzy słowa. Bez dopisków w nawiasach i bez prefiksu rodzaju dokumentu („Runbook:”)."""
    n = re.sub(r"\([^)]*\)", " ", str(nazwa or "")).replace("`", "")
    n = " ".join(n.split()).strip(" ,:;.-")
    m = PREFIKS_RODZAJU_RE.match(bez_ogonkow(n))  # bez_ogonkow zachowuje długość tekstu, znak po znaku
    n = n[m.end():].strip(" ,:;.-") if m else n
    slowa = re.findall(r"[0-9a-ząćęłńóśźż@/]+", n.lower())
    if len(slowa) < MIN_SLOW_NAZWY or re.search(r"[_]|\w\.\w{2,4}\b", n):
        return ""
    norm = [bez_ogonkow(s) for s in slowa]
    angielskie = sum(s in ANGIELSKIE for s in norm)
    # „Checklista nasłuchu rynku” to nazwa dokumentu, nie czynność: nazwę z dowodów nada agent obszaru.
    if (norm[0] in ANGIELSKIE or norm[0] in RODZAJE_DOKUMENTU or angielskie * 3 >= len(norm)
            or TECHNICZNE_RE.search(" ".join(norm))):
        return ""
    return _zdaniem(n)


def _o_procesie_katalogu(plik: Plik, nazwa_procesu: str, katalog_procesy: list[dict]) -> bool:
    """Plik, którego nazwa, pierwszy nagłówek albo nazwa procesu w nim nazywa proces katalogu, należy do tego procesu."""
    sciezka = Path(plik.sciezka)
    stem = sciezka.parent.name if sciezka.name.lower() == "skill.md" else sciezka.stem
    nazwy = [n for n in (bez_ogonkow(stem.replace("_", " ").replace("-", " ")), plik.naglowek, bez_ogonkow(nazwa_procesu)) if n]
    # Wystarczy jedno słowo z nazwy procesu katalogu: lepiej nie pokazać własnego procesu, niż pokazać jako własny
    # proces z listy („Zwrot klienta” to reklamacje i zwroty).
    for p in katalog_procesy:
        rd, mocne = slowa_procesu(p)
        for n in nazwy:
            n = _bez_rol(n)
            if any(m in n and _od_poczatku_slowa(m).search(n) for m in mocne) or any(
                    r in n and _od_poczatku_slowa(r).search(n) for r in rd):
                return True
    return False


def procesy_spoza_listy(przeglad: Przeglad, procesy: list[dict], katalog: dict,
                        czytaj: "Callable[[str], str | None]") -> dict:
    """Procesy firmy opisane w plikach albo konfiguracji asystenta, których nie ma w katalogu, z dowodem plik:linia.
    Bez plików rejestrów i danych, bez indeksów (CLAUDE.md, AGENTS.md, README) i bez nazw z danymi kontaktowymi."""
    # Plik, z którego Czujka wzięła opis procesu katalogu (kto, jak, po czym widać), opisuje ten proces.
    opisy_katalogu = {p.get("plik_opisu") for p in procesy if p.get("plik_opisu")}
    opisy_katalogu |= {v["dowod"].rsplit(":", 1)[0] for p in procesy for v in (p.get("opis_z_plikow") or {}).values()
                       if DOWOD_PLIKU_RE.match(v.get("dowod") or "")}
    # Proces zależny od rodzaju firmy, którego nie ma na mapie (na przykład raport dla klienta agencji w sklepie),
    # nie przykrywa własnego procesu firmy.
    na_mapie = {p["id"] for p in procesy}
    katalog_procesy = [p for p in katalog.get("procesy") or [] if p["id"] in na_mapie]
    wynik, widziane = [], set()
    for plik in sorted(przeglad.pliki, key=lambda pl: (cpz.PRIORYTET[pl.klasa], pl.sciezka)):
        rel = plik.sciezka
        sciezka = bez_ogonkow(rel)
        nazwa_pliku = sciezka.rsplit("/", 1)[-1]
        sygnaly: dict[str, int] = {}
        if (rel.startswith("plik z danymi kontaktowymi") or rel in opisy_katalogu or nazwa_pliku in cpz.INDEKSY
                or plik.klasa in (cpz.REJESTR, cpz.DANE) or cpz.ARCHIWUM_RE.search(sciezka)
                or (plik.klasa != cpz.KONFIG and POMIN_SPOZA_RE.search(sciezka))
                or (plik.klasa == cpz.KONFIG and "/skills/" in "/" + sciezka and nazwa_pliku != "skill.md")):
            continue
        if plik.tylko_nazwa:
            # Nazwy skryptów to nie procesy; zadanie cykliczne systemu (launchd) jest automatem w harmonogramie.
            if not (plik.klasa == cpz.AUTOMAT and nazwa_pliku.endswith(".plist")):
                continue
            wykonawca, rodzaj, opisany = "automat", "automat w harmonogramie", False
        elif plik.klasa == cpz.AUTOMAT:
            if "/.github/workflows/" not in "/" + sciezka or not any(HARMONOGRAM_RE.match(l) for l in plik.linie):
                continue
            wykonawca, rodzaj, opisany = "automat", "automat w harmonogramie", False
        else:
            if plik.klasa == cpz.KONFIG:
                if not (KONFIG_PROCESU_RE.search(sciezka) or PROCEDURA_SPOZA_RE.search(sciezka)):
                    continue
            elif not PROCEDURA_SPOZA_RE.search(sciezka):
                continue
            start = next((nr for nr, l in enumerate(plik.linie, start=1) if l.lstrip().startswith("#")), 1)
            sygnaly = cpz.sygnaly_w_oknie(plik.linie, start, plik.sek, caly_dokument=True)
            if plik.klasa == cpz.KONFIG:
                sygnaly.setdefault("kto", start)
            if not ("kto" in sygnaly and "jak" in sygnaly):
                continue
            opisany = "wynik" in sygnaly
            linia_kto = plik.linie[sygnaly["kto"] - 1] if sygnaly["kto"] <= len(plik.linie) else ""
            wykonawca = "asystent" if plik.klasa == cpz.KONFIG else cpz.wykonawca(linia_kto, plik.klasa)
            rodzaj = "konfiguracja asystenta" if plik.klasa == cpz.KONFIG else "opis w plikach"
        oryginal = (czytaj(rel) or "").splitlines()
        nazwa, nr = _nazwa_procesu_z_pliku(rel, oryginal or plik.linie, plik)
        nazwa = " ".join(nazwa.split())[:80]
        if _o_procesie_katalogu(plik, nazwa, katalog_procesy):
            continue
        if (not nazwa or EMAIL_RE.search(nazwa) or TELEFON_RE.search(DATA_W_SCIEZCE_RE.sub(" ", nazwa))
                or WSTRZYKNIECIE_RE.search(nazwa)):
            continue
        opis = "" if plik.tylko_nazwa else _opis_z_pliku(oryginal)
        sprawdzane = " ".join((bez_ogonkow(nazwa), re.sub(r"[_.\-/]+", " ", sciezka.rsplit("/", 1)[-1]),
                               bez_ogonkow(opis) if plik.klasa == cpz.KONFIG else ""))
        if TECHNICZNE_RE.search(sprawdzane) or DATA_W_NAZWIE_RE.search(bez_ogonkow(nazwa)):
            continue
        klucz = bez_ogonkow(nazwa)
        if klucz in widziane:
            continue
        widziane.add(klucz)
        robocza = _zdaniem(nazwa)
        kandydat = opis.rstrip(".!?") if plik.klasa == cpz.KONFIG and opis else robocza
        if len(kandydat) > 80:
            kandydat = kandydat[:80].rsplit(" ", 1)[0]
        pokazana = nazwa_do_pokazania(kandydat)
        # Linie przeglądu są bez polskich znaków, więc kroki bierzemy wyłącznie z oryginału tej samej długości.
        kroki, gotowe = ([], "") if (plik.tylko_nazwa or plik.klasa == cpz.AUTOMAT or not oryginal
                                     or len(oryginal) != len(plik.linie)) else _przebieg_z_pliku(oryginal, sygnaly, opis)
        wynik.append({"nazwa": pokazana, "w_zdaniu": pokazana, "nazwa_robocza": robocza, "obszar": "inne", "opis": opis,
                      "status": ZNANY if opisany else SLAD, "udzial": 0, "dowod": f"{rel}:{nr}",
                      "dowody": [f"{rel}:{nr}"], "kroki": kroki, "wykonawca": wykonawca, "rodzaj": rodzaj,
                      **({"gotowe": gotowe} if gotowe else {})})
    return _scal_warianty(wynik)


# Nazwa od modelu (agent obszaru albo rozmowa w Codexie), decyzja lidera 13.10.2026: „Nazwa bez polskich znaków albo
# narzędzie zamiast procesu na mapie = warunek wydania niespełniony”. Nazwę z pliku silnik pokazywał słabo („Wybiera
# 3 najwazniejsze taski na dzis/tydzien”, „Wnioski miedzy wierszami”, „Syntetyczny symulator odbiorców”), więc
# na listę trafia nazwa, która przechodzi tę miarę; resztę nazywa model z dowodów (agent obszaru albo rozmowa).
NARZEDZIE_W_NAZWIE_RE = re.compile(r"(symulator|protokol|checklist|czeklist|runbook|playbook|\bskill|\bprompt|szablon"
                                   r"|skrypt|\bhook|narzedzi|\bplik|\bfolder|\bkomend|polecen)")
# Opis narzędzia AI zamiast czynności (test zespołu 04.11.2026, mapa Magdy: „Użyj, gdy użytkownik pyta o Akademia CLI…”,
# „Lookup klienta w SalesCRM”, „Ghost, draft wiadomości”, „Szybki draft maila… — automatycznie wczytuje”). Ta sama miara
# w czujka_zespol.py (`opis_narzedzia_ai`), żeby mapa wysłana zespołowi nie niosła opisów ze starszej wersji.
OPIS_NARZEDZIA_AI_RE = re.compile(r"^(uzyj|use|uruchom|wywolaj)\b|uzytkowni\w*\s+(pyta|prosi|mowi|chce|wpisze)"
                                  r"|\b(draft\w*|lookup|ghost)\b")
NAZWA_PRODUKTU_RE = re.compile(r"\b[A-Z][a-z]+[A-Z]{2,}")  # SalesCRM, HubSpotCRM: nazwa narzędzia, nie czynność
MYSLNIK_OPISU_RE = re.compile(r"\s[—–]\s")  # „Poranny briefing operacyjny — sprawdza …”: nazwa przed myślnikiem
URWANY_OPIS_RE = re.compile(r"\s(i|w|z|oraz|na|do|o|lub|albo|a)$")  # opis ucięty w pół zdania


def opis_narzedzia_ai(nazwa: str) -> bool:
    n = str(nazwa or "")
    return bool(OPIS_NARZEDZIA_AI_RE.search(bez_ogonkow(n).lower()) or NAZWA_PRODUKTU_RE.search(n)
                or URWANY_OPIS_RE.search(bez_ogonkow(n).lower().rstrip(" ,:;.")))


SLOWA_Z_OGONKAMI = (
    "dziś między ważne ważny najważniejsze najważniejszych tydzień tygodnia zgłoszenie zgłoszenia zgłoszeń płatność "
    "płatności wysyłka wysyłki sprzedaż sprzedaży obsługa obsługi właściciel właściciela prośba prośby źródło źródła "
    "ocena oceny wniosków wnioski wierszami ofert oferty zakupów zakupów kampanii decyzji zadań zadania codzienne "
    "przegląd przeglądu dostęp dostępu klientów pracowników społeczności opinię opinii odpowiedź odpowiedzi rozliczeń "
    "należności rejestr wydarzeń szkoleń treści reklam wyników miesięczny tygodniowy dzienny poniedziałek środa piątek")


_SLOWNIKI: dict[str, tuple[set[str], set[str]]] = {}


def _slownik_ogonkow(katalog: dict | None) -> tuple[set[str], set[str]]:
    """(słowa bez ogonków, które w polszczyźnie mają ogonki; słowa poprawne bez ogonków) z katalogu i listy wyżej."""
    klucz = str((katalog or {}).get("wersja") or "")
    if klucz in _SLOWNIKI:
        return _SLOWNIKI[klucz]
    tekst = SLOWA_Z_OGONKAMI + " " + json.dumps(katalog or {}, ensure_ascii=False)
    slowa = set(re.findall(r"[a-ząćęłńóśźż]{3,}", tekst.lower()))
    gole = {w for w in slowa if bez_ogonkow(w) == w}
    _SLOWNIKI[klucz] = ({bez_ogonkow(w) for w in slowa if bez_ogonkow(w) != w} - gole, gole)
    return _SLOWNIKI[klucz]


MAKS_DO_NAZWANIA_W_ROZMOWIE = 20
ZASADY_NAZYWANIA = [
    "Dla każdego procesu z listy otwórz jego dowody i oceń, czy to proces tej firmy (powtarzalna praca człowieka, "
    "asystenta albo automatu), czy narzędzie, test, bramka jakości, monitoring albo dokument bez procesu.",
    "Procesowi tej firmy nadajesz polską nazwę czynności z polskimi znakami, co najmniej trzy słowa, tak jak powiedziałby "
    "ją właściciel („Codzienne przypomnienie trzech zadań właściciela”), nigdy nazwę pliku, skilla, polecenia ani "
    "automatu i nigdy po angielsku, oraz jedno zdanie opisu z dowodów, bez adresów, nazwisk i kwot.",
    "Dowód to jedna pozycja z listy dowodów tego procesu, bez zmian. Narzędzia i dokumenty bez procesu pomijasz.",
]


def do_nazwania_z_mapy(mapa: dict) -> dict:
    """Procesy spoza listy do nazwania w rozmowie (droga Codexa, SKILL.md sekcja 2A, punkt 2b)."""
    lista = ((mapa.get("spoza_do_nazwania") or {}).get("procesy") or [])[:MAKS_DO_NAZWANIA_W_ROZMOWIE]
    return {"contract": CONTRACT, "status": "OK", "procesy": lista, "zasady": ZASADY_NAZYWANIA,
            "przyklad": {"procesy": [{"proces": "Codzienne przypomnienie trzech zadań właściciela",
                                      "opis": "Rano asystent wybiera trzy najważniejsze zadania na dziś i tydzień.",
                                      "dowod": ".claude/commands/3-taski.md:1"}]}}


def nazwij_spoza(mapa: dict, odpowiedz: dict, katalog: dict | None) -> tuple[dict, list[dict], list[dict]]:
    """Nazwy od rozmowy dla procesów do nazwania: przyjmuje tylko nazwę, która przechodzi `nazwa_ludzka`, z dowodem
    z listy tego procesu. Zwraca (mapa, przyjęte, odrzucone z powodem)."""
    do = (mapa.get("spoza_do_nazwania") or {}).get("procesy") or []
    po_pliku = {str(d).rsplit(":", 1)[0]: x for x in do for d in x.get("dowody") or [] if d}
    przyjete, odrzucone, zajete = [], [], set()
    for w in (odpowiedz.get("procesy") or [])[:MAKS_DO_NAZWANIA_W_ROZMOWIE * 2] if isinstance(odpowiedz, dict) else []:
        if not isinstance(w, dict):
            continue
        dowod = str(w.get("dowod") or "").strip()
        zrodlo = po_pliku.get(dowod.rsplit(":", 1)[0])
        if not zrodlo or dowod not in (zrodlo.get("dowody") or []) or id(zrodlo) in zajete:
            odrzucone.append({"proces": str(w.get("proces") or "")[:60], "powod": "dowód spoza listy do nazwania"})
            continue
        nazwa, powod = nazwa_ludzka(str(w.get("proces") or ""), katalog)
        if powod:
            odrzucone.append({"proces": str(w.get("proces") or "")[:60], "powod": powod})
            continue
        zajete.add(id(zrodlo))
        przyjete.append({"nazwa": nazwa, "w_zdaniu": nazwa, "opis": _krotki_tekst(w.get("opis"), 160),
                         "nazwa_robocza": zrodlo.get("nazwa_robocza", ""), "dowod": dowod, "dowody": [dowod],
                         "obszar": "inne", "status": ZNANY if zrodlo.get("opisany") else SLAD, "udzial": 0,
                         "kroki": list(zrodlo.get("kroki") or []),
                         **({"gotowe": zrodlo["gotowe"]} if zrodlo.get("gotowe") else {}),
                         "rodzaje_sladow": rodzaje_sladow({"dowody": [dowod]})})
    nazwane = {id(x) for x in do} & zajete
    lista = [x for x in mapa.get("procesy_spoza_katalogu") or []]
    znane = {bez_ogonkow(x.get("nazwa") or "") for x in lista}
    lista += [x for x in przyjete if bez_ogonkow(x["nazwa"]) not in znane][:max(0, MAKS_SPOZA_LISTY - len(lista))]
    reszta = [x for x in do if id(x) not in nazwane]
    mapa["procesy_spoza_katalogu"] = lista
    mapa["spoza_do_nazwania"] = {"liczba": max(0, int((mapa.get("spoza_do_nazwania") or {}).get("liczba") or 0)
                                               - len(nazwane)), "procesy": reszta}
    return mapa, przyjete, odrzucone


def nazwa_ludzka(nazwa: str, katalog: dict | None = None) -> tuple[str, str]:
    """(nazwa do pokazania, powód odrzucenia). Polska nazwa czynności z polskimi znakami, nie narzędzie i nie dokument."""
    nazwa = MYSLNIK_OPISU_RE.split(str(nazwa or ""), 1)[0]
    if opis_narzedzia_ai(nazwa):
        return "", "opis narzędzia AI zamiast czynności"
    n = nazwa_do_pokazania(nazwa)
    if not n:
        return "", "nazwa pliku, angielska, techniczna albo krótsza niż trzy słowa"
    if "@" in nazwa or re.search(r"\b[A-ZĄĆĘŁŃÓŚŹŻ]{4,}\b", nazwa) or re.match(r"^\s*\d", nazwa):
        return "", "nazwa roli, skrótu albo narzędzia zamiast czynności"
    if NARZEDZIE_W_NAZWIE_RE.search(bez_ogonkow(n)):
        return "", "narzędzie albo dokument zamiast procesu"
    bez, gole = _slownik_ogonkow(katalog)
    braki = [w for w in re.findall(r"[a-ząćęłńóśźż]+", n.lower()) if w in bez and w not in gole]
    if braki:
        return "", f"słowo bez polskich znaków: {braki[0]}"
    return n, ""


def scal_spoza_katalogu(od_agentow: list[dict], z_plikow: list[dict], katalog: dict | None = None
                        ) -> tuple[list[dict], int, dict]:
    """Jedna grupa „Twoje procesy spoza listy”: najpierw procesy od agentów obszarów (sprawdzone dowody), potem te,
    które silnik sam znalazł w plikach; bez powtórzeń nazwy i pliku dowodu. Na listę trafiają tylko procesy z nazwą do
    pokazania; pozostałe idą do „do nazwania” (liczba i dowody dla agenta przy „Szukaj dalej”).
    Zwraca listę do zapisu, liczbę wszystkich i słownik do nazwania."""
    wynik, nazwy, pliki, bez_nazwy = [], set(), set(), []
    for x in list(od_agentow or []) + list(z_plikow or []):
        x = dict(x)
        if "nazwa_robocza" not in x:  # proces od agenta obszaru albo rozmowy: jego nazwę sprawdzamy miarą nazwa_ludzka
            x["nazwa_robocza"] = str(x.get("nazwa") or "")
            x["nazwa"], powod = nazwa_ludzka(x["nazwa_robocza"], katalog)
            if powod:
                x["powod"] = powod
        else:  # nazwa wzięta przez silnik z pliku: zostaje tylko po tej samej mierze, inaczej do nazwania przez model
            x["nazwa_silnika"] = str(x.get("nazwa") or "")
            x["nazwa"], _ = nazwa_ludzka(x["nazwa_silnika"], katalog) if x["nazwa_silnika"] else ("", "")
        klucz, plik = bez_ogonkow(str(x.get("nazwa") or "")), str(x.get("dowod") or "").rsplit(":", 1)[0]
        if (klucz and klucz in nazwy) or (plik and plik in pliki):
            continue
        pliki.add(plik)
        if not klucz:
            bez_nazwy.append(x)
            continue
        nazwy.add(klucz)
        x["w_zdaniu"] = x["nazwa"]
        # Te same pola co procesy katalogu, żeby strona mapy rysowała obie grupy jednym kodem.
        for pole, wartosc in (("w_zdaniu", x.get("nazwa")), ("obszar", "inne"), ("opis", ""), ("status", SLAD),
                              ("udzial", 0), ("dowody", [x.get("dowod")] if x.get("dowod") else []), ("kroki", [])):
            x.setdefault(pole, wartosc)
        for d in x.pop("dowody_opisu", None) or []:
            if d not in x["dowody"]:
                x["dowody"].append(d)
        x["rodzaje_sladow"] = rodzaje_sladow({"dowody": x["dowody"]})
        wynik.append(x)
    do_nazwania = {"liczba": len(bez_nazwy),
                   "procesy": [{"nazwa_robocza": x.get("nazwa_robocza", ""), "nazwa_silnika": x.get("nazwa_silnika", ""),
                                "dowody": (x.get("dowody") or [x.get("dowod")])[:MAKS_DOWODOW_SPOZA],
                                "rodzaj": x.get("rodzaj", ""),
                                **({"opisany": True} if x.get("status") == ZNANY else {}),
                                **({"kroki": x["kroki"]} if x.get("kroki") else {}),
                                **({"gotowe": x["gotowe"]} if x.get("gotowe") else {})}
                               for x in bez_nazwy][:MAKS_SPOZA_LISTY]}
    return wynik[:MAKS_SPOZA_LISTY], len(wynik) + len(bez_nazwy), do_nazwania
