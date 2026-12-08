"""Silnik Czujki firmy, wzorce automatyzacji, gdzie szukamy dalej, braki mapy, zdania przeglądu i podfoldery firm.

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
import czujka_zrodla as czz  # eksporty narzędzi spoza złączy: tylko nagłówki i liczba wierszy
from czujka_silnik_podstawy import (
    bez_ogonkow, FOLDER_HISTORII_MAP, FOLDER_WYNIKU, MAKS_BAJTOW, MAKS_HISTORII_MAP, odmiana, PLIKI_OPISU_FIRMY,
    POMIJANE_KATALOGI, procent_pl, SCIEZKI_OPISU_FIRMY, SEKRETNY_FOLDER_RE, SLAD, SLOWA_OBSZAROW_BOLU, WZORCE, ZNANY,
)
from czujka_silnik_wspolne import (
    AUTOMAT, AUTOMAT_W_LINII_RE, bez_opisu, CONTRACT_WZORCOW, DOWOD_PLIKU_RE, ETYKIETA_AUTOMATU,
    ETYKIETA_AUTOMATU_ZAPAS, INNE, JAK_PODLACZYC, jak_podlaczyc, KLUCZ_AUTOMATOW_FIRMY, KLUCZ_DLA_AGENTOW,
    KLUCZ_OSTATNICH_OPCJI, KLUCZ_PROPOZYCJI, KLUCZ_PROPOZYCJI_PRZED, KOLEJNOSC_TRUDNOSCI, KONIEC_PLANU,
    LINIA_DLA_AGENTOW, MAKS_OPCJI, MAKS_WZORCOW_PROCESU, MALO_BRAKOW, NAGLOWEK_OPCJI, _opcja, OPCJA_INNE, OPIS,
    OSOBA_OPCJA, PLIK_AUTOMATU_RE, PLIKI, PLIKI_INSTRUKCJI, POZIOM_W_ZDANIU, PROCENT_DO_AUTOMATYZACJI,
    procesy_planowane, PROPOZYCJE_AUTOMATY, PROPOZYCJE_PYTANIA, PYTANIE_OPCJA, _wersja_krotka, _wielka, WYSTARCZY_NUMER,
    _wzorce_przy_procesie, ZDANIE_AUTOMATU, ZDANIE_DLA_AGENTOW, zdanie_listy_mapy, zdanie_nowych, zdanie_opisanych,
    ZDANIE_PROCENTU, ZLACZA_APLIKACJI, ZLACZE_RODZAJU, zostalo_do_przegladu, ZRODLO,
)
from czujka_silnik_folder import jest_pominiety, kopia_folderu
from czujka_silnik_krok import lista_czynnosci
from czujka_silnik_procesy import _ranga_obszarow
from czujka_silnik_obszary import linia_zrodel


def _odkryje(procesy: list[dict], rodzaje: set[str], katalog: dict) -> str:
    """Czynności, które Czujka pozna z danego rodzaju narzędzia: najpierw z rozmowy, potem kluczowe."""
    kandydaci = sorted((p for p in procesy if p["status"] != ZNANY and set(p.get("rodzaje_tropow") or []) & rodzaje),
                       key=lambda p: (not p.get("z_rozmowy"), not p.get("kluczowy_na_start"), p["id"]))
    return lista_czynnosci([nk.co_w_zdaniu(p) for p in kandydaci][:2])
def wczytaj_wzorce(sciezka: Path | None = None) -> dict:
    """Katalog wzorców z pakietu. Brak albo zły plik daje pusty katalog, więc mapa nie ma pustej sekcji."""
    try:
        dane = json.loads(Path(sciezka or WZORCE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(dane, dict) or dane.get("contract") != CONTRACT_WZORCOW or not isinstance(dane.get("wzorce"), list):
        return {}
    return dane


# Test czytelnika 0.1.28 (CZYT-0128-J168): sklep z herbatą dostał przy zamknięciu sprzedaży automat „Dostęp nadawany
# po opłaceniu” (dostęp do kursu albo usługi), bo wzorzec stoi też przy tym procesie. Wzorzec, który zakłada sprzedaż
# dostępu, polecamy tylko firmie, która ma na mapie ślad albo opis nadawania dostępów.
WZORCE_TYLKO_Z_PROCESEM = {"wz_dostep_po_platnosci": ("obs_dostepy",)}


def wzorzec_dla_firmy(w: dict, procesy: list[dict] | None) -> bool:
    """Wzorzec z warunkiem procesu pasuje tylko, gdy ten proces ma na mapie ślad albo opis. Bez listy procesów
    (wywołanie bez mapy) warunek nie działa."""
    wymagane = WZORCE_TYLKO_Z_PROCESEM.get(str(w.get("id") or ""))
    if not wymagane or procesy is None:
        return True
    return any(isinstance(x, dict) and x.get("id") in wymagane and x.get("status") in (ZNANY, SLAD) for x in procesy)


def wzorce_procesu(p: dict, wzorce: dict | None, maks: int = MAKS_WZORCOW_PROCESU,
                   procesy: list[dict] | None = None) -> list[dict]:
    """Najwyżej dwa wzorce do polecenia przy procesie opisanym do końca. Proces częściowy, bez opisu albo spoza listy
    nie dostaje żadnego: automatyzujemy pracę, którą już znamy. Automatu, który firma już ma, nie polecamy, a wzorca
    z warunkiem procesu firmie bez tego procesu też nie (`procesy`: wszystkie procesy mapy)."""
    juz = set(p.get(KLUCZ_AUTOMATOW_FIRMY) or [])
    return [w for w in _wzorce_przy_procesie(p, wzorce) if w.get("id") not in juz and wzorzec_dla_firmy(w, procesy)][:maks]


def automaty_obecne(p: dict, wzorce: dict | None, maks: int = MAKS_WZORCOW_PROCESU) -> list[dict]:
    """Wzorce, które firma przy tym procesie już ma: przy nich mapa mówi „Masz już automat”."""
    juz = set(p.get(KLUCZ_AUTOMATOW_FIRMY) or [])
    return [w for w in _wzorce_przy_procesie(p, wzorce) if w.get("id") in juz][:maks]


def _ma_slowo(tekst: str, slowa: list[str]) -> bool:
    return any(re.search(r"(?<![a-z0-9])" + re.escape(s), tekst) for s in slowa if s)


def automaty_firmy(p: dict, wzorce: dict | None, czytaj=None) -> list[str]:
    """Wzorce, które firma już ma przy procesie opisanym do końca (decyzja lidera 13.10.2026: polecanie czegoś, co już
    działa, zaawansowany użytkownik uzna za ściemę). Wzorzec jest, gdy jego słowo stoi w tej samej linii co automat,
    harmonogram, skrypt albo workflow (opis procesu, kroki, dowody), w kroku procesu prowadzonego przez automat
    albo w dowodzie z pliku automatu, skilla albo workflow. Czyta wyłącznie pliki przyjęte przez przegląd."""
    przy = _wzorce_przy_procesie(p, wzorce)
    if not przy:
        return []
    zwykle = [f"{k.get('kto', '')} {k.get('czynnosc') or k.get('co') or ''}" for k in p.get("kroki") or [] if isinstance(k, dict)]
    zwykle += [str(p.get("opis") or "")] + [str(v.get("tekst") or "") for v in (p.get("opis_z_plikow") or {}).values()
                                            if isinstance(v, dict)]
    z_automatu = list(zwykle) if str(p.get("wykonawca") or "") == "automat" else []
    if czytaj is not None:
        if p.get("plik_opisu"):
            zwykle += str(czytaj(p["plik_opisu"]) or "")[:MAKS_BAJTOW].splitlines()
        for d in p.get("dowody") or []:
            if not DOWOD_PLIKU_RE.match(str(d)):
                continue
            rel, nr = str(d).rsplit(":", 1)
            linie = str(czytaj(rel) or "").splitlines()
            linia = linie[int(nr) - 1] if 0 < int(nr) <= len(linie) else ""
            if cpz.klasa_pliku(rel) == cpz.AUTOMAT or PLIK_AUTOMATU_RE.search(bez_ogonkow(rel)):
                z_automatu.append(f"{rel} {linia}")
            else:
                zwykle.append(linia)
    zwykle = [bez_ogonkow(t) for t in zwykle if t.strip()]
    z_automatu = [bez_ogonkow(t) for t in z_automatu if t.strip()]
    wynik = []
    for w in przy:
        slowa = [bez_ogonkow(x) for x in w.get("slowa") or []]
        if any(_ma_slowo(t, slowa) for t in z_automatu) or any(
                _ma_slowo(t, slowa) and AUTOMAT_W_LINII_RE.search(t) for t in zwykle):
            wynik.append(w["id"])
    return wynik


def kandydaci_automatu(mapa: dict, wzorce: dict | None) -> list[tuple[dict, dict]]:
    """Automaty do polecenia z procesów opisanych do końca: najprostsze, przy procesie kluczowym na start, bez losowania;
    każdy wzorzec raz."""
    procesy = mapa.get("procesy") or []
    kandydaci = sorted(((w, p) for p in procesy for w in wzorce_procesu(p, wzorce, procesy=procesy) if w.get("pierwszy_krok")),
                       key=lambda wp: (KOLEJNOSC_TRUDNOSCI.get(wp[0].get("trudnosc"), 9),
                                       not wp[1].get("kluczowy_na_start"), str(wp[0].get("id"))))
    widziane, wynik = set(), []
    for w, p in kandydaci:
        if w["id"] not in widziane:
            widziane.add(w["id"])
            wynik.append((w, p))
    return wynik


def rekomendacja_automatu(mapa: dict, wzorce: dict | None, pomin=()) -> tuple[dict, dict] | None:
    """Pierwszy automat z kolejki, który nie był jeszcze pokazany; gdy pokazano wszystkie, kolejka zaczyna się od nowa."""
    kandydaci = kandydaci_automatu(mapa, wzorce)
    if not kandydaci:
        return None
    return next(((w, p) for w, p in kandydaci if w["id"] not in set(pomin)), kandydaci[0])


def wzorzec_do_opcji(mapa: dict, wzorce: dict | None, pomin=()) -> tuple[dict, dict] | None:
    """Automat do opcji 3: tylko gdy mapa ma procesy opisane, a braków jest mało. Rotacja po pokazanych."""
    procent = float((mapa.get("pokrycie") or {}).get("procent") or 0)
    if len(braki_mapy(mapa.get("procesy") or [])) > MALO_BRAKOW and procent < PROCENT_DO_AUTOMATYZACJI:
        return None
    return rekomendacja_automatu(mapa, wzorce, pomin)


def zapamietaj_propozycje(pokazane: dict | None, opcje: list[dict]) -> dict:
    """Pokazane propozycje opcji 3 w `czujka/stan.json` (decyzja lidera 13.10.2026): ten sam automat i to samo pytanie
    nie wracają, dopóki nie pokazano pozostałych. Powrót do już pokazanego oznacza nowy obieg kolejki."""
    nowe = {k: list(v) for k, v in (pokazane or {}).items() if isinstance(v, list)}
    for o in opcje:
        klucz, wartosc = ((PROPOZYCJE_AUTOMATY, o.get("wzorzec")) if o.get("rodzaj") == AUTOMAT
                          else (PROPOZYCJE_PYTANIA, o.get("id")) if o.get("rodzaj") in (PYTANIE_OPCJA, OSOBA_OPCJA)
                          else (None, None))
        if not klucz or not wartosc:
            continue
        lista = nowe.setdefault(klucz, [])
        nowe[klucz] = [wartosc] if wartosc in lista else lista + [wartosc]
    return nowe


# Test czytelnika 0.1.28 (CZYT-0128-J102): rozmowa pokazała „2. Jedno pytanie o opłacanie faktur od dostawców”,
# zapisała je jako pokazane, a mapa zapisana zaraz potem przesunęła rotację i w `MAPA_FIRMY.md` stało „2. Jedno pytanie
# o robienie i sprawdzanie kopii zapasowych”. Numer wpisany po lekturze pliku trafiał w opcję z rozmowy, nie z pliku.
# Mapa nie przesuwa rotacji: pytania i automaty z ostatniej listy w rozmowie liczą się dla niej jak niepokazane, więc
# plik pokazuje tę samą listę co rozmowa. Kolejna lista w rozmowie (`krok --opcje`) dalej rotuje.
def pokazane_dla_mapy(stan: dict | None) -> dict:
    """Pokazane propozycje sprzed ostatniej listy w rozmowie: mapa liczy z nich tę samą listę zamiast brać następne.
    Recenzja 0.1.28: samo odjęcie ostatniej listy nie cofało nowego obiegu rotacji, więc przy trzeciej liście opcja 3
    w pliku różniła się od rozmowy; stąd migawka zapisana przy `krok --opcje`. Stan bez migawki (sprzed 0.1.28):
    pokazane bez pytań i automatów z ostatniej listy."""
    stan = stan or {}
    przed = stan.get(KLUCZ_PROPOZYCJI_PRZED)
    if isinstance(przed, dict) and stan.get(KLUCZ_OSTATNICH_OPCJI):
        return {k: list(v) for k, v in przed.items() if isinstance(v, list)}
    pokazane = {k: list(v) for k, v in (stan.get(KLUCZ_PROPOZYCJI) or {}).items() if isinstance(v, list)}
    ostatnie = [o for o in stan.get(KLUCZ_OSTATNICH_OPCJI) or [] if isinstance(o, dict)]
    for klucz, pole, rodzaje in ((PROPOZYCJE_PYTANIA, "id", (PYTANIE_OPCJA, OSOBA_OPCJA)),
                                 (PROPOZYCJE_AUTOMATY, "wzorzec", (AUTOMAT,))):
        zdjete = {o.get(pole) for o in ostatnie if o.get("rodzaj") in rodzaje and o.get(pole)}
        if zdjete and klucz in pokazane:
            pokazane[klucz] = [x for x in pokazane[klucz] if x not in zdjete]
    return pokazane


def zdanie_automatu(mapa: dict, wzorce: dict | None = None) -> str:
    """Po każdej mapie jedno zdanie (Mirek 13.10.2026: „ludzie nie wiedzą, co mogą zautomatyzować”). Bez procesu
    opisanego do końca z wzorcem nie ma zdania."""
    rek = rekomendacja_automatu(mapa, wczytaj_wzorce() if wzorce is None else wzorce)
    if not rek:
        return ""
    w, _ = rek
    nazwa = str(w["nazwa"])
    # Test czytelnika 0.1.27: sama nazwa automatu („seria powitalna po zapisie”) nie mówiła, co on robi.
    pierwsze = re.split(r"(?<=[.!?])\s", str(w.get("co_robi") or "").strip(), maxsplit=1)[0]
    return ZDANIE_AUTOMATU.format(co=nazwa[:1].lower() + nazwa[1:],
                                  poziom=POZIOM_W_ZDANIU.get(w.get("trudnosc"), POZIOM_W_ZDANIU["średni"])) + (
        f" {pierwsze}" if pierwsze else "")


def linia_dla_agentow(folder: Path, folder_wyniku: Path, stan: dict) -> str:
    """„Daj wyniki swoim agentom” (Mirek 13.10.2026): raz, po pierwszej mapie, gotowe zdanie do wklejenia w instrukcje
    asystenta. Czujka tylko czyta pliki instrukcji; gdy któryś już wskazuje opis procesów, zdania nie ma."""
    if stan.get(KLUCZ_DLA_AGENTOW):
        return ""
    for rel in PLIKI_INSTRUKCJI:
        plik = folder / rel
        try:
            if plik.is_file() and not plik.is_symlink() and "PROCESY_FIRMY" in plik.read_bytes()[:MAKS_BAJTOW].decode(
                    "utf-8", errors="ignore"):
                return ""
        except OSError:
            continue
    try:
        sciezka = (folder_wyniku / "PROCESY_FIRMY.md").relative_to(folder).as_posix()
    except ValueError:
        sciezka = str(folder_wyniku / "PROCESY_FIRMY.md")
    return LINIA_DLA_AGENTOW.format(zdanie=ZDANIE_DLA_AGENTOW.format(plik=sciezka))


def plan_automatyzacji(w: dict, p: dict) -> str:
    """Po wyborze opcji: co robi automat, czego potrzeba i 3 do 5 punktów, co przygotować. Bez zmian u właściciela."""
    linie = [f"Zautomatyzujmy {w.get('krotko') or w['nazwa'].lower()}. {w['co_robi']}",
             f"Dotyczy: {nk.co_w_zdaniu(p)}. "
             f"{_wielka(POZIOM_W_ZDANIU.get(w.get('trudnosc'), POZIOM_W_ZDANIU['średni']))}."]
    if w.get("potrzebne"):
        linie.append("Potrzebne: " + ", ".join(w["potrzebne"]) + ".")
    linie += ["", "Od czego zacząć:", *[f"{n}. {k}" for n, k in enumerate(w.get("pierwszy_krok") or [], start=1)],
              "", KONIEC_PLANU]
    return "\n".join(linie)


def obszary_ograniczenia(procesy: list[dict], wywiad: dict | None, katalog: dict) -> dict:
    """Główne ograniczenie firmy: najpierw z odpowiedzi „co boli najbardziej”, inaczej z dowodów w plikach
    (obszar z największą liczbą śladów bez pełnego opisu). Jedno zdanie o stanie i jedna luka."""
    nazwy_obszarow = {o["id"]: o["nazwa"] for o in katalog.get("obszary") or []}
    procesy_bolu = [p for p in procesy if p.get("z_bolu")]
    co_boli = bez_ogonkow(str((wywiad or {}).get("co_boli") or "")).lower().strip()
    obszary_set: list[str] = []
    for p in procesy_bolu:
        if p["obszar"] not in obszary_set:
            obszary_set.append(p["obszar"])
    if co_boli:
        for oid, onazwa in nazwy_obszarow.items():
            if oid not in obszary_set and bez_ogonkow(onazwa).lower() in co_boli:
                obszary_set.append(oid)
        for oid, slowa in SLOWA_OBSZAROW_BOLU.items():
            if oid in nazwy_obszarow and oid not in obszary_set and any(s in co_boli for s in slowa):
                obszary_set.append(oid)
    if obszary_set:
        # Porządek obszarów bólu: więcej procesów z bólu, potem wcześniejsza wzmianka w tekście „co boli najbardziej”.
        def _pozycja_obszaru(oid: str) -> int:
            if not co_boli:
                return 10**6
            kand = [co_boli.find(s) for s in SLOWA_OBSZAROW_BOLU.get(oid, ()) if s in co_boli]
            onazwa = bez_ogonkow(nazwy_obszarow.get(oid, "")).lower()
            if onazwa and onazwa in co_boli:
                kand.append(co_boli.find(onazwa))
            return min(kand) if kand else 10**6
        liczba_w_obszarze = {oid: sum(1 for p in procesy_bolu if p["obszar"] == oid) for oid in obszary_set}
        obszary = sorted(obszary_set, key=lambda oid: (-liczba_w_obszarze[oid], _pozycja_obszaru(oid), oid))
        oid = obszary[0]
        nazwa_obszaru = nazwy_obszarow.get(oid, oid)
        pierwszy = next((p for p in procesy_bolu if p["obszar"] == oid and p["status"] != ZNANY), None)
        if pierwszy is None:
            pierwszy = next((p for p in procesy if p["obszar"] == oid and p["status"] != ZNANY), None)
        luka = (f"nie masz jeszcze pełnego opisu: {nk.co_w_zdaniu(pierwszy)}."
                if pierwszy else f"brakuje opisów procesów w obszarze {nazwa_obszaru}.")
        return {
            "obszary": obszary, "zrodlo": "co_boli", "obszar_id": oid, "obszar_nazwa": nazwa_obszaru,
            "procesy_bolu": [p["nazwa"] for p in procesy_bolu],
            "luka": luka,
            "zdanie": f"Główne ograniczenie widać w obszarze {nazwa_obszaru}: {luka} Zacznij od opisania tej jednej rzeczy.",
        }
    # Dowody w plikach: obszar z największą liczbą nieopisanych procesów ze śladem w plikach (bez opisu do końca).
    slady_wg_obszaru: dict[str, list[dict]] = {}
    for p in procesy:
        if p["status"] == SLAD and p.get("liczba_dowodow"):
            slady_wg_obszaru.setdefault(p["obszar"], []).append(p)
    if slady_wg_obszaru:
        znane_wg_obszaru = {oid: sum(1 for p in procesy if p["obszar"] == oid and p["status"] == ZNANY)
                            for oid in slady_wg_obszaru}
        naj_oid = sorted(
            slady_wg_obszaru,
            key=lambda oid: (znane_wg_obszaru[oid] > 0, -len(slady_wg_obszaru[oid]), oid),
        )[0]
        nazwa_obszaru = nazwy_obszarow.get(naj_oid, naj_oid)
        pierwszy = slady_wg_obszaru[naj_oid][0]
        luka = f"widać ślady w plikach, ale brakuje pełnego opisu: {nk.co_w_zdaniu(pierwszy)}."
        return {
            "obszary": [naj_oid], "zrodlo": "dowody", "obszar_id": naj_oid, "obszar_nazwa": nazwa_obszaru,
            "procesy_bolu": [],
            "luka": luka,
            "zdanie": f"W plikach największą lukę widać w obszarze {nazwa_obszaru}: {luka}",
        }
    return {"obszary": [], "zrodlo": "", "obszar_id": "", "obszar_nazwa": "", "procesy_bolu": [], "luka": "", "zdanie": ""}


def gdzie_szukamy_dalej(mapa: dict, katalog: dict, wywiad: dict, kroki: list[dict], *,
                        do_podlaczenia: list[str], wzorce: dict | None = None, pokazane: dict | None = None) -> list[dict]:
    """3 albo 4 opcje, co najmniej dwa rodzaje poza ostatnią, ostatnia zawsze „Coś innego”. Każda mówi
    zwykłymi słowami, co Czujka odkryje i ile to pracy. Opcja z kroku niesie jego identyfikator."""
    procesy = mapa.get("procesy") or []
    ogr = mapa.get("glowne_ograniczenie") or obszary_ograniczenia(procesy, wywiad, katalog)
    priorytet_lista = list(ogr.get("obszary") or ()) if ogr.get("zrodlo") == "co_boli" else []
    ranga_ogr = _ranga_obszarow(priorytet_lista, procesy)
    poza_ogr = len(ranga_ogr)
    bol_procesy = {p["nazwa"] for p in procesy if p.get("z_bolu")}
    obszar_procesu = {p["nazwa"]: p["obszar"] for p in procesy}
    rodzaj_zlacza = {n["nazwa"]: n["rodzaj"] for n in katalog.get("narzedzia") or []}
    kandydaci: dict[str, dict] = {}
    # (a) źródło: złącze czekające na zgodę, złącze do podłączenia, prośba o wgląd, inny folder.
    zl = (mapa.get("zlacza") or {}).get("prosba")
    if zl:
        z = next((v for v in ZLACZA_APLIKACJI.values() if v["katalog"] == zl["zlacze"]), {})
        odkryje = _odkryje(procesy, {rodzaj_zlacza.get(zl["zlacze"], "")}, katalog)
        kandydaci[ZRODLO] = _opcja(
            ZRODLO, f"Zajrzę do: {zl['zlacze']}, które masz już w aplikacji. Zobaczę {z.get('widze') or zl['zakres_tylko_odczyt']}."
            + (f" Dzięki temu poznam {odkryje}." if odkryje else "") + " Wystarczy Twoja zgoda.",
            zlacze=zl["zlacze"], zgoda_na_zlacze=True)
    # Złącza z wiedzą firmy (Notion, Dysk Google) proponujemy jako pierwsze (decyzja lidera 13.10.2026).
    for nazwa in sorted(do_podlaczenia, key=lambda n: n not in ("Notion", "Dysk Google")):
        if ZRODLO in kandydaci:
            break
        z = ZLACZA_APLIKACJI[nazwa]
        odkryje = _odkryje(procesy, {rodzaj_zlacza.get(z["katalog"], "")}, katalog)
        kandydaci[ZRODLO] = _opcja(
            ZRODLO, f"Podłącz {nazwa} w aplikacji, tylko do odczytu. Zobaczę {z['widze']}."
            + (f" Dzięki temu poznam {odkryje}." if odkryje else "") + " To kilka kliknięć w ustawieniach aplikacji.",
            zlacze=nazwa, podlaczenie=jak_podlaczyc(nazwa))
    # Drabina: szczebel 1, kolejna partia plików, dopóki folder nie jest przejrzany w całości.
    braki = braki_mapy(procesy, obszary_priorytet=priorytet_lista)
    zostalo = zostalo_do_przegladu(mapa)
    if braki and zostalo:
        kandydaci[PLIKI] = _opcja(PLIKI, f"Przejrzę kolejne pliki, zostało jeszcze {odmiana(zostalo, 'plik', 'pliki', 'plików')}. "
                                         f"Poszukam tam: {lista_czynnosci([nk.co_w_zdaniu(b) for b in braki[:2]])}.",
                                  proces=braki[0]["nazwa"], co=nk.co_w_zdaniu(braki[0]), zostalo=zostalo)
    # Szczebel 2: folder przejrzany, a brak został: dostęp tylko do odczytu, który może pokryć ten proces. Od katalogu
    # 1.5.0 (czytniki narzędzi spoza złączy, 13.10.2026) najpierw program, z którego firma korzysta: jego oficjalne
    # złącze albo eksport z panelu do `czujka/zrodla/`; potem złącze aplikacji z wiedzą firmy; na końcu eksport
    # z programów, w których ten proces zwykle się dzieje.
    if ZRODLO not in kandydaci and braki:
        zr = zrodlo_braku(braki, mapa, katalog, pelny_przeglad=not zostalo)
        if zr and zr["typ"] == "zlacze_aplikacji":
            nazwa, brak = zr["zlacze"], zr["brak"]
            z = ZLACZA_APLIKACJI[nazwa]
            kandydaci[ZRODLO] = _opcja(
                ZRODLO, f"Podłącz {nazwa} w aplikacji, tylko do odczytu. Zobaczę {z['widze']}. W plikach nie znalazłem, "
                        f"jak wygląda {nk.co_w_zdaniu(brak)}, a to zwykle widać właśnie tam.",
                zlacze=nazwa, podlaczenie=jak_podlaczyc(nazwa), proces=brak["nazwa"], co=nk.co_w_zdaniu(brak))
        elif zr:
            kandydaci[ZRODLO] = opcja_zrodla_narzedzia(zr)
    dostep = next((k for k in kroki if k["typ"] == nk.DOSTEP), None)
    if ZRODLO not in kandydaci and dostep:
        kandydaci[ZRODLO] = _opcja(ZRODLO, f"{dostep['zdanie']} Wystarczy „tak”, gdy dasz wgląd.", id=dostep["id"])
    if ZRODLO not in kandydaci:
        kandydaci[ZRODLO] = _opcja(ZRODLO, "Pokaż mi jeszcze jeden folder z dokumentami firmy, na przykład z ofertami "
                                           "albo fakturami. Wystarczy powiedzieć, gdzie leży.")
    # (b) jedno pytanie do właściciela: szkic do sprawdzenia albo pytanie z kroków.
    # Rotacja (decyzja lidera 13.10.2026): najpierw pytanie z głównego ograniczenia i którego jeszcze nie pokazano.
    juz_pytania = set((pokazane or {}).get(PROPOZYCJE_PYTANIA) or [])
    pytania = [k for k in kroki if k["typ"] in (nk.PYTANIE, nk.SZKIC)]
    if ranga_ogr or bol_procesy:
        pytania = sorted(pytania, key=lambda k: (ranga_ogr.get(obszar_procesu.get(k.get("proces")), poza_ogr),
                                                 k.get("proces") not in bol_procesy))
    pytanie = next((k for k in pytania if k["id"] not in juz_pytania), pytania[0] if pytania else None)
    if pytanie and pytanie["typ"] == nk.SZKIC:
        kandydaci[PYTANIE_OPCJA] = _opcja(
            PYTANIE_OPCJA, f"Sprawdź, czy dobrze rozumiem {pytanie['w_zdaniu']}. Spisałem to z Twoich plików. "
                           "Wystarczy „tak” albo jedno zdanie poprawki.", id=pytanie["id"], proces=pytanie["proces"])
    elif pytanie:
        kandydaci[PYTANIE_OPCJA] = _opcja(PYTANIE_OPCJA, f"{pytanie['zdanie']} Wystarczy jedno zdanie.",
                                          id=pytanie["id"], proces=pytanie["proces"], co=pytanie.get("w_zdaniu", ""))
    else:
        kandydaci[PYTANIE_OPCJA] = _opcja(
            PYTANIE_OPCJA, "Jedno pytanie do Ciebie: co jeszcze robicie w firmie, czego nie ma na mapie? "
                           "Wystarczy jedno zdanie.")
    # (c) dwa proste pytania dla osoby z zespołu, z gotową wiadomością.
    osoby = [k for k in kroki if k["typ"] == nk.OSOBA]
    if ranga_ogr or bol_procesy:
        osoby = sorted(osoby, key=lambda k: (ranga_ogr.get(obszar_procesu.get(k.get("proces")), poza_ogr),
                                             k.get("proces") not in bol_procesy))
    osoba = next((k for k in osoby if k["id"] not in juz_pytania), osoby[0] if osoby else None)
    if osoba:
        kandydaci[OSOBA_OPCJA] = _opcja(
            OSOBA_OPCJA, f"Dwa proste pytania dla osoby z zespołu ({osoba['osoba']}). Dam Ci gotową wiadomość do "
                         f"wysłania, a Ty wkleisz odpowiedź. Dowiem się, jak u Was wygląda {osoba['w_zdaniu']}.",
            id=osoba["id"], proces=osoba["proces"], osoba=osoba["osoba"])
    # Zapas: wspólny opis procesu z miejsca do poprawy, gdy brakuje któregoś rodzaju.
    miejsce = next((m for m in mapa.get("miejsca_do_poprawy") or [] if m.get("proces")), None)
    if miejsce:
        kandydaci[OPIS] = _opcja(OPIS, f"Opiszmy razem {miejsce.get('w_zdaniu') or miejsce['proces']}. Zadam kilka "
                                       "krótkich pytań po kolei i zapiszę opis w jednym pliku.", proces=miejsce["proces"],
                                 co=miejsce.get("w_zdaniu") or "")
    # Automat z opisanego procesu (Mirek 13.10.2026): jedna z czterech opcji, gdy braków jest mało; przy pełnej mapie
    # jedyna obok „Coś innego”.
    automat = wzorzec_do_opcji(mapa, wczytaj_wzorce() if wzorce is None else wzorce,
                               (pokazane or {}).get(PROPOZYCJE_AUTOMATY) or ())
    if automat:
        w, p = automat
        kandydaci[AUTOMAT] = _opcja(AUTOMAT, plan_automatyzacji(w, p), etykieta=ETYKIETA_AUTOMATU.format(krotko=w.get("krotko", "")),
                                    wzorzec=w["id"], proces=p.get("nazwa", ""), co=nk.co_w_zdaniu(p))
    glowne = [kandydaci[r] for r in (PLIKI, ZRODLO, PYTANIE_OPCJA, OSOBA_OPCJA) if r in kandydaci]
    if ranga_ogr or bol_procesy:
        def _waga_ogr(o: dict) -> tuple[int, bool]:
            # Złącze z wiedzą firmy (Notion, Dysk Google) albo czekająca zgoda na złącze zostaje pierwsze
            # (decyzja lidera 13.10.2026); opcje z obszaru głównego ograniczenia idą przed brakami innych obszarów.
            if o.get("rodzaj") == ZRODLO and (o.get("zgoda_na_zlacze") or (o.get("podlaczenie") and not o.get("proces"))):
                return (-1, False)
            pr = o.get("proces")
            return (ranga_ogr.get(obszar_procesu.get(pr), poza_ogr), pr not in bol_procesy)
        glowne = sorted(glowne, key=_waga_ogr)
    # `OPIS` to wyłącznie zapas, gdy brakuje jednego z głównych rodzajów; nigdy nie wypiera osoby ani pytania.
    wybrane = glowne + ([kandydaci[OPIS]] if OPIS in kandydaci else [])
    if AUTOMAT in kandydaci:
        wybrane = (wybrane[:MAKS_OPCJI - 2] if braki else []) + [kandydaci[AUTOMAT]]
    wybrane = wybrane[:MAKS_OPCJI - 1]
    wybrane.append(_opcja(INNE, OPCJA_INNE))
    for o in wybrane:
        # Wzorzec Mirka 12.10.2026 (references/wzorzec_odpowiedzi.md): w bloku wyboru jedna krótka linia,
        # pełne zdanie, co dokładnie zrobi opcja, dopiero po jej wyborze.
        o["szczegoly"], o["tekst"] = o["tekst"], krotka_etykieta(o)
    for n, o in enumerate(wybrane, start=1):
        o["numer"] = n
    return wybrane


MAKS_ZNAKOW_OPCJI = 70


def braki_mapy(procesy: list[dict], obszary_priorytet=None) -> list[dict]:
    """Braki mapy od największej wagi: główne ograniczenie firmy (gdy wskazane), potem proces kluczowy na start
    i najmniejsza część procentu."""
    braki = [p for p in procesy if p.get("id") and p.get("status") != ZNANY]
    ranga = _ranga_obszarow(obszary_priorytet, procesy)
    poza = len(ranga)
    return sorted(braki, key=lambda p: (ranga.get(p["obszar"], poza), not p.get("z_bolu"),
                                        not p.get("kluczowy_na_start"), float(p.get("udzial") or 0), p["id"]))


def zrodlo_braku(braki: list[dict], mapa: dict, katalog: dict, *, pelny_przeglad: bool = True) -> dict | None:
    """Szczebel 2 drabiny dla pierwszego braku, który ma gdzie szukać (moduł `czujka_zrodla.py`). Narzędzia firmy
    to te z rozmowy, z `--narzedzia` i z konfiguracji asystenta, dopasowane do katalogu i zapisane w mapie. Dopóki
    folder nie jest przejrzany w całości, tylko program, z którego firma korzysta: złącze aplikacji i eksport
    z programów, których nie znamy, dopiero po pełnym przeglądzie, bo brak może jeszcze leżeć w plikach."""
    zlacza = mapa.get("zlacza") or {}
    zdecydowane = (set(zlacza.get("zgoda") or []) | set(zlacza.get("odmowa") or []) | set(zlacza.get("dostepne") or [])
                   | set((mapa.get("_stan") or {}).get("zlacza") or {}))
    rozpoznane = {e.get("eksport") for e in (mapa.get("zrodla_eksporty") or {}).get("rozpoznane") or []}
    return czz.zrodlo_dla_braku(
        braki, katalog, narzedzia_firmy=[n["nazwa"] for n in mapa.get("narzedzia") or []], zdecydowane=zdecydowane,
        rozpoznane_eksporty=rozpoznane, co_w_zdaniu=nk.co_w_zdaniu, ogolne=pelny_przeglad,
        zlacze_aplikacji=(lambda b: dostep_dla_braku([b], zlacza)) if pelny_przeglad else (lambda b: None))


def opcja_zrodla_narzedzia(zr: dict) -> dict:
    """Opcja źródła z programu firmy: złącze w aplikacji (pole `podlaczenie`) albo eksport do `czujka/zrodla/`
    (pole `eksport` z miejscem w panelu). W Codexie bez złącza tego programu zamiast podłączenia jest eksport."""
    if zr["typ"] == "zlacze_narzedzia":
        podlaczenie = jak_podlaczyc(zr["zlacze"])
        if "Codex" in zr["aplikacje"]:
            podlaczenie["codex"] = JAK_PODLACZYC["codex"].format(nazwa=zr["zlacze"])
        else:
            e = zr.get("eksport")
            podlaczenie["codex"] = (f"Codex nie ma jeszcze złącza {zr['zlacze']}. Wyeksportuj z programu {zr['narzedzie']} {e['co']} do pliku "
                                    "i wrzuć go do folderu czujka/zrodla w folderze firmy. Przeczytam tylko nagłówki "
                                    "kolumn i liczbę wierszy. " + czz.NAZWY_PANELU.format(
                                        narzedzie=zr["narzedzie"], gdzie=e["gdzie_w_panelu"], laduje=e["gdzie_laduje"])
                                    if e else f"Codex nie ma jeszcze złącza {zr['zlacze']}. Napisz, gdzie jeszcze "
                                    "dzieje się ta praca, a tam zajrzę.")
        return _opcja(ZRODLO, zr["tekst"], zlacze=zr["zlacze"], narzedzie=zr["narzedzie"], podlaczenie=podlaczenie,
                      proces=zr["proces"], co=zr["co"], zlacze_narzedzia=True)
    return _opcja(ZRODLO, f"{zr['tekst']} {zr['jak']}".strip(), narzedzie=zr["narzedzie"], proces=zr["proces"],
                  co=zr["co"], eksport=zr["eksport"]["id"], folder_zrodel=f"{FOLDER_WYNIKU}/{czz.FOLDER_ZRODEL}",
                  klucz_odmowy=zr["klucz_odmowy"])


def dostep_dla_braku(braki: list[dict], zlacza: dict) -> tuple[str, dict] | None:
    """Pierwsze złącze aplikacji, w którym zwykle widać brakujący proces, bez wcześniejszej decyzji właściciela."""
    zdecydowane = set(zlacza.get("zgoda") or []) | set(zlacza.get("odmowa") or []) | set(zlacza.get("dostepne") or [])
    for b in braki:
        for rodzaj in b.get("rodzaje_tropow") or []:
            nazwa = ZLACZE_RODZAJU.get(rodzaj)
            if nazwa and nazwa not in zdecydowane and ZLACZA_APLIKACJI[nazwa]["katalog"] not in zdecydowane:
                return nazwa, b
    return None


def pytanie_drabiny(procesy: list[dict], kroki: list[dict], wpisy: list[dict]) -> dict | None:
    """Szczebel 3: gdy w krokach nie ma pytania, jedno pytanie o brak z największą wagą, o który Czujka jeszcze
    nie pytała. Krok trafia do ODPOWIEDZI.md, więc Czujka nie pyta drugi raz o to samo."""
    if any(k.get("typ") in (nk.PYTANIE, nk.SZKIC) for k in kroki):
        return None
    zajete = {w["id"] for w in wpisy} | {k["id"] for k in kroki}
    nie_dotyczy = nk.procesy_nie_dotyczy(wpisy) | procesy_planowane(wpisy)
    for b in braki_mapy(procesy):
        if b["nazwa"] in nie_dotyczy:
            continue
        krok = nk._krok(nk.PYTANIE, {**b, "kluczowy": b.get("kluczowy_na_start")}, [nk.POLE_PROWADZENIE],
                        przyrost=0.3, wysilek=2, brak=1,
                        zdanie=(f"Nie znalazłem w plikach, jak u Was wygląda {nk.co_w_zdaniu(b)}. "
                                "Kto to robi i jak, po kolei?"),
                        odpowiedz="Wystarczy jedno zdanie. Jeśli tego nie robicie, napisz „nie prowadzimy”.")
        if krok["id"] not in zajete and not nk.bramka_kroku(krok):
            return krok
    return None
KROTKO_ZLACZA = {"Gmail": "tematów maili", "Dysk Google": "nazw plików", "Kalendarz Google": "tytułów spotkań",
                 "Notion": "tytułów stron"}
OPCJA_INNE_KROTKO = "Coś innego: powiedz, gdzie szukać."


def _do_limitu(tekst: str, zapas: str) -> str:
    return tekst if len(tekst) <= MAKS_ZNAKOW_OPCJI else zapas


def krotka_etykieta(o: dict) -> str:
    """Jedna linia opcji do około 70 znaków, bez drugiego zdania (wzorzec Mirka 12.10.2026)."""
    rodzaj = o.get("rodzaj")
    co = str(o.get("co") or "").strip()
    if rodzaj == AUTOMAT:
        return _do_limitu(str(o.get("etykieta") or ""), ETYKIETA_AUTOMATU_ZAPAS)
    if rodzaj == PLIKI:
        return _do_limitu(f"Przejrzę kolejne pliki, zostało {odmiana(int(o.get('zostalo') or 0), 'plik', 'pliki', 'plików')}.",
                          "Przejrzę kolejne pliki z folderu.")
    if rodzaj == ZRODLO and o.get("zlacze_narzedzia"):
        # „sprawdzę tam opłacanie faktur”, bo „poszukam tam opłacanie” jest błędem przypadku (test czytelnika 0.1.27).
        return _do_limitu(f"Podłącz {o['zlacze']} tylko do odczytu: sprawdzę tam {co}.",
                          f"Podłącz {o['zlacze']} w aplikacji, tylko do odczytu.")
    if rodzaj == ZRODLO and o.get("eksport"):
        return (_do_limitu(f"Plik eksportu z programu {o['narzedzie']}: przeczytam same nagłówki.",
                           "Plik eksportu z programu: przeczytam same nagłówki.") if o.get("narzedzie")
                else "Plik eksportu z Twojego programu: przeczytam same nagłówki.")
    if rodzaj == ZRODLO and o.get("zlacze") and o.get("podlaczenie") and co:
        nazwa = next((k for k, v in ZLACZA_APLIKACJI.items() if v["katalog"] == o["zlacze"]), o["zlacze"])
        if len(f"Podłącz {nazwa}: sprawdzę tam {co}.") <= MAKS_ZNAKOW_OPCJI:
            return f"Podłącz {nazwa}: sprawdzę tam {co}."
    if rodzaj == ZRODLO and o.get("zlacze"):
        co = KROTKO_ZLACZA.get(o["zlacze"]) or KROTKO_ZLACZA.get(next(
            (k for k, v in ZLACZA_APLIKACJI.items() if v["katalog"] == o["zlacze"]), ""), "tytułów")
        nazwa = next((k for k, v in ZLACZA_APLIKACJI.items() if v["katalog"] == o["zlacze"]), o["zlacze"])
        tekst = f"Podłącz {nazwa}: zajrzę do {co}." if o.get("podlaczenie") else f"{nazwa}: zajrzę do {co}."
        return _do_limitu(tekst, f"{nazwa}: zajrzę tylko do odczytu.")
    if rodzaj == ZRODLO and o.get("id"):
        return "Wgląd do jednego programu, tylko do odczytu."
    if rodzaj == ZRODLO:
        return "Pokaż mi jeszcze jeden folder z dokumentami."
    if rodzaj == PYTANIE_OPCJA and o.get("proces") and "dobrze rozumiem" in o.get("tekst", ""):
        return "Sprawdź jeden opis, który spisałem z plików."
    if rodzaj == PYTANIE_OPCJA and co:
        return _do_limitu(f"Jedno pytanie o {co}.", "Jedno pytanie do Ciebie.")
    if rodzaj == PYTANIE_OPCJA:
        return "Jedno pytanie do Ciebie."
    if rodzaj == OSOBA_OPCJA:
        return _do_limitu(f"Dwa pytania dla osoby z zespołu: {o.get('osoba', '')}.", "Dwa pytania dla osoby z zespołu.")
    if rodzaj == OPIS and co:
        return _do_limitu(f"Opiszmy razem {co}.", "Opiszmy razem jedną rzecz z mapy.")
    if rodzaj == OPIS:
        return "Opiszmy razem jedną rzecz z mapy."
    return OPCJA_INNE_KROTKO


def bledy_bloku_wyboru(tekst: str) -> list[str]:
    """Kontrola bloku wyboru według wzorca (references/wzorzec_odpowiedzi.md). Pusta lista to blok poprawny."""
    linie = [l.rstrip() for l in tekst.strip().splitlines()]
    if not linie or linie[-1] != WYSTARCZY_NUMER:
        return ["ostatnia linia to nie „Wystarczy numer.”"]
    if len(linie) < 2 or linie[-2] != "":
        return ["brak pustej linii nad „Wystarczy numer.”, Markdown pokaże ją z wcięciem pod ostatnią opcją"]
    opcje, i = [], len(linie) - 3
    while i >= 0 and re.match(r"^\d\. ", linie[i]):
        opcje.insert(0, linie[i])
        i -= 1
    bledy = []
    if i < 0 or linie[i] not in (NAGLOWEK_OPCJI, "Co robimy?"):
        bledy.append("brak krótkiego nagłówka nad opcjami")
    if not 1 <= len(opcje) <= MAKS_OPCJI:
        bledy.append(f"opcji jest {len(opcje)}, wolno najwyżej {MAKS_OPCJI}")
    for o in opcje:
        tresc = o.split(". ", 1)[1]
        if len(tresc) > MAKS_ZNAKOW_OPCJI:
            bledy.append(f"opcja dłuższa niż {MAKS_ZNAKOW_OPCJI} znaków: {tresc}")
        if len(re.findall(r"[.!?](?:\s|$)", tresc)) > 1:
            bledy.append(f"opcja ma więcej niż jedno zdanie: {tresc}")
    return bledy


def zdanie_przegladu(mapa: dict) -> str:
    """Ile plików Czujka przejrzała z ilu (naprawa 12.10.2026: mapa mówi, co przeczytała)."""
    przejrzane, wszystkie = int(mapa.get("przejrzane_pliki") or 0), int(mapa.get("wszystkie_pliki") or 0)
    if not przejrzane:
        return ""
    # Od 0.1.9 liczba łączna ze wszystkich partii; obietnica dalszego szukania tylko, gdy zostały nieprzejrzane pliki.
    lacznie = int(mapa.get("przejrzane_lacznie") or przejrzane)
    zostalo = zostalo_do_przegladu(mapa) if "nieprzejrzane_pliki" in mapa else int(bool(mapa.get("pominiete_limitem")))
    zdanie = f"Przejrzałem łącznie {lacznie} z {odmiana(max(wszystkie, lacznie), 'pliku', 'plików', 'plików')}"
    kolejne = int(mapa.get("przejrzane_w_tej_partii") or 0)
    if mapa.get("kolejna_partia") and kolejne and kolejne < lacznie:
        zdanie += f", w tym przeglądzie kolejne {kolejne}."
    else:
        # Od 0.1.39 bez dopisku „najpierw opisy i konfigurację asystenta” (opinia klientki 25.11.2026: krótszy wynik).
        zdanie += "."
    if zostalo:
        zdanie += " Resztę przejrzę przy „Szukaj dalej”."
    return zdanie


def zdanie_z_rozmowy(mapa: dict) -> str:
    """Jedno zdanie pod nagłówkiem mapy: co Czujka wie z rozmowy albo z plików, i ile plików przejrzała."""
    p = mapa["pokrycie"]
    przeglad = zdanie_przegladu(mapa)
    if (mapa.get("rozmowa_startowa") or {}).get("wiem_z_rozmowy") and p["znane"] == 0 and not p.get("czesciowe"):
        return " ".join(x for x in (podsumowanie(mapa), przeglad, linia_zrodel(mapa)) if x)
    if p["znane"]:
        zdanie = f"Opisane do końca: {odmiana(p['znane'], 'proces', 'procesy', 'procesów')}"
        # Test Mirka 13.10.2026: „Opisane do końca: 40 procesów, w tym znalezione w plikach: 40.” powtarza liczbę.
        zdanie += (f", w tym znalezione w plikach: {p['znalezione_w_plikach']}."
                   if p.get("znalezione_w_plikach") and p["znalezione_w_plikach"] != p["znane"] else ".")
        # Opinia klientki 25.11.2026 (`czujka/ROADMAP.md` poz. 2) i uwaga czytelnika J050:
        # krótszy akapit liczb po mapie bez powtarzania długiej definicji procentu (ta zostaje w plikach mapy)
        # oraz jasna informacja, że procesy częściowe wliczają się w liczbę brakujących do 100%.
        brak = bez_opisu(p) + int(p.get("czesciowe") or 0)
        zdanie += f" Do 100% brakuje {brak}."
        if p.get("czesciowe"):
            zdanie += f" W tym {p['czesciowe']} częściowo opisane."
    elif p.get("czesciowe"):
        zdanie = (f"Opisane częściowo: {odmiana(p['czesciowe'], 'proces', 'procesy', 'procesów')}, "
                  f"żaden jeszcze do końca. {ZDANIE_PROCENTU}")
    elif p["slady"]:
        zdanie = (f"Widzę ślady {odmiana(p['slady'], 'procesu', 'procesów', 'procesów')}, "
                  "ale żaden nie jest jeszcze spisany do końca.")
    else:
        zdanie = "Na razie nie widzę śladów procesów. Zacznijmy od jednej z opcji niżej."
    zdanie = f"{zdanie_listy_mapy(mapa)} " + (f"U Was {zdanie[:1].lower()}{zdanie[1:]}" if p["znane"] else zdanie)
    return " ".join(x for x in (zdanie, zdanie_nowych(mapa), przeglad, linia_zrodel(mapa)) if x)


def tekst_na_koniec(koniec: dict | None) -> list[str]:
    """Zdanie o zespole, zachęta do karty albo pytanie o opinię po wykonanej opcji, nad menu, najwyżej jedno."""
    if not koniec:
        return []
    if koniec.get("rodzaj") == "zdanie_o_zespole":
        return [koniec.get("tekst", ""), koniec.get("wylaczenie", "")]
    if koniec.get("rodzaj") == "zacheta_karty":
        return [x for x in (koniec.get("tekst", ""), koniec.get("zdanie_do_skopiowania", ""),
                            koniec.get("wylaczenie", "")) if x]
    return [koniec.get("pytanie", ""), koniec.get("zaproszenie", ""), koniec.get("wylaczenie", "")]


WERSJA_DOKLADNYCH_DOWODOW = (0, 1, 19)


def linia_konca_przegladu(poprzedni_procent, procent, *, inna_wersja: bool = False, wersja_przed: str | None = None) -> str:
    """Pierwsza linia po pełnym przeglądzie. Test Mirka 13.10.2026: zmianę pokrycia dopisywał model, a nad nią
    powtarzał linię ostatniego obszaru; od 0.1.9 tę linię daje silnik w polu `tekst`.

    Przebieg 19.10.2026 (0.1.24): mapa sprzed „Szukaj dalej” miała 77,5% z Czujki 0.1.8, a pierwsza partia na 0.1.21
    74,3%. Spadek dał nie przegląd partiami, tylko ponowne sprawdzenie zapamiętanych dowodów agentów regułą z 0.1.19
    (linia musi nazywać proces): te same wyniki obszarów dają 73,9% na kodzie 0.1.20, 0.1.21 i 0.1.22. Gdy poprzednią
    mapę zrobiła inna wersja Czujki, a procent spadł, linia mówi dlaczego, zamiast udawać spadek z przeglądu."""
    if poprzedni_procent is None:
        return "Przegląd skończony."
    linia = (f"Przegląd skończony. Poprzednia mapa miała {procent_pl(poprzedni_procent)}, "
             f"nowa ma {procent_pl(procent)}.")
    if inna_wersja and float(procent) < float(poprzedni_procent):
        linia = (f"Przegląd skończony. Poprzednia mapa ze starszej wersji Czujki miała {procent_pl(poprzedni_procent)}, "
                 f"nowa ma {procent_pl(procent)}.")
        if wersja_przed and _wersja_krotka(wersja_przed) and _wersja_krotka(wersja_przed) < WERSJA_DOKLADNYCH_DOWODOW:
            # Od 0.1.19 dowód agenta liczy się tylko z linią, która nazywa proces.
            linia += " Ta wersja dokładniej sprawdza, czy plik opisuje proces."
    return linia


def poprzedni_przeglad_dzis(mapa_przed: dict | None, data_dzis: str) -> dict | None:
    """Dane poprzedniego przeglądu z tego samego dnia (procent i godzina) albo None przy pierwszym przeglądzie dnia."""
    if not isinstance(mapa_przed, dict) or mapa_przed.get("data") != data_dzis:
        return None
    pokr = mapa_przed.get("pokrycie")
    if not isinstance(pokr, dict) or pokr.get("procent") is None:
        return None
    try:
        procent = float(pokr["procent"])
    except (TypeError, ValueError):
        return None
    return {"procent": procent, "godzina": str(mapa_przed.get("godzina") or "").strip()}


def zdanie_poprzedniego_dzis(poprzedni: dict | None) -> str:
    """Jedno zdanie z procentem poprzedniego przeglądu z tego samego dnia (puste przy pierwszym przeglądzie dnia)."""
    if not isinstance(poprzedni, dict) or poprzedni.get("procent") is None:
        return ""
    procent = procent_pl(poprzedni["procent"])
    godzina = str(poprzedni.get("godzina") or "").strip()
    if godzina:
        return f"Poprzedni przegląd dzisiaj (o {godzina}) miał {procent}."
    return f"Poprzedni przegląd dzisiaj miał {procent}."


def archiwizuj_poprzednia_mape(folder_wyniku: Path, teraz: datetime | None = None) -> Path | None:
    """Przed nadpisaniem `mapa.json` zapisuje kopię poprzedniej mapy z godziną w `czujka/historia/` (maks. 5 ostatnich)."""
    sciezka_mapy = folder_wyniku / "mapa.json"
    if not sciezka_mapy.is_file() or sciezka_mapy.is_symlink():
        return None
    try:
        surowe = sciezka_mapy.read_text(encoding="utf-8")
        poprz = json.loads(surowe)
    except (OSError, ValueError):
        return None
    if not isinstance(poprz, dict):
        return None
    teraz = teraz or datetime.now(timezone.utc)
    poprz_data = re.sub(r"[^0-9-]", "", str(poprz.get("data") or teraz.strftime("%Y-%m-%d"))) or teraz.strftime("%Y-%m-%d")
    try:
        mtime_dt = datetime.fromtimestamp(sciezka_mapy.stat().st_mtime, tz=timezone.utc)
    except OSError:
        mtime_dt = teraz
    godz_raw = str(poprz.get("godzina") or "").strip()
    if re.fullmatch(r"\d{2}:\d{2}(?::\d{2})?", godz_raw):
        znacznik = godz_raw.replace(":", "")
        if len(znacznik) == 4:
            znacznik += mtime_dt.strftime("%S")
    else:
        znacznik = mtime_dt.strftime("%H%M%S")
    katalog_hist = folder_wyniku / FOLDER_HISTORII_MAP
    katalog_hist.mkdir(parents=True, exist_ok=True)
    cel = katalog_hist / f"mapa_{poprz_data}_{znacznik}.json"
    licznik = 2
    while cel.exists():
        cel = katalog_hist / f"mapa_{poprz_data}_{znacznik}_{licznik}.json"
        licznik += 1
    cel.write_text(surowe, encoding="utf-8")
    kopie = sorted(
        (p for p in katalog_hist.iterdir() if p.is_file() and not p.is_symlink() and p.name.startswith("mapa_") and p.suffix == ".json"),
        key=lambda p: (p.stat().st_mtime_ns, p.name),
    )
    for stara in kopie[:-MAKS_HISTORII_MAP]:
        stara.unlink(missing_ok=True)
    return cel


def historia_map(folder_wyniku: Path | None) -> list[dict]:
    """Lista zapisanych kopii map z `czujka/historia/` od najstarszej do najnowszej (najwyżej 5)."""
    if folder_wyniku is None:
        return []
    katalog_hist = folder_wyniku / FOLDER_HISTORII_MAP
    if not katalog_hist.is_dir() or katalog_hist.is_symlink():
        return []
    wynik = []
    pliki = sorted(
        (p for p in katalog_hist.iterdir() if p.is_file() and not p.is_symlink() and p.name.startswith("mapa_") and p.suffix == ".json"),
        key=lambda p: (p.stat().st_mtime_ns, p.name),
    )
    for p in pliki:
        try:
            dane = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(dane, dict):
            wynik.append({
                "plik": p.name,
                "data": str(dane.get("data") or ""),
                "godzina": str(dane.get("godzina") or ""),
                "procent": (dane.get("pokrycie") or {}).get("procent"),
            })
    return wynik


def _folder_ma_opis_firmy(katalog: Path) -> bool:
    """Sprawdza wyłącznie nazwy plików na górze podfolderu (bez czytania treści i bez podążania za symlinkami)."""
    try:
        for wpis in katalog.iterdir():
            if wpis.is_symlink():
                continue
            if wpis.is_file() and wpis.name.lower() in PLIKI_OPISU_FIRMY:
                return True
    except OSError:
        return False
    for czesci in SCIEZKI_OPISU_FIRMY:
        cel = katalog.joinpath(*czesci)
        try:
            if cel.is_file() and not cel.is_symlink() and not cel.parent.is_symlink():
                return True
        except OSError:
            continue
    return False


def _folder_ma_instrukcje_glowna(katalog: Path) -> bool:
    """Prawda, gdy katalog sam ma główną instrukcję asystenta (CLAUDE.md albo AGENTS.md)."""
    for nazwa in ("CLAUDE.md", "AGENTS.md", "claude.md", "agents.md"):
        cel = katalog / nazwa
        try:
            if cel.is_file() and not cel.is_symlink():
                return True
        except OSError:
            continue
    return False


def wykryj_podfoldery_firm(folder: Path, pominiete: list[str] | None = None) -> list[dict]:
    """Wykrywa bezpośrednie podfoldery firm/projektów z opisem firmy albo gotową mapą Czujki.
    Czyta wyłącznie nazwy plików (bez treści firmy) oraz ewentualny procent z `podfolder/czujka/mapa.json`."""
    if not folder.is_dir():
        return []
    pominiete = list(pominiete or ())
    wynik = []
    try:
        dzieci = sorted(folder.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return []
    for d in dzieci:
        if d.is_symlink() or not d.is_dir():
            continue
        nazwa = d.name
        if (nazwa.startswith(".") or nazwa in POMIJANE_KATALOGI or nazwa == FOLDER_WYNIKU
                or SEKRETNY_FOLDER_RE.search(nazwa) or kopia_folderu(d)
                or jest_pominiety((nazwa,), pominiete)):
            continue
        ma_opis = _folder_ma_opis_firmy(d)
        plik_mapy = d / FOLDER_WYNIKU / "mapa.json"
        ma_mape = False
        procent = None
        try:
            if plik_mapy.is_file() and not plik_mapy.is_symlink() and not plik_mapy.parent.is_symlink():
                ma_mape = True
                dane_m = json.loads(plik_mapy.read_text(encoding="utf-8"))
                if isinstance(dane_m, dict) and isinstance(dane_m.get("pokrycie"), dict):
                    procent = dane_m["pokrycie"].get("procent")
        except (OSError, ValueError):
            pass
        if ma_opis or ma_mape:
            wynik.append({
                "nazwa": nazwa,
                "sciezka": str(d),
                "ma_opis": ma_opis,
                "ma_mape": ma_mape,
                "procent": procent,
            })
    return wynik


def mapy_podfolderow(folder: Path, pominiete: list[str] | None = None) -> list[dict]:
    """Podfoldery z gotową mapą `czujka/mapa.json` wewnątrz wskazanego folderu (bez wychodzenia poza folder)."""
    return [p for p in wykryj_podfoldery_firm(folder, pominiete) if p.get("ma_mape")]


def pytanie_o_podfolder(podfoldery: list[dict]) -> str:
    """Jedno pytanie o wybór podfolderu przed pierwszym przeglądem, z listą nazw i opcją „cały folder”."""
    if len(podfoldery) < 2:
        return ""
    nazwy = ", ".join(p["nazwa"] for p in podfoldery[:10])
    if len(podfoldery) > 10:
        nazwy += f" i jeszcze {len(podfoldery) - 10}"
    return (f"W tym folderze widzę kilka firm albo projektów: {nazwy}. "
            "Który przejrzeć osobno? Podaj nazwę podfolderu albo napisz „cały folder”.")


def linia_map_podfolderow(mapy: list[dict]) -> str:
    """Jedna linia nad menu powrotu, gdy w podfolderach istnieją osobne mapy firm."""
    if not mapy:
        return ""
    czesci = [
        f"{m['nazwa']} ({procent_pl(m['procent'])})" if m.get("procent") is not None else m["nazwa"]
        for m in mapy[:6]
    ]
    return ("Widzę też osobne mapy w podfolderach: " + ", ".join(czesci)
            + ". Żeby przełączyć na inną firmę, napisz „przełącz na” i nazwę podfolderu.")


def podsumowanie(mapa: dict) -> str:
    """Pierwsze zdanie po mapie. Gdy nic nie jest jeszcze opisane do końca, a rozmowa startowa dała
    ślady, zaczyna od tego, co Czujka wie z rozmowy, nie od „Mapa: 0%” (próba generalna 08.10.2026)."""
    p = mapa["pokrycie"]
    wiem = (mapa.get("rozmowa_startowa") or {}).get("wiem_z_rozmowy") or []
    if p["znane"] == 0 and wiem:
        nazwy = lista_czynnosci([w.get("w_zdaniu") or w["proces"] for w in wiem])
        ile = odmiana(len(wiem), "sprawie", "sprawach", "sprawach")
        return (f"Z naszej rozmowy wiem już o {ile} w Twojej firmie{', między innymi' if len(wiem) > 3 else ''}: {nazwy}. "
                "Gdy potwierdzisz, kto to robi i jak, trafią na mapę.")
    # Mirek 13.10.2026: „Znam 22 z 43 procesów Twojej firmy, to 79,8%” było niezrozumiałe, bo procent liczy też
    # procesy opisane częściowo. Zdanie mówi osobno, ile opisanych do końca, ile częściowo i z ilu typowych.
    zdanie = (f"Mapa: {procent_pl(p['procent'])}. {zdanie_listy_mapy(mapa)} {zdanie_opisanych(p['znane'])}, "
              f"częściowo {p.get('czesciowe', 0)}." + (f" {ZDANIE_PROCENTU}" if p.get("czesciowe") else ""))
    return " ".join(x for x in (zdanie, zdanie_nowych(mapa)) if x)
