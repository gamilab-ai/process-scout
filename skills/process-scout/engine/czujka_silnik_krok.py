"""Silnik Czujki firmy, narzędzia, prośby o dostęp, pamięć odpowiedzi i następny krok.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import re
from pathlib import Path

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
import czujka_przeglad as cpz  # przegląd dużego folderu, konfiguracja asystenta, obszary
from czujka_silnik_podstawy import (
    ALIASY_NARZEDZI, bez_ogonkow, ETYKIETY, FOLDER_WYNIKU, MAKS_BAJTOW, MAKS_PROSB, NIEZNANY, odmiana,
    POMIJANE_KATALOGI, sciezka_z_sekretem, SLAD, tresc_z_sekretami, WYMAGANE_DO_ZNANEGO, zakres_po_ludzku, ZNANY,
)
from czujka_silnik_wspolne import DOWOD_PLIKU_RE, INSTRUKCJE_FIRMY, odpowiedzi_tresci, procesy_planowane
from czujka_silnik_folder import jest_pominiety, Przeglad, w_kopii_folderu


# Narzędzia i prośby o dostęp ----------------------------------------------------------------

def dopasuj_narzedzia(katalog: dict, deklarowane: list[str]) -> tuple[list[dict], list[str]]:
    po_nazwie = {bez_ogonkow(n["nazwa"]): n for n in katalog["narzedzia"]}
    znane, nieznane = [], []
    for wpis in deklarowane:
        klucz = bez_ogonkow(wpis.strip())
        if not klucz:
            continue
        n = po_nazwie.get(klucz)
        if n is None and klucz in ALIASY_NARZEDZI:
            n = po_nazwie.get(bez_ogonkow(ALIASY_NARZEDZI[klucz]))
        if n is None:
            n = next((v for k, v in po_nazwie.items() if len(klucz) >= 4 and (klucz in k.split(" ") or k.startswith(klucz))), None)
        if n is None:
            nieznane.append(wpis.strip())
        elif n not in znane:
            znane.append(n)
    return znane, nieznane


def prosby_o_dostep(katalog: dict, narzedzia: list[dict], procesy: list[dict], nadane_warstwy: set[int]) -> tuple[list[dict], list[dict]]:
    """Prośby w kolejności warstw. Następna warstwa dopiero, gdy poprzednia dała mapę."""
    warstwa_rodzaju = {r["id"]: r["warstwa"] for r in katalog["rodzaje_narzedzi"]}
    rodzaj_nazwa = {r["id"]: r["nazwa"] for r in katalog["rodzaje_narzedzi"]}
    widac_cos = any(p["status"] != NIEZNANY for p in procesy)
    najwyzsza = max(nadane_warstwy | {1})
    dozwolona = najwyzsza + 1 if widac_cos else najwyzsza
    kandydaci = []
    for n in narzedzia:
        if n["rodzaj"] == "folder_firmy":
            continue
        warstwa = warstwa_rodzaju[n["rodzaj"]]
        if warstwa in nadane_warstwy:
            continue
        oswietla = [p for p in procesy if n["rodzaj"] in p["rodzaje_tropow"] and p["status"] != ZNANY]
        kandydaci.append((warstwa, -len(oswietla), n["nazwa"], n, oswietla))
    kandydaci.sort(key=lambda k: (k[0], k[1], k[2]))
    teraz, pozniej = [], []
    for warstwa, _, _, n, oswietla in kandydaci:
        prosba = {
            "narzedzie": n["nazwa"], "rodzaj": rodzaj_nazwa[n["rodzaj"]], "warstwa": warstwa,
            "zakres_tylko_odczyt": zakres_po_ludzku(n["rodzaj"]), "zakres_techniczny": n["dostep_tylko_odczyt"],
            "ryzyko_rodo": n["ryzyko_rodo"],
            "procesy": [p["nazwa"] for p in oswietla][:5], "liczba_procesow": len(oswietla),
        }
        if n["rodzaj"] == "poczta":
            prosba["uwaga"] = "Tylko Twoja skrzynka, bez skrzynek innych osób; do mapy trafiają metadane i etykiety, nie treść."
        if n["rodzaj"] == "kadry":
            prosba["uwaga"] = "Bez podłączania bazy. Kadry przygotowują zestawienie zbiorcze, Czujka czyta plik."
        if warstwa <= dozwolona and len(teraz) < MAKS_PROSB and oswietla:
            teraz.append(prosba)
        else:
            prosba["powod_pozniej"] = (
                "kolejna warstwa po dostępie do wcześniejszej" if warstwa > dozwolona
                else "limit trzech próśb na raz" if oswietla else "ten dostęp nie dołoży teraz procesu do mapy"
            )
            pozniej.append(prosba)
    return teraz, pozniej


# Następny krok -------------------------------------------------------------------------------

def _czytaj_folder(folder: Path, przeglad: Przeglad) -> "Callable[[str], str | None]":
    """Oryginalny tekst pliku z przeglądu (z polskimi znakami) dla szkicu i osoby. Tylko pliki,
    które przegląd już przyjął: bez sekretów, dowiązań, ukrytych ścieżek i folderu wyniku."""
    dozwolone = {p.sciezka for p in przeglad.pliki if not p.eksport}

    def czytaj(rel: str) -> str | None:
        if rel not in dozwolone:
            return None
        try:
            return (folder / rel).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return None
    return czytaj


def _osoba_z_linii(linia: str) -> str:
    """Wartość po etykiecie właściciela, do pierwszego przecinka: rola albo imię ze śladu."""
    wartosc = re.split(r"[:|]", linia, maxsplit=1)[-1]
    wartosc = re.split(r"[,;(]| - ", wartosc.replace("*", "").replace("`", ""))[0].strip(" .|")
    return wartosc if 2 <= len(wartosc) <= 40 and nk.czysty_tekst(wartosc) else ""


def _brakujace(razem: set[str]) -> list[str]:
    """Czego brakuje do opisu: kto odpowiada, jak to wygląda po kolei, po czym widać, że gotowe."""
    trojka = _trojka_z_pol(razem)
    return [pole for klucz, pole in (("kto", "wlasciciel"), ("jak", "kroki"), ("wynik", "wyjscie")) if klucz not in trojka]


def _trojka_z_pol(pola: set[str]) -> set[str]:
    """Kto, jak i po czym widać, że gotowe, z pól opisu: kto to właściciel, jak to kroki albo programy."""
    wynik = set()
    if "wlasciciel" in pola:
        wynik.add("kto")
    if pola & {"kroki", "narzedzia"}:
        wynik.add("jak")
    if "wyjscie" in pola:
        wynik.add("wynik")
    return wynik


def zastosuj_pamiec(procesy: list[dict], wpisy: list[dict],
                    dowod_ok: "Callable[[str], bool] | None" = None) -> tuple[list[dict], list[str]]:
    """Pola z odpowiedzi właściciela dołączają do opisu procesu; „nie prowadzimy” zdejmuje
    proces z mapy i z pokrycia. Status liczy się tą samą zasadą: właściciel, wejście i wyjście. Z `dowod_ok` potwierdzony
    opis z pliku, którego dowód nie przechodzi już sprawdzenia (plik z sekretami, plik pominięty), nie liczy się wcale:
    ani do pól, ani do treści w PROCESY_FIRMY.md (recenzja 0.1.31, runda 3)."""
    if dowod_ok is not None:
        wpisy = [w for w in wpisy if not (w.get("rodzaj") == nk.SZKIC and w.get("status") == nk.POTWIERDZONE
                                          and DOWOD_PLIKU_RE.match(str(w.get("dowod") or ""))
                                          and not dowod_ok(str(w["dowod"])))]
    pola = nk.zaliczone_pola(wpisy)
    nie = nk.procesy_nie_dotyczy(wpisy)
    tresci = odpowiedzi_tresci(wpisy)
    # Opis z plików, który właściciel potwierdził (dobór braków 0.1.25, szkic z kroku): dowód plik:linia i data.
    potwierdzone: dict[str, dict[str, dict]] = {}
    for w in wpisy:
        if (w.get("rodzaj") == nk.SZKIC and w["status"] == nk.POTWIERDZONE and w.get("bramka")
                and DOWOD_PLIKU_RE.match(str(w.get("dowod") or ""))
                and (dowod_ok is None or dowod_ok(str(w["dowod"])))):
            potwierdzone.setdefault(w["proces"], {})[w["pole"]] = {"dowod": w["dowod"], "data": w.get("data", "")}
    for p in procesy:
        if potwierdzone.get(p["nazwa"]):
            p["potwierdzone_z_plikow"] = potwierdzone[p["nazwa"]]
        if tresci.get(p["nazwa"]):
            # Treść odpowiedzi do pliku dla agentów (seria do 100%, 0.1.24): opis procesu słowami właściciela.
            p["opis_z_odpowiedzi"] = {k: v for k, v in tresci[p["nazwa"]].items() if k in (pola.get(p["nazwa"]) or {})}
        dodane = set(pola.get(p["nazwa"]) or {})
        if not dodane or p["status"] == ZNANY and len(p["pola_opisu"]) == len(ETYKIETY):
            continue
        czesciowy = p.get("_czesciowy") or {}
        razem = set(p["pola_opisu"]) | set(czesciowy.get("pola") or []) | set(p.get("pola_z_plikow") or []) | dodane
        p["pola_z_odpowiedzi"] = sorted(dodane)
        trojka = _trojka_z_pol(razem)
        z_etykiet = set(p["pola_opisu"]) | set(czesciowy.get("pola") or []) | dodane
        if all(k in z_etykiet for k in WYMAGANE_DO_ZNANEGO) or len(trojka) == 3:
            p["status"] = ZNANY
            p["poziom_dojrzalosci"] = 3 if len(razem) == len(ETYKIETY) else 2
            p["plik_opisu"] = p["plik_opisu"] or czesciowy.get("plik") or f"{FOLDER_WYNIKU}/{nk.PLIK_PAMIECI}"
            p["pola_opisu"] = sorted(razem)
            p["udzial"] = 1.0
        else:
            p["udzial"] = max(float(p.get("udzial") or 0.0), round(len(trojka) / 3, 4))
            if p["status"] == NIEZNANY:
                p["status"], p["poziom_dojrzalosci"] = SLAD, 1
    # Proces, który firma dopiero planuje (piąta odpowiedź serii): zostaje brakiem, więc procent się nie zmienia, ale
    # seria, następny krok i blok „Czego u Ciebie nie widać” o niego nie pytają. Opisany proces nie jest już planem.
    planowane = procesy_planowane(wpisy)
    for p in procesy:
        if p["nazwa"] in planowane and p["status"] != ZNANY:
            p["planowany"] = True
        else:
            p.pop("planowany", None)
    return [p for p in procesy if p["nazwa"] not in nie], sorted(n for n in nie if any(p["nazwa"] == n for p in procesy))


def lista_czynnosci(nazwy: list[str]) -> str:
    """„a”, „a oraz b”, „a, b oraz c”: czynności z katalogu w jednym zdaniu. „Oraz”, bo nazwy czynności
    same mają w sobie „i” („wystawianie faktur i korekt”)."""
    nazwy = [n for n in nazwy if n][:3]
    if len(nazwy) <= 1:
        return "".join(nazwy)
    return ", ".join(nazwy[:-1]) + " oraz " + nazwy[-1]


# Gdzie właściciel zwykle pisze do zespołu, z rozmowy startowej („Messenger, WhatsApp”).
KANALY = (("messenger", "na Messengerze"), ("whatsapp", "na WhatsAppie"), ("slack", "na Slacku"),
          ("teams", "w Teams"), ("telegram", "na Telegramie"), ("signal", "na Signalu"))


def kanal_zespolu(wywiad: dict) -> str:
    tekst = bez_ogonkow(" ".join(str(wywiad.get(k) or "") for k in ("narzedzia", "dokumenty")))
    return next((kanal for slowo, kanal in KANALY if re.search(r"\b" + slowo, tekst)), "")


# Którędy pisać do konkretnej osoby, z plików firmy (zgłoszenie Mirka 20.10.2026: „przecież masz info, że z Magdą
# komunikujesz się przez @task”). Czujka czyta tylko instrukcje asystenta na górze folderu i pliki tekstowe, które te
# instrukcje wskazują (opis zespołu, role, reguły), tylko do odczytu, tą samą bramką co dowody: bez folderów do pominięcia,
# sekretów w żadnej części ścieżki, dowiązań, ukrytych katalogów spoza listy, plików Czujki, rejestrów i archiwów.
# Liczy się zdanie, które nazywa tę osobę (imię wielką literą, z odmianą) i mówi o kontakcie z nią; kanał bierze się
# z tej części zdania, w której stoi imię, więc kanał innej osoby z tego samego zdania nie przechodzi (recenzja 0.1.26).
SLOWA_KONTAKTU_RE = re.compile(r"\b(komunik|kontakt|wiadomo|pisz|pisze|pisac|napisz|rozmaw|rozmow|przekazuj|zglasz)")
ZDANIE_RE = re.compile(r"(?<=[.!?;])\s+")
# Część zdania o jednej osobie: przecinek, średnik albo spójnik przed kolejnym imieniem („…, a z Tomkiem na Slacku”).
CZESC_ZDANIA_RE = re.compile(r"\s*,?\s+(?:a|i|oraz|natomiast|zaś)\s+(?=(?:z|ze|do|dla|od)\s+[A-ZĄĆĘŁŃÓŚŹŻ]|[A-ZĄĆĘŁŃÓŚŹŻ])"
                             r"|\s*;\s*")
# Rola asystenta tylko wprost jako droga („przez @task”) albo w nawiasie zaraz po imieniu („Magda (@task)”); uchwyt
# osoby z podkreślnikiem („@magda_kowalska”) nie jest rolą.
ROLA_PRZEZ_RE = re.compile(r"\bprzez\s+`?@([a-z][a-z0-9-]{1,30})\b(?![_.@]\w)")
ROLA_W_NAWIASIE = r"\s*\(\s*`?@([a-z][a-z0-9-]{1,30})`?\s*\)"
NARZEDZIE_PRZY_KANALE_RE = re.compile(r"\b(?:przez|w|na|via)\s+`?([A-Z][a-z0-9]+[A-Z][A-Za-z0-9]+)`?")
# Narzędzia AI i do publikacji nie są kanałem do osoby, nawet w zdaniu o wiadomościach („pisze w ChatGPT”).
NIE_KANALY = {"chatgpt", "openai", "powerpoint", "youtube", "tiktok", "github", "gitlab", "chatgpt-5", "notebooklm"}
# Imię pisane wielką literą i końcówki odmiany z zamkniętej listy (po zdjęciu polskich znaków), bez „Janusza” dla Jana
# i bez słowa „ani” dla Ani (recenzja 0.1.26).
KONCOWKI_IMIENIA = ("", "a", "y", "i", "ie", "zie", "e", "o", "u", "iem", "em", "owi", "ka", "kiem", "ku", "ce", "ki")
SLOWA_PRZED_IMIENIEM = {"pan", "pani", "panem", "panią", "nasz", "nasza", "nasze", "naszej", "mój", "moja", "moje",
                        "ta", "ten", "osoba", "kolega", "koleżanka", "z", "ze", "do", "dla"}
ROZSZERZENIA_KANALU = (".md", ".txt", ".markdown")
ODWOLANIE_KANALU_RE = re.compile(r"`([^`\s]{3,160}\.(?:md|txt|markdown))`|\]\(([^)\s]{3,160}\.(?:md|txt|markdown))\)"
                                 r"|(?<![\w@])@([\w./-]{3,160}\.(?:md|txt|markdown))", re.IGNORECASE)
MAKS_PLIKOW_KANALU = 80
MAKS_KANALOW_OSOBY = 2


def _bez_ogonkow_z_wielkoscia(tekst: str) -> str:
    return (tekst or "").translate(cpz._POLSKIE)


def imie_z_odpowiedzi(osoba: str) -> str:
    """Pierwsze słowo, które jest imieniem: bez „pani”, „nasza”, „z” i podobnych na początku („pani Magda” → „Magda”)."""
    slowa = re.findall(r"[^\W\d_]+", osoba or "")
    for slowo in slowa:
        if slowo.lower() not in SLOWA_PRZED_IMIENIEM:
            return slowo
    return ""


def wzor_imienia(osoba: str) -> "re.Pattern[str] | None":
    """Wzorzec imienia z odmianą, wielką literą na początku, na tekście bez polskich znaków („Magda” trafia w „Magdą”,
    „Magdzie”; „Tomek” w „Tomka”, „Tomkiem”). Krótsze niż 3 litery: brak wzorca."""
    imie = _bez_ogonkow_z_wielkoscia(imie_z_odpowiedzi(osoba))
    if len(imie) < 3:
        return None
    imie = imie[:1].upper() + imie[1:].lower()
    rdzenie = {imie: ("",)}
    if imie[-1] in "aeiouy":
        rdzenie[imie[:-1]] = KONCOWKI_IMIENIA[1:]
    if imie.endswith("ek"):
        rdzenie[imie[:-2] + "k"] = KONCOWKI_IMIENIA[1:]
    if imie[-1] not in "aeiouy" and not imie.endswith("ek"):
        rdzenie[imie] = KONCOWKI_IMIENIA
    czesci = [re.escape(r) + "(?:" + "|".join(re.escape(k) for k in koncowki) + ")"
              for r, koncowki in rdzenie.items() if len(r) >= 2]
    return re.compile(r"(?<![\w@])(?:" + "|".join(czesci) + r")(?!\w)")


def rdzenie_imienia(osoba: str) -> tuple[str, ...]:
    """Rdzenie imienia bez polskich znaków (do testów i opisu): „Magda” → („magd”, „magda”)."""
    imie = bez_ogonkow(imie_z_odpowiedzi(osoba))
    if len(imie) < 3:
        return ()
    rdzenie = {imie}
    if imie[-1] in "aeiouy":
        rdzenie.add(imie[:-1])
    if imie.endswith("ek"):
        rdzenie.add(imie[:-2] + "k")
    return tuple(sorted(r for r in rdzenie if len(r) >= 2))


def _plik_kanalu(folder: Path, rel: str, pominiete: list[str], *, instrukcja: bool = False) -> Path | None:
    """Ta sama bramka co dowody (`_czytaj_dowod`): plik w folderze firmy, bez dowiązań na drodze, bez sekretów w żadnej
    części ścieżki, ukrytych katalogów spoza listy, katalogów zależności, plików Czujki, folderu wyniku, rejestrów
    i archiwów. Instrukcje asystenta z górnego poziomu przechodzą bez filtra ukrytych katalogów."""
    bezp = cpz.bezpieczna_rel(rel.strip())
    if bezp is None or not bezp.parts or bezp.parts[0] == FOLDER_WYNIKU:
        return None
    if sciezka_z_sekretem(bezp.parts) or any(c in POMIJANE_KATALOGI for c in bezp.parts):
        return None
    if jest_pominiety(bezp.parts, pominiete) or w_kopii_folderu(folder, bezp.parts) or any(cpz.wlasny_plik_czujki(c) for c in bezp.parts):
        return None
    if not instrukcja:
        if not bezp.name.lower().endswith(ROZSZERZENIA_KANALU) or not cpz.plik_w_ukrytym_dozwolony(bezp.parts):
            return None
        # Rejestry, dzienniki, decyzje i archiwa opisują to, co było, nie to, którędy pisze się dziś.
        prosta = bez_ogonkow(str(bezp))
        if cpz.REJESTR_RE.search(prosta) or cpz.ARCHIWUM_RE.search(prosta) or REJESTR_KANALU_RE.search(prosta):
            return None
    baza = folder.resolve()
    sciezka = folder / Path(*bezp.parts)
    try:
        if sciezka.resolve() != baza / Path(*bezp.parts) or not sciezka.is_file():
            return None
        if sciezka.stat().st_size > MAKS_BAJTOW:
            return None
        # Plik z kluczami pod zwykłą nazwą nie jest drogą kontaktu (0.1.31), tak jak w dowodach mapy.
        if tresc_z_sekretami(sciezka.read_text(encoding="utf-8", errors="ignore")):
            return None
    except OSError:
        return None
    return sciezka


# Dzienniki po angielsku i lekcje: tak samo historia, nie droga kontaktu dziś (recenzja 0.1.26).
REJESTR_KANALU_RE = re.compile(r"(register|decision|lekcj|journal)")


def _pliki_kanalu(folder: Path, pominiete: list[str]) -> list[Path]:
    """Instrukcje asystenta na górze folderu i pliki tekstowe, które wskazują (także bez ukośnika i jako import
    „@ścieżka”), w kolejności wskazania, najwyżej `MAKS_PLIKOW_KANALU`."""
    pliki: list[Path] = []
    for nazwa in INSTRUKCJE_FIRMY:
        sciezka = _plik_kanalu(folder, nazwa, pominiete, instrukcja=True)
        if sciezka is not None and sciezka not in pliki:
            pliki.append(sciezka)
    for indeks in list(pliki):
        try:
            tekst = indeks.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in ODWOLANIE_KANALU_RE.finditer(tekst):
            if len(pliki) >= MAKS_PLIKOW_KANALU:
                return pliki
            rel = next(g for g in m.groups() if g)
            rel = rel[2:] if rel.startswith("./") else rel
            sciezka = _plik_kanalu(folder, rel, pominiete)
            if sciezka is not None and sciezka not in pliki:
                pliki.append(sciezka)
    return pliki


def kanaly_z_linii(linia: str, imie_re: "re.Pattern[str] | None" = None) -> list[str]:
    """Kanały kontaktu nazwane w części zdania o tej osobie: rola asystenta jako droga („przez @task” albo „Magda
    (@task)”), narzędzie po „przez”, „w” albo „na” („przez AgentComms”) i komunikator z listy („na WhatsAppie”)."""
    wynik: list[str] = []
    rola = ROLA_PRZEZ_RE.search(linia)
    if rola is None and imie_re is not None:
        tekst = _bez_ogonkow_z_wielkoscia(linia)
        for m in imie_re.finditer(tekst):
            w_nawiasie = re.match(ROLA_W_NAWIASIE, tekst[m.end():])
            if w_nawiasie:
                rola = w_nawiasie
                break
    if rola:
        wynik.append(f"przez @{rola.group(1)}")
    znane = {slowo for slowo, _ in KANALY}
    for m in NARZEDZIE_PRZY_KANALE_RE.finditer(linia):
        nazwa = m.group(1)
        prosta = bez_ogonkow(nazwa)
        if prosta not in NIE_KANALY and not any(prosta.startswith(z) for z in znane):
            wynik.append(f"przez {nazwa}")
    prosta = bez_ogonkow(linia)
    wynik += [kanal for slowo, kanal in KANALY if re.search(r"\b" + slowo, prosta)]
    return list(dict.fromkeys(wynik))


POCZATEK_ZDANIA_RE = re.compile(r"^[\s\-*#>|`(\[\d.)]*")


def _imie_w_czesci(czesc: str, imie_re: "re.Pattern[str]", imie: str, pierwsza: bool) -> bool:
    """Imię w części zdania. Na początku zdania wielka litera nic nie mówi, więc tam liczy się tylko imię w mianowniku
    („Marka i identyfikacja” to nie Marek, recenzja 0.1.26)."""
    tekst = _bez_ogonkow_z_wielkoscia(czesc)
    poczatek = len(POCZATEK_ZDANIA_RE.match(tekst).group(0)) if pierwsza else -1
    return any(m.start() != poczatek or m.group(0) == imie for m in imie_re.finditer(tekst))


def kanal_osoby(folder: Path | None, osoba: str, pominiete: list[str] | None = None) -> str:
    """Najczęściej nazwane w plikach firmy kanały kontaktu z tą osobą (najwyżej dwa), na przykład „przez AgentComms
    albo na WhatsAppie”. Pusty napis, gdy pliki o tym nie mówią."""
    imie_re = wzor_imienia(osoba)
    if folder is None or imie_re is None:
        return ""
    imie = _bez_ogonkow_z_wielkoscia(imie_z_odpowiedzi(osoba))
    imie = imie[:1].upper() + imie[1:].lower()
    licznik: dict[str, int] = {}
    for sciezka in _pliki_kanalu(folder, pominiete or []):
        try:
            tekst = sciezka.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if tresc_z_sekretami(tekst):
            continue
        for linia in tekst.splitlines():
            # Zdanie, nie cała linia: długi akapit wymienia wiele osób i ról naraz.
            for zdanie in ZDANIE_RE.split(linia):
                if len(zdanie) > MAKS_ZDANIA_KANALU or not nk.czysty_tekst(zdanie):
                    continue
                if not SLOWA_KONTAKTU_RE.search(bez_ogonkow(zdanie)):
                    continue
                for nr, czesc in enumerate(CZESC_ZDANIA_RE.split(zdanie)):
                    if czesc and _imie_w_czesci(czesc, imie_re, imie, nr == 0):
                        for kanal in kanaly_z_linii(czesc, imie_re):
                            licznik[kanal] = licznik.get(kanal, 0) + 1
    najlepsze = sorted(licznik, key=lambda k: -licznik[k])[:MAKS_KANALOW_OSOBY]
    # Drugi kanał tylko, gdy pliki nazywają go więcej niż raz: pojedyncze zdanie o czymś innym („poprawiony przez @cso
    # według Magdy”) nie trafia na ekran obok kanału, który pliki powtarzają (recenzja 0.1.26, folder firmy).
    najlepsze = najlepsze[:1] + [k for k in najlepsze[1:] if licznik[k] >= 2]
    return " albo ".join(najlepsze)


MAKS_ZDANIA_KANALU = 300


def imie_adresata(osoba: str) -> str:
    """Imię tak, jak napisał właściciel, z wielką literą na początku („magda” → „Magda”)."""
    osoba = re.sub(r"\s+", " ", osoba or "").strip()
    return osoba[:1].upper() + osoba[1:]


# Zgłoszenie z 16.10.2026: odpowiedź „Ja, zapisuję decyzje w Notion” na pytanie, kto to robi, wracała w następnym kroku
# jako „wiadomość do osoby z zespołu” o tym samym procesie. Właściciel nie jest osobą, do której pisze sam do siebie.
SLOWA_WLASCICIELA = {"ja", "sam", "sama", "osobiscie", "wlasciciel", "wlascicielka"}
# Odpowiedź z drugą osobą albo zastrzeżeniem („Ja i Tomek”, „Ja nie, robi to Ania”) zostaje śladem osoby jak dotąd.
SLOWA_DRUGIEJ_OSOBY = {"i", "z", "ze", "oraz", "razem", "ale", "nie"}


def odpowiada_wlasciciel(tresc: str) -> bool:
    """Właściciel sam: „Ja”, „Sam to robię”, „Właściciel”, „To ja”, „Mirek (ja)” albo czasownik w pierwszej osobie
    na początku („Zapisuję je w Notion”, „Robię to sam”). Zaimek po polsku często się pomija."""
    slowa = re.findall(r"[^\W\d_]+", (tresc or "").lower())
    if not slowa:
        return False
    proste = [bez_ogonkow(s) for s in slowa]
    if SLOWA_DRUGIEJ_OSOBY & set(proste):
        return False
    if proste[0] in SLOWA_WLASCICIELA or (len(slowa[0]) > 3 and slowa[0].endswith(("ę", "em"))):
        return True
    return bool(SLOWA_WLASCICIELA & set(proste))


def nastepny_krok(katalog: dict, procesy: list[dict], teraz: list[dict], wpisy: list[dict],
                  czytaj: "Callable[[str], str | None]", kanal: str = "", przejrzane: int = 0, *,
                  folder: Path | None = None, pominiete: list[str] | None = None) -> dict:
    obszary = {o["id"]: o["nazwa"] for o in katalog["obszary"]}
    osoby_z_odp = {proces: wpis for proces, wpis in nk.osoby_z_odpowiedzi(wpisy).items()
                   if not odpowiada_wlasciciel(wpis[0])}
    wejscie = []
    for p in procesy:
        if p.get("planowany"):
            continue  # firma dopiero to planuje: krok o ten proces nie pyta
        czesciowy = p.get("_czesciowy") or {}
        osoba, dowod = osoby_z_odp.get(p["nazwa"], ("", ""))
        if not osoba and p.get("_osoba"):
            rel, nr = p["_osoba"]
            tekst = czytaj(rel) or ""
            linie = tekst.splitlines()
            osoba = _osoba_z_linii(linie[nr - 1]) if 0 < nr <= len(linie) else ""
            dowod = f"{rel}:{nr}" if osoba else ""
        razem = (set(p["pola_opisu"]) | set(czesciowy.get("pola") or []) | set(p.get("pola_z_odpowiedzi") or [])
                 | set(p.get("pola_z_plikow") or []))
        # Pytanie to ostatnia deska (Mirek 12.10.2026): gdy pliki albo konfiguracja asystenta mówią,
        # kto to robi i jak, Czujka o ten proces nie pyta.
        opisany = p["status"] == ZNANY or {"kto", "jak"} <= set(p.get("opis_z_plikow") or {})
        brakujace = _brakujace(razem)
        wejscie.append({
            "nazwa": p["nazwa"], "obszar": obszary.get(p["obszar"], p["obszar"]),
            "poziom": 2 if czesciowy else (1 if p["status"] != NIEZNANY else 0),
            "znany": opisany, "kluczowy": p["kluczowy_na_start"],
            "brakujace": brakujace,
            # Pliki mówią, kto prowadzi proces: silnik pyta o pierwszą brakującą część, nie o osobę. Bez braków (linia
            # z asystentem daje też programy) zostaje dawna droga: pytanie o osobę zamienione niżej na pytanie o kroki,
            # a po odpowiedzi zdejmowane przez `bez_odpowiedzianych`.
            "wlasciciel_znany": ("kto" in (p.get("opis_z_plikow") or {}) and "wlasciciel" not in brakujace
                                 and bool(brakujace)),
            "karta_plik": czesciowy.get("plik", ""), "linie_karty": [], "pola_karty": len(czesciowy.get("pola") or []),
            "osoba": osoba, "osoba_dowod": dowod, "podpowiedz": p.get("typowy_wlasciciel", ""),
            "w_zdaniu": p.get("w_zdaniu", ""), "przyklad_wejscia": p.get("wejscie", ""),
            "przyklad_wyjscia": p.get("wyjscie", ""),
        })
    w_zdaniu = {p["nazwa"]: nk.co_w_zdaniu(p) for p in procesy}
    prosby = [{"klucz": r["narzedzie"], "nazwa": r["narzedzie"], "zakres": r["zakres_tylko_odczyt"],
               "warstwa": r["warstwa"], "obszar": "", "liczba_procesow": r["liczba_procesow"],
               "odblokuje": lista_czynnosci([w_zdaniu.get(n, "") for n in r["procesy"][:2]])} for r in teraz]
    pytania = {p["klucz"]: p["pytanie"] for p in katalog.get("pola_opisu_procesu") or []}
    do_osoby = {p["klucz"]: p["pytanie_do_osoby"] for p in katalog.get("pola_opisu_procesu") or []
                if p.get("pytanie_do_osoby")}
    nazwy = tuple(n["nazwa"].split(" (")[0] for n in katalog.get("narzedzia") or [])
    # Wszyscy kandydaci w kolejności silnika, filtr, dopiero potem `MAKS_KROKOW`: gdy filtr nic nie zdejmuje, wybór
    # jest ten sam co z limitem silnika (jeden krok na obszar, potem dopełnienie), a zdjęty krok zastępuje kolejny.
    kroki = nk.wybierz_kroki(wejscie, prosby, wpisy, czytaj, pytania_pol=pytania, pytania_osoby=do_osoby,
                             kanal=kanal, nazwy_narzedzi=nazwy, min_pol_szkicu=1,
                             limit=len(wejscie) + len(prosby) + nk.MAKS_KROKOW)
    kroki = pytania_z_kontekstem(kroki, procesy, przejrzane, pytania)
    kroki = bez_odpowiedzianych(kroki, wpisy)[:nk.MAKS_KROKOW]
    for n, k in enumerate(kroki, start=1):
        k["numer"] = n
        # Wiadomość do osoby z zespołu wskazuje kanał do tej osoby z plików firmy, gdy pliki o nim mówią.
        if k["typ"] == nk.OSOBA and (gdzie := kanal_osoby(folder, k.get("osoba", ""), pominiete)):
            k["odpowiedz"] = nk.ODPOWIEDZ_OSOBY.format(kto=imie_adresata(k["osoba"]), gdzie=gdzie)
    return nk.wynik_nastepnego_kroku(kroki, wpisy)


def bez_odpowiedzianych(kroki: list[dict], wpisy: list[dict]) -> list[dict]:
    """Zgłoszenie z Czujki 0.1.20, 19.10.2026: pytanie „jak to wygląda po kolei” (pytanie o osobę zamienione przez
    `pytania_z_kontekstem`) wracało po odpowiedzi, bo silnik sprawdzał odpowiedź o osobę, a nie o kroki. Pytanie,
    którego każda część ma już odpowiedź w pamięci, nie wraca. Odrzucony szkic zostaje, bo wraca raz jako pytanie."""
    zamkniete = nk.zamkniete_pola(wpisy)
    odpowiedziane_id = {(w["id"], w["pole"]) for w in wpisy if w["status"] != nk.CZEKA}
    wynik = []
    for k in kroki:
        pola = k.get("pola") or []
        if k.get("typ") == nk.PYTANIE and pola and all((k["proces"], f) in zamkniete for f in pola):
            continue
        if pola and all((k["id"], f) in odpowiedziane_id for f in pola):
            continue
        wynik.append(k)
    return wynik


def pytania_z_kontekstem(kroki: list[dict], procesy: list[dict], przejrzane: int, pytania: dict[str, str]) -> list[dict]:
    """Pytanie do właściciela mówi jednym zdaniem, czego Czujka szukała i gdzie. Gdy pliki mówią, kto prowadzi
    proces, a brakuje tylko tego, jak to wygląda, pytanie dotyczy kroków, nie osoby."""
    po_nazwie = {p["nazwa"]: p for p in procesy}
    gdzie = (f"Przejrzałem {odmiana(przejrzane, 'plik', 'pliki', 'plików')} i konfigurację asystenta."
             if przejrzane else "Przejrzałem folder i konfigurację asystenta.")
    for k in kroki:
        p = po_nazwie.get(k.get("proces"))
        if k.get("typ") != nk.PYTANIE or not p:
            continue
        opis = p.get("opis_z_plikow") or {}
        co = nk.co_w_zdaniu(p)
        if "kto" in opis and "jak" not in opis and k.get("pola") in ([nk.POLE_PROWADZENIE], ["wlasciciel"], ["kroki"]):
            # Od 0.1.23 silnik sam pyta o kroki procesu ze znanym właścicielem (`wlasciciel_znany`), z tym samym
            # identyfikatorem co dawna zamiana; zamiana pytania o osobę zostaje dla wejść bez tej flagi.
            k["pola"] = ["kroki"]
            k["id"] = nk.id_kroku(nk.PYTANIE, p["nazwa"], ["kroki"])
            k["zdanie"] = (f"{gdzie} Widzę, kto u Was prowadzi {co}, ale nie widzę, jak to wygląda po kolei. "
                           + pytania.get("kroki", nk.PYTANIA_POL["kroki"]).replace("{co}", co))
            k["odpowiedz"] = "Wystarczy jedno zdanie."
        elif "kto" in opis and len(k.get("pola") or []) == 1 and k["pola"][0] not in (nk.POLE_PROWADZENIE, "wlasciciel"):
            k["zdanie"] = f"{gdzie} Widzę, kto u Was prowadzi {co}. {k['zdanie']}"
        elif "jak" in opis and opis["jak"].get("zrodlo") == "złącze":
            k["zdanie"] = f"{gdzie} W podłączonym programie widzę stronę z opisem tej pracy, ale nie widzę, kto ją prowadzi. {k['zdanie']}"
        elif not k["zdanie"].startswith("Nie widzę"):
            k["zdanie"] = f"{gdzie} Widzę ślady tej pracy, ale nie widzę, kto ją prowadzi. {k['zdanie']}" \
                if p["status"] != NIEZNANY and k.get("pola") == [nk.POLE_PROWADZENIE] else f"{gdzie} {k['zdanie']}"
        else:
            k["zdanie"] = f"{gdzie} {k['zdanie']}"
    return kroki
