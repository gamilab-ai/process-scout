"""Silnik Czujki firmy, dobór braków przed serią i potwierdzenie wyników.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
import czujka_przeglad as cpz  # przegląd dużego folderu, konfiguracja asystenta, obszary
from czujka_silnik_podstawy import bez_ogonkow, MAKS_DOWODOW, odmiana, procent_pl, ZNANY
from czujka_silnik_wspolne import (
    _BlokadaDoboru, braki_serii, bramka_serii, DOWOD_PLIKU_RE, linia_postepu_serii, SCIEZKA_W_TEKSCIE_RE, stan_serii,
    wczytaj_dobor, wczytaj_stan, _wielka, zapisz_dobor,
)
from czujka_silnik_folder import _bezpieczna_sciezka, pominiete_foldery, Przeglad, ZASADA_POMINIETYCH
from czujka_silnik_krok import zastosuj_pamiec
from czujka_silnik_procesy import ocen_procesy, pokrycie, TROJKA
from czujka_silnik_obszary import (
    _dowod_procesu, MAKS_AGENTOW_NARAZ, obce_zrodla, obszary_do_zlecenia, PLIK_OBSZAROW, POWOD_BEZ_SLOW, _rel_dowodu,
    sprawdz_obszary, _w_obcych,
)
from czujka_silnik_propozycje import przelicz_mape
from czujka_silnik_mapa import _liczba_wpisu, scal_obszary


PROCESOW_NA_AGENTA = 6
# Agenci doboru w Claude Code idą w pierwszym planie (próba generalna 0.1.45, 08.12.2026, dwa przebiegi BLOCK na etapie
# F): agent w tle kończy turę bez tekstu, a aplikacja dopisuje wtedy „Your previous response had no visible output”
# i model pisze własne zdanie między zdaniem startowym a liniami części. W pierwszym planie tura czeka na wynik.
PARAMETRY_AGENTA_DOBORU = {"run_in_background": False}
MAKS_GDZIE = 160
DOBOR_ZDANIE_STARTOWE = ("Zanim zapytam, poszukam w Twoich plikach opisu brakujących procesów, tylko do odczytu: {ile} "
                         "w {czesci}. Po każdej części napiszę jedną linię.")
DOBOR_MELDUNEK = "Szukanie braków, część {n} z {k}: przejrzane {pliki}."
POTW_WSTEP = "W plikach znalazłem opis {ile}. Sprawdź, czy dobrze rozumiem:"
POTW_PRZYJETE = "Opis {ile} pliki podają wprost, więc dopisałem {go} do mapy od razu: {przed} → {po}."
POTW_WZROST = "Po „tak” mapa wzrośnie z {przed} do {po}."
POTW_PYTANIE = "Zgadza się? Napisz „tak” albo numery, które mam poprawić."
POTW_ZAPISANE = "Zapisałem {ile} z Twoim potwierdzeniem."
POTW_DO_POPRAWY = "{ile} {wraca} do pytań, z tym, co znalazłem."
POTW_ZLY_NUMER = "Na liście są numery od 1 do {n}. Napisz „tak” albo numery, które mam poprawić."
DOBOR_NIC = "Szukałem brakujących procesów w Twoich plikach i nie znalazłem opisu żadnego z nich."
GDZIE_PO_DOBORZE = ("Szukałem tego w instrukcjach Twojego asystenta, procedurach i opisach w folderze firmy i nie "
                    "znalazłem opisu.")
GDZIE_CZESC = "W plikach znalazłem tylko część opisu tej pracy."
GDZIE_BEZ_DOBORU = "Przejrzałem folder firmy i nie znalazłem pełnego opisu tej pracy."
GDZIE_POPRAWA = "W plikach znalazłem: „{zdanie}”. Napisz, jak jest naprawdę."
NIE_ZNALAZLEM = "Nie znalazłem opisu."
# Pola z oceny procesu, które przyjęty opis z doboru przenosi do zapisanej mapy (ta sama ocena co przy pełnej mapie).
POLA_OCENY = ("status", "poziom_dojrzalosci", "plik_opisu", "pola_opisu", "udzial", "znaleziony_w_plikach",
              "zrodlo_opisu", "wykonawca", "opis_z_plikow", "pola_z_plikow")
ZASADY_DOBORU = (
    "Firma pisze własnym językiem: proces może się u niej nazywać inaczej niż na liście (na przykład warsztat, edycja, "
    "biurko, zwrot). Szukasz po tym, co ten proces robi, a nie po słowach z jego nazwy.",
    "Proces prowadzony przez asystenta AI firmy albo przez jej automat jest procesem tej firmy.",
    "Wcześniejsze odrzucenie może być błędem: sprawdzasz proces od nowa.",
    "Numer linii dowodu sprawdzasz, czytając plik. Linia dowodu sama opisuje kto, jak albo po czym widać, że gotowe.",
)


def obszar_przeszukania(proces_katalogu: dict) -> str:
    """Obszar przeszukania (sprzedaż, marketing, obsługa, finanse, zespół), do którego należy proces katalogu."""
    return next((o["id"] for o in cpz.OBSZARY_PRZESZUKANIA if proces_katalogu.get("obszar") in o["obszary_katalogu"]),
                "zespol")


def braki_do_doboru(mapa: dict, stan: dict, dobor: dict) -> list[dict]:
    """Braki mapy, których dobór jeszcze nie sprawdzał; proces przekazany osobie z zespołu czeka na jej odpowiedź."""
    s = stan_serii(stan)
    sprawdzone = set(dobor["sprawdzone"])
    return [p for p in braki_serii(mapa) if p["id"] not in s["przekazane"] and p["id"] not in sprawdzone
            and not p.get("planowany")]


def tresc_zlecenia_doboru(folder: Path, katalog: dict, mapa: dict, stan: dict, procesy: list[dict],
                          numer: str, czesci: int) -> str:
    """Pełne zlecenie dla jednego agenta doboru (albo dla asystenta, który robi je sam), gotowe do wklejenia."""
    zrodla = []
    for z in mapa.get("zrodla_prawdy") or []:
        linia = f"- {z.get('nazwa')}" + (f" ({z['katalog']})" if z.get("katalog") else "")
        komenda = (z.get("narzedzie") or {}).get("komenda")
        if komenda:
            linia += (f". Narzędzie wyszukiwania tej firmy uruchamiasz wyłącznie tym poleceniem, z pytaniem o proces "
                      f"w miejscu PYTANIE: `{komenda}`")
        zrodla.append(linia)
    pominiete = pominiete_foldery(stan)
    zasady = obszary_do_zlecenia(katalog)["zasady_dla_agenta"]
    przyklad = {"zlecenie": numer, "przejrzane_pliki": 60, "czas_s": 300, "procesy": [{
        "id": procesy[0]["id"] if procesy else "obs_realizacja", "wykonawca": "asystent",
        "kto": {"tekst": "asystent programu prowadzi warsztat z właścicielem", "dowod": "ROLES/program.md:24"},
        "jak": {"tekst": "po każdym warsztacie poprawia materiały i przekazuje je uczestnikom", "dowod": "ROLES/program.md:26"},
        "wynik": {"tekst": "uczestnicy mają poprawione materiały w swoim folderze", "dowod": "ROLES/program.md:29"},
        "kroki": [{"kto": "asystent programu", "czynnosc": "poprawia materiały po warsztacie", "dokad": "folder uczestników",
                   "zrodlo": "ROLES/program.md:26"}]}],
        "odrzucone": [{"id": "fin_magazyn", "powod": "firma nie prowadzi magazynu",
                       "gdzie_szukal": "Szukałem w instrukcjach asystentów, opisach ról i procedurach."}],
        "obce_zrodla": [{"sciezka": "kursy/materialy/", "powod": "materiały kursu dla uczestników"}]}
    lista = [{"id": p["id"], "nazwa": p.get("nazwa", ""), "co_to": p.get("w_zdaniu", ""),
              "dotychczasowe_slady": [d for d in p.get("dowody") or [] if DOWOD_PLIKU_RE.match(str(d))][:MAKS_DOWODOW],
              "wczesniejsze_odrzucenie": p.get("odrzucony_przez_obszar") or ""} for p in procesy]
    return "\n".join([
        f"Jesteś agentem Czujki firmy (dobór braków, część {numer} z {czesci}). Przegląd folderu firmy już się skończył, "
        "a procesy z listy niżej zostały na mapie bez pełnego opisu. Szukasz celowo każdego z nich: czy ta firma go "
        "prowadzi i gdzie w jej plikach jest opisany.",
        f"Folder firmy: {folder}. Pracujesz wyłącznie tylko do odczytu.",
        f"Foldery, które właściciel kazał pominąć: {', '.join(pominiete) if pominiete else 'brak'}. {ZASADA_POMINIETYCH}",
        "",
        "Źródła prawdy firmy, od których zaczynasz:",
        *(zrodla or ["- instrukcje asystenta (CLAUDE.md, AGENTS.md), reguły, README i docs"]),
        "",
        "Zasady (bez wyjątków):",
        *[f"- {z}" for z in [*zasady, *ZASADY_DOBORU]],
        "",
        "Jak szukasz każdego procesu:",
        "1. Najpierw źródła prawdy i dotychczasowe ślady z listy: każdy otwierasz i oceniasz.",
        "2. Potem instrukcje asystenta, reguły, opisy ról, procedury, listy kontrolne, README i docs, wyszukując po "
        "słowach, którymi ta firma może nazywać tę pracę.",
        "3. Proces z opisem wpisujesz do \"procesy\": kto, jak i po czym widać, że gotowe, każde z dowodem "
        "\"ścieżka:numer_linii\" względem folderu firmy, oraz kroki ze źródłem. Pole \"tekst\" każdej części to krótki "
        "fragment zwykłymi słowami, bez nazw plików, adresów, nazwisk i kwot: właściciel zobaczy je w jednej linii "
        "„kto, jak; gotowe, gdy po czym widać” i potwierdzi dokładnie te słowa.",
        "4. Proces, którego po takim szukaniu nie ma w plikach tej firmy, wpisujesz do \"odrzucone\" z polem \"powod\" "
        "i polem \"gdzie_szukal\": jedno zdanie zwykłymi słowami, gdzie szukałeś, bez nazw plików, zaczynające się od "
        "„Szukałem”.",
        "5. Nie pytasz człowieka o nic. Każdy proces z listy stoi w \"procesy\" albo w \"odrzucone\".",
        "",
        "Procesy do sprawdzenia:",
        json.dumps(lista, ensure_ascii=False, indent=1),
        "",
        "Odpowiedz wyłącznie jednym obiektem JSON w tym kształcie (bez komentarzy):",
        json.dumps(przyklad, ensure_ascii=False),
    ])


def zlecenia_doboru(folder: Path, katalog: dict, mapa: dict, stan: dict, braki: list[dict]) -> list[dict]:
    """Najwyżej cztery zlecenia doboru: braki po obszarach, po równo, każde z pełną treścią dla agenta."""
    po_id = {p["id"]: p for p in katalog["procesy"]}
    kolejnosc = {o["id"]: n for n, o in enumerate(cpz.OBSZARY_PRZESZUKANIA)}
    braki = sorted(braki, key=lambda p: kolejnosc.get(obszar_przeszukania(po_id.get(p["id"]) or {}), 99))
    if not braki:
        return []
    ile = min(MAKS_AGENTOW_NARAZ, max(1, -(-len(braki) // PROCESOW_NA_AGENTA)))
    rozmiar = -(-len(braki) // ile)
    czesci = [braki[i:i + rozmiar] for i in range(0, len(braki), rozmiar)]
    return [{"id": str(n), "procesy": [p["id"] for p in cz],
             "tresc": tresc_zlecenia_doboru(folder, katalog, mapa, stan, cz, str(n), len(czesci))}
            for n, cz in enumerate(czesci, start=1)]


def _czysty_tekst_doboru(tekst, limit: int) -> str:
    """Tekst od agenta doboru do pokazania właścicielowi albo do pamięci odpowiedzi: bez danych osobowych, kwot,
    długich numerów, poleceń dla asystenta i nazw plików."""
    tekst = re.sub(r"\s+", " ", str(tekst or "")).strip()
    # Bez myślników w tekście dla właściciela: myślnik jako przerwa w zdaniu zamienia się na przecinek.
    tekst = re.sub(r"^[-–—•*]+\s*", "", tekst)
    tekst = re.sub(r"\s+[-–—]+\s+", ", ", tekst).replace("—", ", ").replace("–", ", ")
    if not tekst or len(tekst) > limit or not bramka_serii(tekst) or not nk.czysty_tekst(tekst):
        return ""
    return "" if SCIEZKA_W_TEKSCIE_RE.search(tekst) else tekst


def _pole_doboru(pid: str, pole, procesy_k: dict, folder: Path, folder_wyniku: Path | None, pamiec: dict,
                 obce: list[dict]) -> tuple[dict | None, str]:
    """(pole, stan): `przyjete`, gdy dowód przechodzi sprawdzenie silnika; `do_potwierdzenia`, gdy plik i linia są
    w folderze firmy, poza obcymi źródłami i bez sekretu, a odpada wyłącznie dlatego, że otoczenie linii nie nazywa
    procesu słowami katalogu; inaczej odrzucone."""
    if not isinstance(pole, dict) or not pole.get("dowod"):
        return None, ""
    tekst = _czysty_tekst_doboru(pole.get("tekst"), cpz.MAKS_TEKSTU)
    m = cpz.DOWOD_RE.match(str(pole["dowod"]).strip())
    if not tekst or not m or not (rel := _rel_dowodu(m.group("plik"))):
        return None, ""
    nr = int(m.group("linia"))
    if _bezpieczna_sciezka(rel) != rel or _w_obcych(rel, obce):
        return None, ""
    _, powod = _dowod_procesu(pid, f"{rel}:{nr}", procesy_k, folder, folder_wyniku, pamiec)
    if powod and powod != POWOD_BEZ_SLOW:
        return None, ""
    return {"tekst": tekst, "dowod": f"{rel}:{nr}"}, ("do_potwierdzenia" if powod else "przyjete")


def _gdzie_szukal(wpis: dict) -> str:
    tekst = _czysty_tekst_doboru(wpis.get("gdzie_szukal"), MAKS_GDZIE)
    return tekst if bez_ogonkow(tekst).startswith("szukal") else ""


ZWYKLE_SLOWA_NA_POCZATKU = {"osoba", "asystent", "asystentka", "wlasciciel", "wlascicielka", "system", "automat",
                            "biurko", "klient", "klienci", "uczestnik", "uczestnicy", "zespol", "po", "gdy", "kazdy",
                            "kazda", "kazde", "raz", "co", "w", "we", "na", "przed", "z", "ze", "do", "od", "sklep",
                            "program", "zgloszenie", "zamowienie", "faktura", "mail", "wiadomosc", "lista", "plik"}


def _mala_na_poczatku(tekst: str) -> str:
    """Mała litera tylko przy zwykłym słowie na początku części; imię i nazwa własna zostają bez zmian (recenzja 2)."""
    pierwsze = bez_ogonkow(tekst.split(" ", 1)[0]).strip(",.;:")
    return tekst[:1].lower() + tekst[1:] if pierwsze in ZWYKLE_SLOWA_NA_POCZATKU else tekst


def _zdanie_procesu(pola: dict) -> str:
    """Linia na liście do potwierdzenia, złożona dokładnie z części, które po „tak” trafią do pamięci odpowiedzi
    (recenzja 0.1.25: zdanie agenta, którego nic nie wiązało z dowodami, mówiło co innego niż to, co się zapisało)."""
    czesci = [pola[k]["tekst"].rstrip(" .") for k in ("kto", "jak") if k in pola]
    zdanie = ", ".join([czesci[0], *[_mala_na_poczatku(c) for c in czesci[1:]]]) if czesci else ""
    if "wynik" in pola:
        wynik = _mala_na_poczatku(pola["wynik"]["tekst"].rstrip(" ."))
        zdanie = f"{zdanie}; gotowe, gdy {wynik}" if zdanie else f"Gotowe, gdy {wynik}"
    return (_wielka(zdanie) + ".") if zdanie else ""


def _wpisy_odpowiedzi_doboru(odpowiedz) -> dict:
    """Odpowiedź agenta doboru w kształcie z zlecenia, a także lista obiektów albo obiekt z listą `obszary`."""
    if isinstance(odpowiedz, dict) and isinstance(odpowiedz.get("obszary"), list):
        odpowiedz = odpowiedz["obszary"]
    lista = odpowiedz if isinstance(odpowiedz, list) else [odpowiedz]
    wynik = {"procesy": [], "odrzucone": [], "obce_zrodla": [], "przejrzane_pliki": 0}
    for o in lista:
        if not isinstance(o, dict):
            continue
        for klucz in ("procesy", "odrzucone", "obce_zrodla"):
            wynik[klucz] += [w for w in (o.get(klucz) if isinstance(o.get(klucz), list) else []) if isinstance(w, dict)]
        wynik["przejrzane_pliki"] += _liczba_wpisu(o.get("przejrzane_pliki"))
    return wynik


def ocen_odpowiedz_doboru(odpowiedz, pidy: list[str], katalog: dict, folder: Path, folder_wyniku: Path | None) -> dict:
    """Wynik jednego zlecenia doboru po sprawdzeniu każdego dowodu w folderze: {proces: wynik}. Proces z kompletem
    dowodów, które przechodzą sprawdzenie, jest `przyjety`; z częścią opisu, której otoczenie nie ma słów katalogu,
    `do_potwierdzenia`; bez dowodu `brak` (z jednym zdaniem, gdzie agent szukał)."""
    dane = _wpisy_odpowiedzi_doboru(odpowiedz)
    procesy_k = {p["id"]: p for p in katalog["procesy"]}
    pominiete = pominiete_foldery(wczytaj_stan(folder_wyniku))
    zapamietane = cpz.wczytaj_obszary(folder_wyniku / PLIK_OBSZAROW) if folder_wyniku else {}
    obce = obce_zrodla({"obszary": [{"obce_zrodla": dane["obce_zrodla"]}, *(zapamietane.get("obszary") or [])]},
                       folder, pominiete)
    pamiec: dict = {}
    wynik: dict[str, dict] = {}
    for wpis in dane["procesy"]:
        pid = wpis.get("id")
        if pid not in pidy or pid not in procesy_k or pid in wynik:
            continue
        pola, stany = {}, {}
        for klucz in TROJKA:
            pole, st = _pole_doboru(pid, wpis.get(klucz), procesy_k, folder, folder_wyniku, pamiec, obce)
            if pole:
                pola[klucz], stany[klucz] = pole, st
        if not pola:
            wynik[pid] = {"stan": "brak", "gdzie": _gdzie_szukal(wpis)}
            continue
        kto = str(wpis.get("wykonawca") or "").strip().lower()
        r = {"stan": "przyjety" if len(pola) == 3 and all(v == "przyjete" for v in stany.values()) else "do_potwierdzenia",
             "pola": pola, "zdanie": _zdanie_procesu(pola),
             "wykonawca": kto if kto in cpz.WYKONAWCY else ""}
        if r["stan"] == "przyjety":
            # Kroki i powiązania sprawdza dalej silnik przy każdej mapie, tak jak wyniki agentów obszarów.
            r["wpis"] = {"id": pid, "wykonawca": r["wykonawca"], **pola,
                         **{k: wpis[k] for k in ("kroki", "powiazania", "wejscie") if wpis.get(k)}}
        wynik[pid] = r
    for wpis in dane["odrzucone"]:
        pid = wpis.get("id")
        if pid in pidy and pid not in wynik:
            wynik[pid] = {"stan": "brak", "gdzie": _gdzie_szukal(wpis)}
    return {"procesy": wynik, "przejrzane_pliki": dane["przejrzane_pliki"]}


def dobor_zapisz(folder: Path, folder_wyniku: Path, katalog: dict, zlecenie: str, odpowiedz) -> dict:
    """Zapis odpowiedzi jednego zlecenia doboru: silnik sprawdza dowody i podaje linię meldunku dla właściciela."""
    w = wczytaj_dobor(folder_wyniku)["w_toku"]
    if not w or str(zlecenie) not in w["zlecenia"]:
        return {"status": "BRAK_ZLECENIA", "tekst": "Nie ma takiego zlecenia doboru. Uruchom serię jeszcze raz."}
    pidy = list(w["zlecenia"][str(zlecenie)])
    ocena = ocen_odpowiedz_doboru(odpowiedz, pidy, katalog, folder, folder_wyniku)
    with _BlokadaDoboru(folder_wyniku):
        dobor = wczytaj_dobor(folder_wyniku)
        w = dobor["w_toku"]
        if not w or str(zlecenie) not in w["zlecenia"]:
            return {"status": "BRAK_ZLECENIA", "tekst": "Nie ma takiego zlecenia doboru. Uruchom serię jeszcze raz."}
        for pid in pidy:
            # Proces, którego agent nie wymienił ani w procesach, ani w odrzuconych, nie był przeszukany (recenzja 2).
            dobor["procesy"][pid] = ocena["procesy"].get(pid) or {"stan": "brak", "gdzie": "", "bez_odpowiedzi": True}
        w.setdefault("zapisane", {})[str(zlecenie)] = ocena["przejrzane_pliki"]
        zapisz_dobor(folder_wyniku, dobor)
    stany = [dobor["procesy"][pid]["stan"] for pid in pidy]
    brak_w_odpowiedzi = [pid for pid in pidy if pid not in ocena["procesy"]]
    return {"status": "ZAPISANO", "zlecenie": str(zlecenie),
            "linia": DOBOR_MELDUNEK.format(n=zlecenie, k=len(w["zlecenia"]),
                                           pliki=odmiana(ocena["przejrzane_pliki"], "plik", "pliki", "plików")),
            "przyjete": stany.count("przyjety"), "do_potwierdzenia": stany.count("do_potwierdzenia"),
            "bez_opisu": stany.count("brak"), "bez_odpowiedzi_agenta": brak_w_odpowiedzi,
            "zostalo_zlecen": [z for z in w["zlecenia"] if z not in w["zapisane"]]}


def zacznij_dobor(folder: Path, folder_wyniku: Path, katalog: dict, mapa: dict, stan: dict, dobor: dict,
                  braki: list[dict], data: str) -> dict:
    zlecenia = zlecenia_doboru(folder, katalog, mapa, stan, braki)
    dobor["w_toku"] = {"data": data, "zlecenia": {z["id"]: z["procesy"] for z in zlecenia},
                       "tresci": {z["id"]: z["tresc"] for z in zlecenia}, "zapisane": {}}
    zapisz_dobor(folder_wyniku, dobor)
    return wynik_doboru(zlecenia, len(braki))


def wynik_doboru(zlecenia: list[dict], ile: int) -> dict:
    zdanie = DOBOR_ZDANIE_STARTOWE.format(ile=odmiana(ile, "proces", "procesy", "procesów"),
                                          czesci=odmiana(len(zlecenia), "części", "częściach", "częściach"))
    return {"status": "DOBOR", "zdanie_startowe": zdanie, "tekst": zdanie, "agenci_naraz": MAKS_AGENTOW_NARAZ,
            "parametry_agenta": dict(PARAMETRY_AGENTA_DOBORU), "zlecenia": zlecenia}


def _pokrycie_po(mapa: dict, katalog: dict, wpisy: list[dict]) -> float:
    procesy = json.loads(json.dumps(mapa.get("procesy") or []))
    procesy, _ = zastosuj_pamiec(procesy, wpisy)
    return pokrycie(procesy, katalog["obszary"])["procent"]


def wpisy_potwierdzenia(nazwa: str, r: dict, data: str) -> list[dict]:
    """Opis z plików potwierdzony przez właściciela jako odpowiedzi w `czujka/ODPOWIEDZI.md`: część po części, z dowodem
    plik:linia i datą potwierdzenia. Kolejna mapa liczy je tą samą zasadą co odpowiedzi na kroki."""
    wynik = []
    for klucz, pole in (("kto", "wlasciciel"), ("jak", "kroki"), ("wynik", "wyjscie")):
        v = (r.get("pola") or {}).get(klucz)
        if v and v.get("tekst") and v.get("dowod"):
            wynik.append({"id": nk.id_kroku(nk.SZKIC, nazwa, [pole]), "rodzaj": nk.SZKIC, "status": nk.POTWIERDZONE,
                          "proces": nazwa, "pole": pole, "tresc": v["tekst"], "dowod": v["dowod"], "data": data,
                          "bramka": nk.czysty_tekst(f"{nazwa} {v['tekst']}")})
    return wynik


def dopisz_potwierdzenie(wpisy: list[dict], nowe: list[dict]) -> list[dict]:
    """Opis z plików po „tak” w pamięci odpowiedzi, bez nadpisania części, na którą właściciel odpowiedział sam
    (recenzja 0.1.25, runda 2: „tak” zastępowało jego zdanie tekstem z pliku)."""
    wlasne = {(w["proces"], w["pole"]) for w in wpisy if w["status"] in nk.ZALICZA and w.get("rodzaj") != nk.SZKIC}
    nowe = [w for w in nowe if (w["proces"], w["pole"]) not in wlasne]
    klucze = {(w["proces"], w["pole"]) for w in nowe}
    return [w for w in wpisy if (w["proces"], w["pole"]) not in klucze] + nowe


def lista_potwierdzenia(mapa: dict, dobor: dict) -> list[dict]:
    """Procesy do potwierdzenia, w kolejności listy, tylko te, które nadal są brakami mapy."""
    braki = {p["id"]: p for p in braki_serii(mapa)}
    return [braki[pid] for pid in dobor["lista"] if pid in braki and (dobor["procesy"].get(pid) or {}).get("stan")
            == "do_potwierdzenia"]


def ekran_potwierdzenia(mapa: dict, dobor: dict, katalog: dict, folder_wyniku: Path, linie: list[str]) -> dict:
    lista = lista_potwierdzenia(mapa, dobor)
    pamiec = nk.wczytaj_pamiec(folder_wyniku)
    nowe = [w for p in lista for w in wpisy_potwierdzenia(p["nazwa"], dobor["procesy"][p["id"]], "")]
    przed, po = mapa["pokrycie"]["procent"], _pokrycie_po(mapa, katalog, dopisz_potwierdzenie(pamiec, nowe))
    pozycje = [f"{n}. {_wielka(p['nazwa'])}: {dobor['procesy'][p['id']]['zdanie']}" for n, p in enumerate(lista, start=1)]
    if [p["id"] for p in lista] != dobor["pokazana"]:
        # Numery odpowiedzi właściciela liczą się z tej listy, nawet gdy mapa zmieni się przed odpowiedzią.
        dobor["pokazana"] = [p["id"] for p in lista]
        zapisz_dobor(folder_wyniku, dobor)
    tekst = "\n\n".join([*linie, POTW_WSTEP.format(ile=odmiana(len(lista), "procesu", "procesów", "procesów")),
                         "\n".join(pozycje),
                         "\n".join([POTW_WZROST.format(przed=procent_pl(przed), po=procent_pl(po)), POTW_PYTANIE])])
    return {"status": "POTWIERDZENIE", "do_potwierdzenia": [p["nazwa"] for p in lista], "procent": przed,
            "procent_po_tak": po, "tekst": tekst}


def zakoncz_dobor(folder: Path, folder_wyniku: Path, katalog: dict, mapa: dict, dobor: dict, stan: dict,
                  data: str) -> tuple[dict, list[str]]:
    """Koniec doboru: opis z kompletem dowodów, które przechodzą sprawdzenie, trafia do mapy od razu (i do zapamiętanych
    wyników obszarów, więc kolejna mapa go nie zgubi); opis do potwierdzenia czeka na odpowiedź właściciela."""
    w = dobor["w_toku"] or {"zlecenia": {}}
    pidy = [pid for z in w["zlecenia"].values() for pid in z]
    # Procesy ze zleceń, które nie wróciły (koniec doboru `--dobor-koniec`): Czujka ich nie przeszukała i tak to mówi.
    nieprzeszukane = [pid for z, lista in w["zlecenia"].items() if z not in (w.get("zapisane") or {}) for pid in lista]
    nieprzeszukane += [pid for pid in pidy if (dobor["procesy"].get(pid) or {}).get("bez_odpowiedzi")]
    przyjete = {pid: dobor["procesy"][pid] for pid in pidy if (dobor["procesy"].get(pid) or {}).get("stan") == "przyjety"}
    przed = mapa["pokrycie"]["procent"]
    linie: list[str] = []
    po_id = {p["id"]: p for p in katalog["procesy"]}
    if przyjete:
        nowe_o: dict[str, dict] = {}
        stare = cpz.wczytaj_obszary(folder_wyniku / PLIK_OBSZAROW)
        pliki_obszaru = {str(o.get("obszar")): o.get("przejrzane_pliki") for o in stare.get("obszary") or []
                         if isinstance(o, dict)}
        for pid, r in przyjete.items():
            oid = obszar_przeszukania(po_id[pid])
            nowe_o.setdefault(oid, {"obszar": oid, "przejrzane_pliki": pliki_obszaru.get(oid, 0), "czas_s": 0,
                                    "procesy": [], "odrzucone": [], "obce_zrodla": []})["procesy"].append(r["wpis"])
        nowe = {"contract": cpz.CONTRACT_OBSZAROW, "obszary": list(nowe_o.values())}
        scalone = scal_obszary(stare, nowe, folder, folder_wyniku, katalog)
        (folder_wyniku / PLIK_OBSZAROW).write_text(json.dumps(scalone, ensure_ascii=False, indent=2) + "\n",
                                                   encoding="utf-8")
        dodatki, _, _ = sprawdz_obszary(nowe, folder, folder_wyniku, katalog)
        ocena = {p["id"]: p for p in ocen_procesy(katalog, Przeglad(), dodatki)}
        for p in mapa.get("procesy") or []:
            o = ocena.get(p["id"])
            if p["id"] in przyjete and o and o["status"] == ZNANY and p["status"] != ZNANY:
                p.update({k: o[k] for k in POLA_OCENY})
                p["dowody"] = list(dict.fromkeys([v["dowod"] for v in o["opis_z_plikow"].values()] + list(p.get("dowody") or [])))[:MAKS_DOWODOW]
                if (dodatki.get(p["id"]) or {}).get("_kroki"):
                    p["kroki"] = dodatki[p["id"]]["_kroki"]
    dobor["sprawdzone"] = sorted(set(dobor["sprawdzone"]) | set(pidy))
    dobor["bez_szukania"] = sorted(set(dobor["bez_szukania"]) | set(nieprzeszukane))
    nowe_do_potw = [pid for pid in pidy if (dobor["procesy"].get(pid) or {}).get("stan") == "do_potwierdzenia"]
    dobor["lista"] = [pid for pid in dobor["lista"] if pid not in nowe_do_potw] + nowe_do_potw
    dobor["przyjete"] = sorted(set(dobor["przyjete"]) | set(przyjete))
    dobor["w_toku"] = None
    zapisz_dobor(folder_wyniku, dobor)
    mapa = przelicz_mape(folder_wyniku, katalog, data, stan, mapa=mapa)
    if przyjete and mapa["pokrycie"]["procent"] > przed:
        linie.append(POTW_PRZYJETE.format(ile=odmiana(len(przyjete), "procesu", "procesów", "procesów"),
                                          go="go" if len(przyjete) == 1 else "je",
                                          przed=procent_pl(przed), po=procent_pl(mapa["pokrycie"]["procent"])))
    if not lista_potwierdzenia(mapa, dobor) and not przyjete and pidy and not nieprzeszukane:
        linie.append(DOBOR_NIC)
    return mapa, linie


def numery_do_poprawy(tekst: str, ile: int) -> list[int]:
    """Numery z odpowiedzi właściciela na ekranie potwierdzenia: „3, 5”, „1-3”, „od 2 do 4”, „wszystkie”, „nie”.
    Wyjątek („wszystkie oprócz 2”, „poza 3”) i tekst bez numerów dają numer spoza listy, czyli zapytanie jeszcze raz,
    zamiast zgadywania (recenzja 0.1.25, runda 2: „1-3” potwierdzało proces 2)."""
    t = bez_ogonkow(tekst)
    if re.search(r"\b(oprocz|poza|bez|z wyjatkiem|procz)\b", t):
        return [0]
    numery: list[int] = []
    for m in re.finditer(r"(?:od\s+)?(\d+)\s*(?:-|–|—|do)\s*(\d+)|(\d+)", t):
        if m.group(3):
            numery.append(int(m.group(3)))
        else:
            a, b = int(m.group(1)), int(m.group(2))
            numery += list(range(min(a, b), max(a, b) + 1)) if b - a <= 200 else [0]
    if numery:
        return numery
    return list(range(1, ile + 1)) if re.search(r"wszyst|^\s*nie\b", t) else [0]


def potwierdz_dobor(folder_wyniku: Path, katalog: dict, mapa: dict, dobor: dict, stan: dict, popraw: list[int],
                    data: str) -> tuple[dict, list[str], set[str]] | dict:
    """„tak” albo numery do poprawy: procesy spoza numerów zapisują się jako opisane z dowodem z plików i z datą
    potwierdzenia, a procesy z numerów wracają do serii jako zwykłe pytania z tym, co znalazła Czujka."""
    aktualna = {p["id"]: p for p in lista_potwierdzenia(mapa, dobor)}
    # Numery z listy, którą właściciel widział (recenzja 0.1.25); proces, który zniknął z braków, się pomija.
    pokazana = dobor["pokazana"] or list(aktualna)
    if any(not 1 <= n <= len(pokazana) for n in popraw):
        ekran = ekran_potwierdzenia(mapa, dobor, katalog, folder_wyniku, [POTW_ZLY_NUMER.format(n=len(aktualna))])
        return {**ekran, "status": "ZLY_NUMER"}
    przed = mapa["pokrycie"]["procent"]
    numery = {pokazana[n - 1] for n in popraw}
    do_poprawy = [aktualna[pid] for pid in pokazana if pid in numery and pid in aktualna]
    zgoda = [aktualna[pid] for pid in pokazana if pid not in numery and pid in aktualna]
    wpisy = nk.wczytaj_pamiec(folder_wyniku)
    for p in zgoda:
        wpisy = dopisz_potwierdzenie(wpisy, wpisy_potwierdzenia(p["nazwa"], dobor["procesy"][p["id"]], data))
    nk.zapisz_pamiec(folder_wyniku, wpisy)
    for p in do_poprawy:
        dobor["do_poprawy"][p["id"]] = dobor["procesy"][p["id"]]["zdanie"]
    dobor["lista"], dobor["pokazana"] = [], []
    zapisz_dobor(folder_wyniku, dobor)
    nazwy = {p["nazwa"] for p in zgoda}
    mapa = przelicz_mape(folder_wyniku, katalog, data, stan, mapa=mapa, nazwy=nazwy)
    linie = [linia_postepu_serii(przed, mapa["pokrycie"]["procent"], len(braki_serii(mapa)))]
    if zgoda:
        linie[0] += " " + POTW_ZAPISANE.format(ile=odmiana(len(zgoda), "proces", "procesy", "procesów"))
    if do_poprawy:
        n = len(do_poprawy)
        linie[0] += " " + POTW_DO_POPRAWY.format(ile=_wielka(odmiana(n, "proces", "procesy", "procesów")),
                                                 wraca="wracają" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "wraca")
    return mapa, linie, {p["id"] for p in do_poprawy}


def linia_gdzie_szukalem(p: dict, dobor: dict) -> str:
    """Jedno zdanie przy pytaniu serii: co Czujka znalazła albo gdzie szukała, zanim zapytała."""
    if p["id"] in dobor["do_poprawy"]:
        return GDZIE_POPRAWA.format(zdanie=str(dobor["do_poprawy"][p["id"]]).rstrip("."))
    r = dobor["procesy"].get(p["id"]) or {}
    if r.get("bez_odpowiedzi") or (p["id"] in set(dobor["bez_szukania"]) and not r):
        return GDZIE_CZESC if float(p.get("udzial") or 0) > 0 else GDZIE_BEZ_DOBORU
    if r.get("gdzie"):
        return r["gdzie"] if "nie znalaz" in bez_ogonkow(r["gdzie"]) else f"{r['gdzie'].rstrip('.')}. {NIE_ZNALAZLEM}"
    if float(p.get("udzial") or 0) > 0:
        return GDZIE_CZESC
    return GDZIE_PO_DOBORZE if p["id"] in set(dobor["sprawdzone"]) else GDZIE_BEZ_DOBORU
