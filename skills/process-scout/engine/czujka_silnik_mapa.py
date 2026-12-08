"""Silnik Czujki firmy, budowa mapy z folderu i z rozmowy, zmienione pliki i scalanie obszarów.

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
    bez_ogonkow, CONTRACT, JEZYKI_WSPIERANE, MAKS_DOWODOW, MAPA_GOTOWA, NIEZNANY, odmiana, procent_pl, SEKRETY_RE, SLAD,
    TRYB_ROZMOWY_5_PYTAN, wczytaj_i18n, wersja_skilla, ZNANY,
)
from czujka_silnik_wspolne import (
    bez_obcych_rodzajow_firmy, _BlokadaDoboru, bramka_odpowiedzi, DOWOD_PLIKU_RE, KLUCZ_AUTOMATOW_FIRMY, _lista, menu,
    opisane_lacznie, oznacz_do_potwierdzenia, PLIK_DOBORU, PLIK_MIGAWKI, wczytaj_dobor, wczytaj_stan, zapisz_dobor,
    ZDANIE_PO_CO,
)
from czujka_silnik_folder import (
    _bezpieczna_sciezka, odcisk_folderu, pominiete_foldery, Przeglad, przejrzane_do_zapisu, przejrzyj,
    wczytaj_przejrzane, ZASADA_POMINIETYCH,
)
from czujka_silnik_krok import (
    _czytaj_folder, dopasuj_narzedzia, kanal_zespolu, nastepny_krok, prosby_o_dostep, zastosuj_pamiec,
)
from czujka_silnik_procesy import MAKS_SPOZA_LISTY, miejsca_do_poprawy, ocen_procesy, pokrycie, TROJKA
from czujka_silnik_rozmowa import oznacz_rozmowe, pamiec_z_wywiadem, plan_zlaczy, rozmowa_startowa
from czujka_silnik_spoza import procesy_spoza_listy, scal_spoza_katalogu
from czujka_silnik_obszary import (
    _dowod_procesu, _kroki_z_obszaru, MAKS_OBCYCH_ZRODEL, MAKS_PROCESOW_OBSZARU, obce_zrodla, sprawdz_obszary,
    _w_obcych, wyznacz_powiazania, zrodla_ze_zgoda,
)
from czujka_silnik_wzorce import (
    automaty_firmy, gdzie_szukamy_dalej, obszary_ograniczenia, podsumowanie, pokazane_dla_mapy, poprzedni_przeglad_dzis,
    pytanie_drabiny, wczytaj_wzorce,
)
from czujka_silnik_mostki import (
    podpowiedzi_akademia_dla_mapy, wybierz_mostek_portfela, wykryj_istniejacych_asystentow_akademia,
    wykryj_programy_portfela, zdanie_o_zespole,
)
from czujka_silnik_stan import zlacza_do_podlaczenia
from czujka_silnik_html import ocen_test_autobusu
from czujka_silnik_propozycje import (
    czego_nie_widac, dowod_w_folderze, KLUCZ_ODRZUCONYCH_PROPOZYCJI, KLUCZ_ZATWIERDZONYCH_SPOZA,
    odkryj_propozycje_spoza_katalogu,
)


def _wczytaj_mape_przed(folder_wyniku: Path | None) -> dict | None:
    if folder_wyniku is None:
        return None
    try:
        dane = json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dane if isinstance(dane, dict) and isinstance(dane.get("procesy"), list) else None


def _folder_bez_zmian(mapa_przed: dict | None, pamiec_przegladu: dict | None, odcisk_teraz: str,
                      katalog: dict, pominiete: list[str]) -> bool:
    """Prawda, gdy poprzednia mapa przejrzała cały folder, wersje i pominięte są te same, a pliki nie zmieniły się."""
    if not mapa_przed or not pamiec_przegladu or not odcisk_teraz:
        return False
    if pamiec_przegladu.get("odcisk") != odcisk_teraz:
        return False
    if mapa_przed.get("wersja_skilla") != wersja_skilla():
        return False
    if mapa_przed.get("wersja_katalogu") != katalog.get("wersja"):
        return False
    if sorted(mapa_przed.get("pominiete_foldery") or []) != sorted(pominiete):
        return False
    return bool(mapa_przed.get("folder_przejrzany") or int(mapa_przed.get("nieprzejrzane_pliki") or 0) == 0)


def _zachowaj_przyjete_dowody(procesy: list[dict], mapa_przed: dict, dodatki: dict[str, dict],
                              dowod_ok: "Callable[[str], bool]") -> None:
    """Stabilna liczba (CZUJKA-GLOBAL R1): gdy żaden plik w folderze nie uległ zmianie, przyjęte dowody z plików
    poprzedniej mapy nie znikają przy kolejnym przeglądzie (np. przez limit plików, czasu albo losowy przebieg)."""
    poprz_po_id = {p["id"]: p for p in mapa_przed.get("procesy") or [] if isinstance(p, dict) and p.get("id")}
    for p in procesy:
        pid = p["id"]
        if (dodatki.get(pid) or {}).get("_odrzucony"):
            continue
        poprz = poprz_po_id.get(pid)
        if not poprz:
            continue
        sygnaly_poprz = {
            k: dict(v) for k, v in (poprz.get("opis_z_plikow") or {}).items()
            if k in cpz.SYGNALY and isinstance(v, dict) and v.get("zrodlo") != "złącze"
            and DOWOD_PLIKU_RE.match(str(v.get("dowod") or "")) and dowod_ok(str(v["dowod"]))
        }
        dowody_poprz = [str(d) for d in (poprz.get("dowody") or [])
                        if DOWOD_PLIKU_RE.match(str(d)) and dowod_ok(str(d))]
        if not sygnaly_poprz and not dowody_poprz:
            continue
        opis_teraz = p.setdefault("opis_z_plikow", {})
        for k in ("kto", "jak", "wynik", "wejscie"):
            if k in sygnaly_poprz and k not in opis_teraz:
                opis_teraz[k] = sygnaly_poprz[k]
        dowody_teraz = list(p.get("dowody") or [])
        dodano_dowod = False
        for d in dowody_poprz:
            if d not in dowody_teraz and len(dowody_teraz) < MAKS_DOWODOW:
                dowody_teraz.append(d)
                dodano_dowod = True
        p["dowody"] = dowody_teraz
        if dodano_dowod:
            p["liczba_dowodow"] = max(int(p.get("liczba_dowodow") or 0),
                                      min(int(poprz.get("liczba_dowodow") or 0), len(dowody_teraz)) or len({d.rsplit(":", 1)[0] for d in dowody_teraz}))
        pola_z_plikow = set(p.get("pola_z_plikow") or []) | {cpz.POLE_SYGNALU[k] for k in opis_teraz if k in cpz.POLE_SYGNALU}
        if any(v.get("wykonawca") in ("automat", "asystent") for v in opis_teraz.values()):
            pola_z_plikow.add("narzedzia")
        p["pola_z_plikow"] = sorted(pola_z_plikow)
        if not p.get("wykonawca") and poprz.get("wykonawca"):
            p["wykonawca"] = poprz["wykonawca"]
        plik_poprz = poprz.get("plik_opisu")
        plik_ok = bool(plik_poprz) and not str(plik_poprz).endswith(nk.PLIK_PAMIECI) and dowod_ok(f"{plik_poprz}:1")
        if poprz.get("znaleziony_w_plikach") and plik_ok and p["status"] != ZNANY:
            p["status"] = ZNANY
            p["poziom_dojrzalosci"] = max(int(p.get("poziom_dojrzalosci") or 0), int(poprz.get("poziom_dojrzalosci") or 2))
            p["udzial"] = 1.0
            p["plik_opisu"] = plik_poprz
            p["pola_opisu"] = sorted(set(p.get("pola_opisu") or []) | set(poprz.get("pola_opisu") or []) | pola_z_plikow)
            p["znaleziony_w_plikach"] = True
            p["zrodlo_opisu"] = poprz.get("zrodlo_opisu") or p.get("zrodlo_opisu") or "pliki"
        elif p["status"] != ZNANY and (sygnaly_poprz or dowody_poprz):
            if p["status"] == NIEZNANY:
                p["status"] = SLAD
                p["poziom_dojrzalosci"] = max(int(p.get("poziom_dojrzalosci") or 0), 1)
            udzial_z_plikow = (
                float(poprz.get("udzial") or 0.0) if not poprz.get("pola_z_odpowiedzi")
                else round(min(sum(1 for k in TROJKA if k in sygnaly_poprz), 2) / 3, 4)
            )
            p["udzial"] = max(float(p.get("udzial") or 0.0), min(udzial_z_plikow, round(2 / 3, 4)))
        if not p.get("kroki") and poprz.get("kroki"):
            kroki_ok = [k for k in poprz["kroki"] if isinstance(k, dict)
                        and DOWOD_PLIKU_RE.match(str(k.get("zrodlo") or "")) and dowod_ok(str(k["zrodlo"]))]
            if kroki_ok:
                p["kroki"] = kroki_ok


def buduj_mape(folder: Path, deklarowane: list[str], katalog: dict, folder_wyniku: Path | None,
               nadane: list[str] | None = None, pamiec: list[dict] | None = None, *,
               wywiad: dict | None = None, stan: dict | None = None, zlacza_dostepne: list[str] | None = None,
               slady_zlaczy: dict[str, list[str]] | None = None, odrzucone_odpowiedzi: list[str] | None = None,
               w_trakcie: bool = False, obszary: dict | None = None, procedury_zlaczy: dict[str, list[str]] | None = None,
               maks_plikow: int | None = None, maks_sekund: float | None = None,
               tylko_skroty: set | None = None, start_przegladu: set | None = None) -> dict:
    pamiec = pamiec or []
    wywiad = wywiad or {}
    stan = dict(stan or {})
    teraz_utc = datetime.now(timezone.utc)
    data = teraz_utc.strftime("%Y-%m-%d")
    godzina = teraz_utc.strftime("%H:%M")
    pamiec_przegladu = wczytaj_przejrzane(folder_wyniku)
    pominiete = pominiete_foldery(stan)
    odcisk_teraz = odcisk_folderu(folder, folder_wyniku, pominiete, katalog.get("wersja"))
    mapa_przed = _wczytaj_mape_przed(folder_wyniku)
    poprzedni_dzis = poprzedni_przeglad_dzis(mapa_przed, data)
    bez_zmian = tylko_skroty is None and _folder_bez_zmian(mapa_przed, pamiec_przegladu, odcisk_teraz, katalog, pominiete)
    przeglad = przejrzyj(folder, folder_wyniku, maks_plikow=maks_plikow, maks_sekund=maks_sekund,
                         pamiec_przegladu=pamiec_przegladu, tylko_skroty=tylko_skroty)
    # Materiały o cudzych firmach wskazane przez agentów obszarów liczą się jak rejestr: ślad, nie opis.
    obce = obce_zrodla(obszary or {}, folder, pominiete)
    for pl in przeglad.pliki:
        if obce and _w_obcych(pl.sciezka, obce):
            pl.klasa = cpz.REJESTR
    # Eksporty narzędzi (katalog 1.5.0): z rozpoznanego eksportu liczą się tylko nagłówki i liczba wierszy, więc jego
    # wiersze nie biorą udziału w przeglądzie ani w szkicach; plik zostaje policzony jako przejrzany.
    eksporty = czz.rozpoznaj_eksporty(folder, folder_wyniku, katalog, przeglad.kandydaci_eksportow,
                                      bezpieczna=_bezpieczna_sciezka, sekret=SEKRETY_RE.search)
    pliki_eksportow = set(eksporty.pop("_pliki"))
    for pl in przeglad.pliki:
        if pl.sciezka in pliki_eksportow:
            pl.eksport, pl.linie, pl.tekst, pl.glowa, pl.naglowek = True, [""] * len(pl.linie), "", "", ""
    czytaj = _czytaj_folder(folder, przeglad)
    dodatki, powiazania_obszarow, raport_obszarow = sprawdz_obszary(obszary or {}, folder, folder_wyniku, katalog)
    if obce:
        raport_obszarow["obce_zrodla"] = obce
    procesy = ocen_procesy(katalog, przeglad, dodatki, procedury_zlaczy)
    sprawdz_dowod = dowod_w_folderze(folder_wyniku, folder)
    if bez_zmian and mapa_przed is not None:
        _zachowaj_przyjete_dowody(procesy, mapa_przed, dodatki, sprawdz_dowod)
    # Rozmowa startowa i złącza dają ślad, nigdy proces znany; potem pamięć odpowiedzi na kroki.
    oznacz_rozmowe(procesy, wywiad, katalog, slady_zlaczy or {}, data)
    czz.oznacz_eksporty(procesy, eksporty, nieznany=NIEZNANY, slad=SLAD, maks_dowodow=MAKS_DOWODOW)
    procesy, nie_dotyczy = zastosuj_pamiec(procesy, pamiec, sprawdz_dowod)
    procesy = bez_obcych_rodzajow_firmy(procesy, katalog)
    if folder_wyniku is not None:
        try:
            oczysc_dobor(folder, folder_wyniku)
        except TimeoutError:
            pass  # Dobór zapisują teraz agenci; wyczyści go następna mapa.
    oznacz_do_potwierdzenia(procesy, wczytaj_dobor(folder_wyniku))
    pokr = pokrycie(procesy, katalog["obszary"])
    # Złącza zapisane w konfiguracji asystenta (same nazwy serwerów) są już podłączone: Czujka nie każe ich
    # podłączać, tylko pyta o zgodę na odczyt.
    zlacza_dostepne = list(zlacza_dostepne or []) + [s for s in przeglad.serwery_zlaczy if s not in (zlacza_dostepne or [])]
    zlacza = plan_zlaczy(katalog, zlacza_dostepne, stan)
    # Złącza z konfiguracji asystenta (same nazwy serwerów) liczą się jak narzędzia firmy.
    deklarowane = (list(deklarowane) + _lista(wywiad.get("narzedzia")) + _lista(wywiad.get("dokumenty"))
                   + przeglad.serwery_zlaczy)
    narzedzia, nieznane = dopasuj_narzedzia(katalog, deklarowane)
    # Dostęp nadany w odpowiedzi na krok liczy się jak nadany w poprzednim przebiegu.
    nadane_z_pamieci = [k for k, st in nk.decyzje_dostepu(pamiec).items() if st == nk.NADANY]
    nadane_n, _ = dopasuj_narzedzia(katalog, (nadane or []) + nadane_z_pamieci + zlacza["zgoda"])
    warstwa_rodzaju = {r["id"]: r["warstwa"] for r in katalog["rodzaje_narzedzi"]}
    nadane_warstwy = {1} | {warstwa_rodzaju[n["rodzaj"]] for n in nadane_n}
    teraz, pozniej = prosby_o_dostep(katalog, narzedzia, procesy, nadane_warstwy)
    przejrzane = sum(1 for pl in przeglad.pliki if not (pl.tylko_nazwa and pl.klasa == cpz.AUTOMAT))
    # Najwyżej jedna prośba o dostęp naraz: czekająca zgoda na złącze wypiera prośbę z kroków. Prośby nie trafiają
    # do wyboru, zamiast znikać po obcięciu do `MAKS_KROKOW` (wtedy mapa miała dwa kroki, TASK#cto-czujka-zlacze-dwa-kroki).
    krok = nastepny_krok(katalog, procesy, [] if zlacza["prosba"] else teraz, pamiec, czytaj, kanal_zespolu(wywiad),
                         przejrzane, folder=folder, pominiete=pominiete_foldery(stan))
    krok["nie_dotyczy"] = nie_dotyczy
    krok["planowane"] = sorted(p["nazwa"] for p in procesy if p.get("planowany"))
    # Drabina braków, szczebel 3: jedno konkretne pytanie o brak, gdy kroki nie mają żadnego pytania.
    # Kroków jest najwyżej trzy: przy komplecie pytanie zastępuje ostatni krok.
    if (dodatkowe := pytanie_drabiny(procesy, krok["kroki"], pamiec)):
        krok["kroki"] = krok["kroki"][:nk.MAKS_KROKOW - 1] + [dodatkowe]
        for n, k in enumerate(krok["kroki"], start=1):
            k["numer"] = n
        krok["linia"] = nk.linia_startowa(krok["kroki"])
    powiazania = wyznacz_powiazania(procesy, przeglad, powiazania_obszarow)
    if bez_zmian and mapa_przed is not None:
        po_id_p = {p["id"]: p for p in procesy}
        zajete_pw = {(pw["z"], pw["do"]) for pw in powiazania}
        for pw in sorted(mapa_przed.get("powiazania") or [], key=lambda x: (str(x.get("z") or ""), str(x.get("do") or ""), str(x.get("dowod") or ""))):
            if len(powiazania) >= cpz.MAKS_POWIAZAN or not isinstance(pw, dict):
                break
            z_id, do_id, dow_pw = pw.get("z"), pw.get("do"), str(pw.get("dowod") or "")
            if ((z_id, do_id) in zajete_pw or z_id not in po_id_p or do_id not in po_id_p
                    or NIEZNANY in (po_id_p[z_id]["status"], po_id_p[do_id]["status"])
                    or not DOWOD_PLIKU_RE.match(dow_pw) or not sprawdz_dowod(dow_pw)):
                continue
            zajete_pw.add((z_id, do_id))
            powiazania.append(dict(pw))
    spoza_z_plikow = procesy_spoza_listy(przeglad, procesy, katalog, czytaj)
    for p in procesy:
        kroki_p = (dodatki.get(p["id"]) or {}).get("_kroki")
        if kroki_p and p["status"] != NIEZNANY:
            p["kroki"] = kroki_p
    spoza_katalogu = raport_obszarow.pop("procesy_spoza_katalogu", []) if raport_obszarow else []
    # Proces od agenta, którego nazwa nie powtarza słów z pliku („Codzienne przypomnienie trzech zadań” przy pliku
    # „3 taski”), zostaje, gdy jego dowód leży w pliku, który silnik sam uznał za proces spoza listy.
    pliki_silnika = {str(d).rsplit(":", 1)[0] for x in spoza_z_plikow for d in (x.get("dowody") or [x.get("dowod")]) if d}
    spoza_katalogu += [x for x in (raport_obszarow.pop("_spoza_bez_slow", []) if raport_obszarow else [])
                       if x["dowod"].rsplit(":", 1)[0] in pliki_silnika]
    if bez_zmian and mapa_przed is not None:
        # Przy niezmienionym folderze przyjęte procesy spoza listy (np. nazwane przez `nazwij` albo z poprzedniego
        # przeglądu) zostają na mapie, dopóki ich dowód jest ważny w folderze.
        poprz_spoza = [
            {k: v for k, v in x.items() if k != "nazwa_robocza"}
            for x in (mapa_przed.get("procesy_spoza_katalogu") or [])
            if isinstance(x, dict) and x.get("nazwa") and DOWOD_PLIKU_RE.match(str(x.get("dowod") or ""))
            and sprawdz_dowod(str(x["dowod"]))
        ]
        spoza_katalogu = spoza_katalogu + poprz_spoza
    spoza_katalogu, liczba_spoza, spoza_do_nazwania = scal_spoza_katalogu(spoza_katalogu, spoza_z_plikow, katalog)
    # Zachowaj procesy zatwierdzone wcześniej przez właściciela w stan.json (stałe procesy na mapie).
    znane_nazwy_spoza = {bez_ogonkow(str(x.get("nazwa") or "")) for x in spoza_katalogu if isinstance(x, dict)}
    for zatw in (stan.get(KLUCZ_ZATWIERDZONYCH_SPOZA) or []):
        if not isinstance(zatw, dict) or not zatw.get("nazwa"):
            continue
        klucz_z = bez_ogonkow(str(zatw["nazwa"]))
        if klucz_z in znane_nazwy_spoza or len(spoza_katalogu) >= MAKS_SPOZA_LISTY:
            continue
        spoza_katalogu.append(dict(zatw))
        znane_nazwy_spoza.add(klucz_z)
        liczba_spoza += 1
    propozycje_spoza = odkryj_propozycje_spoza_katalogu(
        przeglad,
        procesy,
        katalog,
        czytaj,
        istniejace_spoza=spoza_katalogu,
        odrzucone_ids=set(stan.get(KLUCZ_ODRZUCONYCH_PROPOZYCJI) or []),
    )
    for p in procesy:
        p.pop("_czesciowy", None)
        p.pop("_osoba", None)
        p.pop("_trafienia", None)
    # Automaty, które firma już ma (decyzja lidera 13.10.2026): mapa mówi „Masz już automat” zamiast polecać.
    wzorce_mapy = wczytaj_wzorce()
    for p in procesy:
        juz = automaty_firmy(p, wzorce_mapy, czytaj)
        if juz:
            p[KLUCZ_AUTOMATOW_FIRMY] = juz
    # Od 0.1.7 mapa z blokiem wyboru nie niesie zdania o zespole ani pytania o opinię; przebieg tylko
    # zapisuje dzień mapy, a obie rzeczy dają `na_koniec` po wybranej opcji.
    _, stan = zdanie_o_zespole(stan, pokr["znane"], data, w_trakcie=w_trakcie, tylko_licz=True)
    zdanie = pytanie = None
    odmowy = sorted(k for k, v in (stan.get("zlacza") or {}).items() if v.get("decyzja") == "odmowa")
    do_podlaczenia = zlacza_do_podlaczenia(katalog, wywiad, deklarowane, zlacza_dostepne or [], odmowy)
    ogr = obszary_ograniczenia(procesy, wywiad, katalog)
    priorytet_ogr = list(ogr.get("obszary") or ()) if ogr.get("zrodlo") == "co_boli" else []
    istniejacy_asystenci = wykryj_istniejacych_asystentow_akademia(
        folder, przeglad, folder_wyniku=folder_wyniku, pominiete=pominiete
    )
    wynik = {
        "contract": CONTRACT, "status": MAPA_GOTOWA, "wersja_skilla": wersja_skilla(),
        "wersja_katalogu": katalog.get("wersja"), "poziom": "solo",
        "data": data, "godzina": godzina,
        "poprzedni_przeglad_dzis": poprzedni_dzis,
        "glowne_ograniczenie": ogr,
        "przejrzane_pliki": przejrzane, "pominiete_pliki_z_sekretami": przeglad.pominiete_sekrety,
        "pominiete_foldery": pominiete_foldery(stan), "pominiete_duze_pliki": przeglad.pominiete_duze, "pominiete_kopie_folderow": przeglad.pominiete_kopie,
        "limit_plikow_osiagniety": przeglad.limit_plikow,
        "wszystkie_pliki": przeglad.wszystkie_pliki, "pominiete_limitem": przeglad.pominiete_limitem,
        "limit_czasu_osiagniety": przeglad.limit_czasu, "przejrzane_nazwy_skryptow": przeglad.nazwy_skryptow,
        "przejrzane_wg_rodzaju": przeglad.przejrzane_wg_rodzaju, "czas_przegladu_s": przeglad.czas_s,
        "zlacza_z_konfiguracji": przeglad.serwery_zlaczy,
        "zrodla_prawdy": zrodla_ze_zgoda(przeglad.zrodla_prawdy, stan),
        "przeszukanie_obszarow": raport_obszarow, "powiazania": powiazania,
        "pominiete_fragmenty_jak_polecenia": przeglad.wstrzykniecia[:20],
        "pokrycie": pokr, "procesy": procesy,
        "miejsca_do_poprawy": miejsca_do_poprawy(procesy, pokr, obszary_priorytet=priorytet_ogr),
        "czego_nie_widac": czego_nie_widac(procesy, katalog, obszary_priorytet=priorytet_ogr),
        "narzedzia": [{"nazwa": n["nazwa"], "rodzaj": n["rodzaj"], "warstwa": warstwa_rodzaju[n["rodzaj"]]} for n in narzedzia],
        "narzedzia_spoza_katalogu": nieznane, "prosby_o_dostep": teraz, "kolejne_prosby": pozniej,
        "nastepny_krok": krok,
        "rozmowa_startowa": rozmowa_startowa(procesy, wywiad, narzedzia, odrzucone_odpowiedzi or []),
        "zlacza": zlacza, "zdanie_o_zespole": zdanie, "pytanie_o_opinie": pytanie, "_stan": stan,
        "zlacza_do_podlaczenia": do_podlaczenia, "procesy_spoza_katalogu": spoza_katalogu,
        "liczba_spoza_katalogu": liczba_spoza, "spoza_do_nazwania": spoza_do_nazwania,
        "propozycje_spoza_katalogu": propozycje_spoza,
        "zrodla_eksporty": eksporty,
    }
    wynik["mostek_akademia"] = {
        "aktywny": True,
        "istniejacy_asystenci": sorted(istniejacy_asystenci),
        "podpowiedzi": podpowiedzi_akademia_dla_mapy(
            wynik, jezyk="pl", istniejacy_asystenci=istniejacy_asystenci
        ),
    }
    posiadane_programy = wykryj_programy_portfela(
        folder, przeglad, folder_wyniku=folder_wyniku, pominiete=pominiete
    )
    wynik["mostek_portfela"] = wybierz_mostek_portfela(
        wynik, jezyk="pl", posiadane_programy=posiadane_programy
    )
    if wynik.get("jezyk", "pl") == "pl":
        wynik["test_autobusu"] = ocen_test_autobusu(wynik)
    wynik["gdzie_szukamy_dalej"] = gdzie_szukamy_dalej(wynik, katalog, wywiad, krok["kroki"],
                                                       do_podlaczenia=do_podlaczenia,
                                                       pokazane=pokazane_dla_mapy(stan))
    # Migawka czasu zmian obejmuje pliki ze wszystkich partii, które nadal są w folderze: odświeżenie przyrostowe nie
    # bierze plików z wcześniejszej partii za nowe.
    stara_migawka = (pamiec_przegladu or {}).get("migawka") or {}
    wynik["_pliki_mapy"] = {**{r: t for r, t in stara_migawka.items() if r in przeglad.sciezki_wszystkich},
                            **migawka_plikow(folder, przeglad)}
    wynik["_przejrzane"] = przejrzane_do_zapisu(przeglad, pamiec_przegladu, odcisk=odcisk_teraz)
    wynik["przejrzane_lacznie"] = len(set(wynik["_przejrzane"]["skroty"]) - przeglad.skroty_za_duzych)
    nieprzejrzane = przeglad.skroty_wszystkich - set(wynik["_przejrzane"]["skroty"]) - set(wynik["_przejrzane"]["za_duze"])
    wynik["nieprzejrzane_pliki"] = len(nieprzejrzane)
    # Przegląd partiami (0.1.24): plik, którego nie było w folderze na starcie „Szukaj dalej”, nie trzyma przeglądu
    # w nieskończoność. Przebieg 19.10.2026 na folderze z 65203 plikami: w każdej partii inne sesje dopisywały kilka
    # plików między `kandydaci` a mapą partii, więc „Zostało 1 plik” wracało w partii 7, 8 i 9, a koniec nie przychodził.
    nowe_w_trakcie = len(nieprzejrzane - start_przegladu) if start_przegladu is not None else 0
    wynik["nowe_w_trakcie_przegladu"] = nowe_w_trakcie
    wynik["folder_przejrzany"] = len(nieprzejrzane) == nowe_w_trakcie
    wynik["kolejna_partia"] = przeglad.kolejna_partia
    wynik["przejrzane_w_tej_partii"] = len(przeglad.skroty_przeczytanych - set((pamiec_przegladu or {}).get("skroty") or ()))
    return wynik


def odpowiedz_po_mapie_rozmowy(mapa: dict, katalog: dict, jezyk: str = "pl") -> dict:
    """Czytelna odpowiedź po mapie R2 z 5 pytań bez dostępu do lokalnego folderu (PL lub EN)."""
    p = mapa["pokrycie"]
    slady = [x for x in mapa.get("procesy") or [] if x.get("status") == SLAD]
    niewidoczne = mapa.get("czego_nie_widac") or []
    ogr = mapa.get("glowne_ograniczenie") or {}
    liczba_procesow = len(katalog.get("procesy") or ())
    liczba_obszarow = len(katalog.get("obszary") or ())

    if jezyk == "en":
        i18n = wczytaj_i18n("en")
        ekrany = i18n.get("ekrany") or {}
        obszary_en = i18n.get("obszary") or {}
        procesy_en = i18n.get("procesy") or {}
        naglowek = (
            f"Process Scout: {p['procent']}% documented across {liczba_procesow} business processes "
            f"({len(slady)} process traces spotted from your 5-question chat)."
        )
        wstep = ekrany["lista_czujki_wstep"].format(liczba_procesow=liczba_procesow, liczba_obszarow=liczba_obszarow)
        slady_nazwy = [procesy_en.get(x["id"], {}).get("nazwa") or x["nazwa"] for x in slady[:6]]
        linia_slady = (
            "Spotted from your answers: " + ", ".join(slady_nazwy) + "."
            if slady_nazwy
            else "No specific process names were matched yet; start by naming the main workflow that hurts most."
        )
        linia_bol = ""
        if ogr.get("obszar_id"):
            obs_en = (obszary_en.get(ogr["obszar_id"]) or {}).get("nazwa") or ogr.get("obszar_nazwa") or ogr["obszar_id"]
            linia_bol = f"Main bottleneck area: {obs_en}. Start by documenting one core workflow there."
        id_po_nazwie = {pr["nazwa"]: pr["id"] for pr in katalog.get("procesy") or ()}
        luki_nazwy = [
            procesy_en.get(x.get("id") or id_po_nazwie.get(x.get("proces", ""), ""), {}).get("nazwa")
            or x.get("proces") or x.get("nazwa") or ""
            for x in niewidoczne[:3]
        ]
        luki_nazwy = [x for x in luki_nazwy if x]
        linia_luki = (
            "Not visible yet: " + ", ".join(luki_nazwy) + ". Ask if you want to know why each matters."
            if luki_nazwy
            else ""
        )
        menu_en = "\n".join([ekrany["menu_naglowek"], *ekrany["menu_opcje"], "", ekrany["menu_stopka"]])
        akapit_1 = "\n".join(x for x in (naglowek, ekrany["tryb_rozmowy_bez_plikow"]) if x)
        akapit_2 = "\n".join(x for x in (wstep, linia_slady, linia_bol, linia_luki) if x)
        akapit_3 = "\n".join(x for x in (ekrany["zdanie_po_co"], ekrany["tryb_rozmowy_propozycja_folderu"]) if x)
        tekst = "\n\n".join([akapit_1, akapit_2, akapit_3, menu_en])
        return {
            "naglowek": naglowek,
            "zdanie": akapit_2,
            "po_co": ekrany["zdanie_po_co"],
            "naglowek_wyboru": ekrany["menu_naglowek"],
            "opcje": mapa.get("gdzie_szukamy_dalej") or [],
            "tekst": tekst,
        }

    naglowek = (
        f"Mapa firmy: {procent_pl(p['procent'])} listy Czujki, opisanych procesów łącznie: {opisane_lacznie(mapa)} "
        f"(ślady z rozmowy: {len(slady)})."
    )
    bez_plikow = ("Mapa powstała z 5 pytań rozmowy startowej bez otwierania żadnego pliku firmy. "
                  "Odpowiedzi z rozmowy są śladem, dopóki nie opiszesz, kto prowadzi proces, jak działa i po czym widać, że gotowe.")
    slady_nazwy = [x["nazwa"] for x in slady[:6]]
    linia_slady = (
        "Z Twoich odpowiedzi widać już ślady: " + ", ".join(slady_nazwy) + "."
        if slady_nazwy
        else "Z samej rozmowy nie dopasowałem jeszcze konkretnego procesu. Zacznij od opisania tej jednej rzeczy, która boli najbardziej."
    )
    linia_bol = ogr.get("zdanie") or ""
    luki_nazwy = [x.get("w_zdaniu") or x.get("nazwa") or "" for x in niewidoczne[:3]]
    luki_nazwy = [x for x in luki_nazwy if x]
    linia_luki = (
        "Czego u Ciebie nie widać: " + ", ".join(luki_nazwy) + ". Jeśli chcesz, powiem, po co są."
        if luki_nazwy
        else ""
    )
    propozycja_folderu = (
        "Jeśli później uruchomisz Czujkę w folderze firmy na komputerze, przejrzy go tylko do odczytu i automatycznie uzupełni opisane procesy."
    )
    akapit_1 = "\n".join([naglowek, bez_plikow])
    akapit_2 = "\n".join(x for x in (linia_slady, linia_bol, linia_luki) if x)
    akapit_3 = "\n".join([ZDANIE_PO_CO, propozycja_folderu])
    tekst = "\n\n".join([akapit_1, akapit_2, akapit_3, menu(mapa)])
    return {
        "naglowek": naglowek,
        "zdanie": akapit_2,
        "po_co": ZDANIE_PO_CO,
        "naglowek_wyboru": "Co robimy?",
        "opcje": mapa.get("gdzie_szukamy_dalej") or [],
        "tekst": tekst,
    }


def buduj_mape_z_rozmowy(
    katalog: dict,
    wywiad: dict | None,
    *,
    jezyk: str = "pl",
    odrzucone_odpowiedzi: list[str] | None = None,
    zlacza_dostepne: list[str] | None = None,
    slady_zlaczy: dict[str, list[str]] | None = None,
    pamiec: list[dict] | None = None,
    stan: dict | None = None,
) -> dict:
    """Ścieżka R2: buduje mapę procesów wyłącznie z 5 pytań rozmowy startowej.

    Dowód negatywny R2: ta funkcja NIE wywołuje `przejrzyj`, `odcisk_folderu`, `pliki_folderu`
    ani żadnego odczytu systemu plików firmy. `przejrzane_pliki == 0`, `wszystkie_pliki == 0`.
    """
    jezyk = jezyk if jezyk in JEZYKI_WSPIERANE else "pl"
    wywiad = dict(wywiad or {})
    stan = dict(stan or {})
    teraz_utc = datetime.now(timezone.utc)
    data = teraz_utc.strftime("%Y-%m-%d")
    godzina = teraz_utc.strftime("%H:%M")
    if wywiad and not wywiad.get("data"):
        wywiad["data"] = data

    przeglad = Przeglad()
    procesy = ocen_procesy(katalog, przeglad, {}, None)
    oznacz_rozmowe(procesy, wywiad, katalog, slady_zlaczy or {}, data, jezyk=jezyk)
    pamiec_razem = pamiec_z_wywiadem(list(pamiec or []), wywiad, katalog, jezyk=jezyk)
    procesy, nie_dotyczy = zastosuj_pamiec(procesy, pamiec_razem, lambda _dowod: False)
    procesy = bez_obcych_rodzajow_firmy(procesy, katalog)
    pokr = pokrycie(procesy, katalog["obszary"])

    deklarowane = _lista(wywiad.get("narzedzia")) + _lista(wywiad.get("dokumenty"))
    narzedzia, nieznane = dopasuj_narzedzia(katalog, deklarowane)
    warstwa_rodzaju = {r["id"]: r["warstwa"] for r in katalog["rodzaje_narzedzi"]}
    zlacza = plan_zlaczy(katalog, list(zlacza_dostepne or []), stan)
    teraz, pozniej = prosby_o_dostep(katalog, narzedzia, procesy, {1})
    krok = nastepny_krok(katalog, procesy, [] if zlacza["prosba"] else teraz, pamiec_razem,
                         lambda _rel: None, kanal_zespolu(wywiad), 0, folder=None, pominiete=[])
    krok["nie_dotyczy"] = nie_dotyczy
    krok["planowane"] = sorted(p["nazwa"] for p in procesy if p.get("planowany"))
    if (dodatkowe := pytanie_drabiny(procesy, krok["kroki"], pamiec_razem)):
        krok["kroki"] = krok["kroki"][:nk.MAKS_KROKOW - 1] + [dodatkowe]
        for n, k in enumerate(krok["kroki"], start=1):
            k["numer"] = n
        krok["linia"] = nk.linia_startowa(krok["kroki"])

    ogr = obszary_ograniczenia(procesy, wywiad, katalog)
    priorytet_ogr = list(ogr.get("obszary") or ()) if ogr.get("zrodlo") == "co_boli" else []
    do_podlaczenia = zlacza_do_podlaczenia(katalog, wywiad, deklarowane, zlacza_dostepne or [], [])

    wynik = {
        "contract": CONTRACT,
        "status": MAPA_GOTOWA,
        "tryb_mapy": TRYB_ROZMOWY_5_PYTAN,
        "bez_folderu": True,
        "jezyk": jezyk,
        "wersja_skilla": wersja_skilla(),
        "wersja_katalogu": katalog.get("wersja"),
        "poziom": "solo",
        "data": data,
        "godzina": godzina,
        "poprzedni_przeglad_dzis": None,
        "glowne_ograniczenie": ogr,
        "przejrzane_pliki": 0,
        "pominiete_pliki_z_sekretami": 0,
        "pominiete_foldery": [],
        "pominiete_duze_pliki": 0,
        "pominiete_kopie_folderow": 0,
        "limit_plikow_osiagniety": False,
        "wszystkie_pliki": 0,
        "pominiete_limitem": 0,
        "limit_czasu_osiagniety": False,
        "przejrzane_nazwy_skryptow": 0,
        "przejrzane_wg_rodzaju": {},
        "czas_przegladu_s": 0.0,
        "zlacza_z_konfiguracji": [],
        "zrodla_prawdy": [],
        "przeszukanie_obszarow": {},
        "powiazania": [],
        "pominiete_fragmenty_jak_polecenia": [],
        "pokrycie": pokr,
        "procesy": procesy,
        "miejsca_do_poprawy": miejsca_do_poprawy(procesy, pokr, obszary_priorytet=priorytet_ogr),
        "czego_nie_widac": czego_nie_widac(procesy, katalog, obszary_priorytet=priorytet_ogr),
        "narzedzia": [{"nazwa": n["nazwa"], "rodzaj": n["rodzaj"], "warstwa": warstwa_rodzaju[n["rodzaj"]]} for n in narzedzia],
        "narzedzia_spoza_katalogu": nieznane,
        "prosby_o_dostep": teraz,
        "kolejne_prosby": pozniej,
        "nastepny_krok": krok,
        "rozmowa_startowa": rozmowa_startowa(procesy, wywiad, narzedzia, odrzucone_odpowiedzi or []),
        "zlacza": zlacza,
        "zdanie_o_zespole": None,
        "pytanie_o_opinie": None,
        "na_koniec": None,
        "zlacza_do_podlaczenia": do_podlaczenia,
        "procesy_spoza_katalogu": [],
        "liczba_spoza_katalogu": 0,
        "propozycje_spoza_katalogu": [],
        "spoza_do_nazwania": [],
        "zrodla_eksporty": {},
        "zapisane_pliki": [],
        "przejrzane_lacznie": 0,
        "nieprzejrzane_pliki": 0,
        "folder_przejrzany": False,
        "kolejna_partia": False,
        "przejrzane_w_tej_partii": 0,
    }
    wynik["mostek_akademia"] = {
        "aktywny": jezyk == "pl",
        "istniejacy_asystenci": [],
        "podpowiedzi": podpowiedzi_akademia_dla_mapy(wynik, jezyk=jezyk, istniejacy_asystenci=set()),
    }
    wynik["mostek_portfela"] = wybierz_mostek_portfela(wynik, jezyk=jezyk, posiadane_programy=set())
    wynik["gdzie_szukamy_dalej"] = gdzie_szukamy_dalej(
        wynik, katalog, wywiad, krok["kroki"], do_podlaczenia=do_podlaczenia, pokazane={}
    )
    wynik["podsumowanie"] = podsumowanie(wynik)
    wynik["odpowiedz_po_mapie"] = odpowiedz_po_mapie_rozmowy(wynik, katalog, jezyk=jezyk)
    return wynik
MAKS_ZMIENIONYCH = 200


def migawka_plikow(folder: Path, przeglad: Przeglad) -> dict[str, float]:
    wynik = {}
    for pl in przeglad.pliki:
        if pl.sciezka.startswith("plik z danymi kontaktowymi"):
            continue
        try:
            wynik[pl.sciezka] = round((folder / pl.sciezka).stat().st_mtime, 3)
        except OSError:
            continue
    return wynik


def zmienione_pliki(folder: Path, folder_wyniku: Path, maks_plikow: int | None = None,
                    maks_sekund: float | None = None) -> dict:
    """Pliki nowe i zmienione od ostatniej mapy, najpierw opisy i konfiguracja asystenta. Bez zapisu."""
    try:
        stara = json.loads((folder_wyniku / PLIK_MIGAWKI).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stara = None
    if not isinstance(stara, dict):
        return {"contract": CONTRACT, "pierwsza_mapa": True, "zmienione": [], "nowe": [], "usuniete": 0,
                "tryb": "pelne_sledztwo"}
    przeglad = przejrzyj(folder, folder_wyniku, maks_plikow=maks_plikow, maks_sekund=maks_sekund)
    teraz = migawka_plikow(folder, przeglad)
    zmienione = [r for r, t in teraz.items() if r in stara and abs(float(stara[r]) - t) > 0.001]
    nowe = [r for r in teraz if r not in stara]
    # Migawka obejmuje pliki ze wszystkich partii (0.1.9): usunięty to plik, którego nie ma już w folderze.
    usuniete = sum(1 for r in stara if r not in przeglad.sciezki_wszystkich)
    klucz = lambda r: cpz.klucz_kolejnosci(r, cpz.klasa_pliku(r), ())
    return {"contract": CONTRACT, "pierwsza_mapa": False, "zmienione": sorted(zmienione, key=klucz)[:MAKS_ZMIENIONYCH],
            "nowe": sorted(nowe, key=klucz)[:MAKS_ZMIENIONYCH], "liczba_zmienionych": len(zmienione),
            "liczba_nowych": len(nowe), "usuniete": usuniete,
            "pominiete_foldery": pominiete_foldery(wczytaj_stan(folder_wyniku)), "zasada_pominietych": ZASADA_POMINIETYCH,
            "tryb": "bez_agentow" if not (zmienione or nowe) else "przyrostowo"}


def _liczba_wpisu(wartosc) -> int:
    if isinstance(wartosc, bool):
        return 0
    if isinstance(wartosc, (int, float)):
        return max(0, int(wartosc))
    return int(wartosc) if isinstance(wartosc, str) and wartosc.isdigit() else 0


def scal_obszary(stare: dict, nowe: dict, folder: Path, folder_wyniku: Path | None, katalog: dict, *,
                 pelne: bool = False, przyrost: bool = False) -> dict:
    """Wyniki obszarów z kolejnej partii razem z zapamiętanymi, bez utraty dowodu przyjętego wcześniej.

    Zgłoszenie Mirka 19.10.2026: „Szukaj dalej” zespołem agentów dało 77,5% po 84,7%. Do 0.1.20 mapa z `--obszary`
    zastępowała zapamiętane wyniki obszarów wynikiem tej partii, więc proces potwierdzony przez agenta wcześniej
    znikał, gdy agent kolejnej partii (widzący inne pliki) go nie powtórzył albo odrzucił. Teraz przy tym samym
    procesie każde pole opisu (kto, jak, wynik, wejście) bierze świeższy dowód, gdy przechodzi on sprawdzenie
    w folderze, a inaczej dowód zapamiętany; kroki, powiązania, odrzucenia i obce źródła się sumują. Odrzucenie z jednej
    partii nie kasuje procesu z dowodem z drugiej. Dowód, którego nie ma już w folderze, i tak odpada przy ocenie mapy.
    Liczba przejrzanych plików i czas obszaru pochodzą z najświeższego wyniku tego obszaru. Odrzucenie liczy się
    w całym wyniku, nie w jednym obszarze, bo mapa zdejmuje odrzucony proces niezależnie od obszaru (recenzja 0.1.21).
    `pelne` (cały folder przejrzany, każdy obszar sprawdzony od nowa): obce źródła i odrzucenia obszaru z nowego
    wyniku zastępują zapamiętane, a proces odrzucony w nowym wyniku traci dowody zapamiętane, więc pomyłkę agenta
    z dawnej partii (także błędne przyjęcie procesu) da się naprawić kolejnym „Szukaj dalej”. Źródło dowodu procesu
    to przebieg, z którego pochodzi dowód przechodzący sprawdzenie, nie sama wzmianka o procesie (recenzja, runda 2)."""
    if not (stare or {}).get("obszary"):
        return nowe or {}
    if not (nowe or {}).get("obszary"):
        return stare
    procesy_k = {p["id"]: p for p in katalog["procesy"]}
    po_nazwie = {bez_ogonkow(p["nazwa"]): p["id"] for p in katalog["procesy"]}
    pamiec: dict = {}
    sprawdzone: dict[tuple[str, str], bool] = {}

    def klucz(wpis: dict) -> str:
        nazwa = bez_ogonkow(str(wpis.get("proces") or wpis.get("nazwa") or "")).strip()
        pid = wpis.get("id") if wpis.get("id") in procesy_k else po_nazwie.get(nazwa)
        return pid or f"spoza:{nazwa or str(wpis.get('id') or '')}"

    nowe_obszary = {str(o.get("obszar")) for o in nowe.get("obszary") or [] if isinstance(o, dict) and o.get("obszar")}
    # Obce źródła wyniku po scaleniu (przy `pelne` stare obszary obecne w nowym wyniku się nie liczą): dowód z nich
    # nie jest dowodem procesu także przy scalaniu, tak jak przy ocenie mapy (recenzja 0.1.21, runda 3).
    obce_wpisy = [w for zrodlo, dane in (("nowe", nowe), ("stare", stare)) for o in dane.get("obszary") or []
                  if isinstance(o, dict) and isinstance(o.get("obce_zrodla"), list)
                  and not (pelne and zrodlo == "stare" and str(o.get("obszar")) in nowe_obszary)
                  for w in o["obce_zrodla"] if isinstance(w, dict)]
    obce = obce_zrodla({"obszary": [{"obce_zrodla": obce_wpisy}]}, folder, pominiete_foldery(wczytaj_stan(folder_wyniku)))

    def ok(pid: str, pole) -> bool:
        if pid not in procesy_k or not isinstance(pole, dict) or not pole.get("dowod"):
            return False
        k = (pid, str(pole["dowod"]))
        if k not in sprawdzone:
            dowod, powod = _dowod_procesu(pid, pole["dowod"], procesy_k, folder, folder_wyniku, pamiec)
            sprawdzone[k] = not powod and not _w_obcych(dowod.rsplit(":", 1)[0], obce)
        return sprawdzone[k]

    def ma_dowod(k: str, wpis: dict) -> bool:
        if any(ok(k, wpis.get(pole)) for pole in cpz.SYGNALY if pole in wpis):
            return True
        return k in procesy_k and bool(wpis.get("kroki")) and bool(
            _kroki_z_obszaru(k, wpis["kroki"], procesy_k, folder, folder_wyniku, pamiec, obce))

    scalone: dict[str, dict] = {}
    # Pełne śledztwo i przyrost (agent przeczytał zmienione pliki, 0.1.22): procesy, które nowy wynik odrzucił
    # z powodem (w dowolnym obszarze), nie biorą dowodów z zapamiętanych. Odrzucenie bez powodu mapa pomija, więc nie
    # kasuje też zapamiętanych dowodów.
    def odrzucenie_z_powodem(w: dict) -> bool:
        powod = re.sub(r"\s+", " ", str(w.get("powod") or "")).strip()[:cpz.MAKS_TEKSTU]
        return bool(powod) and bramka_odpowiedzi(powod)

    odrzucone_teraz = {klucz(w) for o in nowe.get("obszary") or [] if isinstance(o, dict)
                       for w in (o.get("odrzucone") if isinstance(o.get("odrzucone"), list) else [])
                       if isinstance(w, dict) and odrzucenie_z_powodem(w)} if pelne or przyrost else set()
    # Pola opisu, dla których nowy wynik ma dowód przechodzący sprawdzenie (w dowolnym obszarze): zapamiętany dowód
    # tego pola nie wypiera świeższego, także gdy proces stoi teraz w innym obszarze niż wcześniej (recenzja 0.1.22).
    swieze = {(klucz(w), pole) for o in nowe.get("obszary") or [] if isinstance(o, dict)
              for w in (o.get("procesy") if isinstance(o.get("procesy"), list) else [])[:MAKS_PROCESOW_OBSZARU]
              if isinstance(w, dict) for pole in cpz.SYGNALY if ok(klucz(w), w.get(pole))}
    for zrodlo, dane in (("nowe", nowe), ("stare", stare)):
        for o in dane.get("obszary") or []:
            if not isinstance(o, dict) or not o.get("obszar"):
                continue
            zastap = pelne and zrodlo == "stare" and str(o["obszar"]) in nowe_obszary
            # Liczba plików i czas z najświeższego wyniku obszaru: linia obszaru w tekście mapy podaje tę samą liczbę
            # co meldunek na żywo po tym obszarze (test Mirka 13.10.2026).
            m = scalone.setdefault(str(o["obszar"]), {"obszar": str(o["obszar"]),
                                                       "przejrzane_pliki": _liczba_wpisu(o.get("przejrzane_pliki")),
                                                       "czas_s": _liczba_wpisu(o.get("czas_s")),
                                                       "procesy": {}, "odrzucone": {}, "obce_zrodla": {}})
            for wpis in (o.get("procesy") if isinstance(o.get("procesy"), list) else [])[:MAKS_PROCESOW_OBSZARU]:
                if not isinstance(wpis, dict):
                    continue
                k = klucz(wpis)
                if zrodlo == "stare" and k in odrzucone_teraz:
                    continue
                if zrodlo == "stare":
                    wpis = {p: v for p, v in wpis.items() if (k, p) not in swieze}
                zrodla = {zrodlo} if ma_dowod(k, wpis) else set()
                if k not in m["procesy"]:
                    m["procesy"][k] = {**wpis, "_zrodla": zrodla}
                    continue
                cel = m["procesy"][k]
                cel["_zrodla"] |= zrodla
                for pole in cpz.SYGNALY:
                    if pole in wpis and (pole not in cel or (not ok(k, cel[pole]) and ok(k, wpis[pole]))):
                        cel[pole] = wpis[pole]
                for pole in ("kroki", "wykonawca", "opis"):
                    if not cel.get(pole) and wpis.get(pole):
                        cel[pole] = wpis[pole]
                pw = [x for x in (cel.get("powiazania") or []) + (wpis.get("powiazania") or []) if isinstance(x, dict)]
                pw_unikalne = {(str(x.get("do") or ""), str(x.get("dowod") or "")): x for x in pw}
                cel["powiazania"] = [pw_unikalne[k_pw] for k_pw in sorted(pw_unikalne)][:8]
            for wpis in (o.get("odrzucone") if isinstance(o.get("odrzucone"), list) and not zastap else []):
                if isinstance(wpis, dict):
                    m["odrzucone"].setdefault(klucz(wpis), {**wpis, "_zrodlo": zrodlo})
            for wpis in (o.get("obce_zrodla") if isinstance(o.get("obce_zrodla"), list) and not zastap else []):
                if isinstance(wpis, dict) and wpis.get("sciezka"):
                    m["obce_zrodla"].setdefault(str(wpis["sciezka"]), wpis)
    def sila(k: str, wpis: dict) -> tuple:
        # Przy ucinaniu do limitu najpierw procesy z katalogu z dowodem, który przechodzi sprawdzenie, potem reszta;
        # klucz `k` gwarantuje deterministyczną kolejność przy remisach (R1).
        dobre = sum(1 for pole in TROJKA if ok(k, wpis.get(pole)))
        return (0 if k in procesy_k and (dobre or wpis["_zrodla"]) else 1 if k in procesy_k else 2, -dobre, k)

    # Dowód procesu w całym wyniku, ze wszystkich obszarów: źródła (nowe, stare), z których pochodzi przyjęty dowód.
    z_dowodem: dict[str, set] = {}
    for m in scalone.values():
        for k, w in m["procesy"].items():
            z_dowodem.setdefault(k, set()).update(w["_zrodla"])
    obszary = []
    kolejnosc = {o["id"]: n for n, o in enumerate(cpz.OBSZARY_PRZESZUKANIA)}
    for oid, m in sorted(scalone.items(), key=lambda x: (kolejnosc.get(x[0], 99), x[0])):
        procesy = sorted(m["procesy"].items(), key=lambda x: sila(*x))[:MAKS_PROCESOW_OBSZARU]
        # Odrzucenie zostaje tylko wtedy, gdy ten proces nie ma dowodu z drugiego źródła (inna partia), w żadnym obszarze.
        odrzucone = [{k2: v for k2, v in w.items() if k2 != "_zrodlo"} for k, w in sorted(m["odrzucone"].items())
                     if not (z_dowodem.get(k) or set()) - {w["_zrodlo"]}]
        obszary.append({"obszar": oid, "przejrzane_pliki": m["przejrzane_pliki"], "czas_s": m["czas_s"],
                        "procesy": [{k2: v for k2, v in w.items() if k2 != "_zrodla"} for _, w in procesy],
                        "odrzucone": odrzucone[:MAKS_PROCESOW_OBSZARU],
                        "obce_zrodla": [w for _, w in sorted(m["obce_zrodla"].items())][:MAKS_OBCYCH_ZRODEL]})
    return {"contract": cpz.CONTRACT_OBSZAROW, "obszary": obszary[:len(cpz.OBSZARY_PRZESZUKANIA) + 2]}


def meldunek_obszaru(obszar: str, pliki: int) -> str:
    """Meldunek na żywo po obszarze: tylko liczba plików. Test Mirka 13.10.2026: meldunek podawał liczbę procesów
    od agenta (55), a mapa po ocenie dowodów inną (26). Liczba procesów pada raz, w tekście mapy."""
    nazwa = next((x["nazwa"] for x in cpz.OBSZARY_PRZESZUKANIA if x["id"] == obszar), obszar)
    return f"{nazwa}: przejrzane {odmiana(pliki, 'plik', 'pliki', 'plików')}."


def oczysc_dobor(folder: Path, folder_wyniku: Path | None) -> None:
    """Przy pełnej mapie (także pierwszej po aktualizacji do 0.1.31): opis do potwierdzenia, którego dowód nie przechodzi
    już sprawdzenia (plik z sekretami, plik pominięty później, plik usunięty), schodzi z listy do potwierdzenia, a proces
    wraca do serii jako brak. Jeden przebieg na mapę, nie przy każdym wczytaniu doboru."""
    ok = dowod_w_folderze(folder_wyniku, folder)
    if ok is None or not (folder_wyniku / PLIK_DOBORU).exists():
        return
    with _BlokadaDoboru(folder_wyniku):
        dobor = wczytaj_dobor(folder_wyniku)
        zmiana = False
        for pid, r in list(dobor["procesy"].items()):
            if not isinstance(r, dict) or r.get("stan") != "do_potwierdzenia":
                continue
            dowody = [str(v.get("dowod") or "") for v in (r.get("pola") or {}).values() if isinstance(v, dict)]
            if any(not ok(d) for d in dowody):
                dobor["procesy"][pid] = {"stan": "brak", "gdzie": ""}
                dobor["lista"] = [x for x in dobor["lista"] if x != pid]
                dobor["pokazana"] = [x for x in dobor["pokazana"] if x != pid]
                zmiana = True
        if zmiana:
            zapisz_dobor(folder_wyniku, dobor)
