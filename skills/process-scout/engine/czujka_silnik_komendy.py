"""Silnik Czujki firmy, komendy wiersza poleceń (każda komenda `main()` jako osobna funkcja).

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
import czujka_postep as cp  # postęp według Octalysis z opowieścią, kopia źródła AUTOFIRMY
import czujka_przeglad as cpz  # przegląd dużego folderu, konfiguracja asystenta, obszary
from czujka_silnik_podstawy import (
    bez_ogonkow, BRAK_DOSTEPU, CONTRACT, FOLDER_WYNIKU, HERE, procent_pl, TRYB_ROZMOWY_5_PYTAN, wczytaj_katalog,
    wersja_skilla,
)
from czujka_silnik_wspolne import (
    AUTOMAT, KLUCZ_DLA_AGENTOW, KLUCZ_OSTATNICH_OPCJI, KLUCZ_PROPOZYCJI, KLUCZ_PROPOZYCJI_PRZED, liczba_spoza_katalogu,
    _lista, MENU, menu, PLIK_DOBORU, PROPOZYCJE_WYBRANE, wczytaj_stan, zapisz_stan, ZLACZA_APLIKACJI,
)
from czujka_silnik_folder import (
    odcisk_folderu, pominiete_foldery, przejrzyj, wczytaj_przejrzane, ZASADA_POMINIETYCH, zmien_pominiete,
)
from czujka_silnik_krok import dopasuj_narzedzia, odpowiada_wlasciciel
from czujka_silnik_procesy import MAKS_SPOZA_LISTY_NA_EKRANIE
from czujka_silnik_rozmowa import (
    cofnij_wywiad, DOZWOLONA, grafika_karty, karta_do_udostepnienia, KLUCZ_WYWIADU_HISTORIA, KLUCZE_WYWIADU,
    ODPOWIEDZ_O_ZESPOLE, operacja_zlacza, pamiec_z_wywiadem, PLIK_KARTY, popraw_wywiad, procedury_ze_zlaczy,
    pytania_wywiadu, pytanie_o_opinie, PYTANIE_TEMAT_ZESPOLU, scal_wywiad, slady_ze_zlaczy, wczytaj_wywiad,
    ZABLOKOWANA,
)
from czujka_silnik_obszary import (
    kandydaci_obszarow, KLUCZ_PRZEGLADU_PARTIAMI, linia_nowych_w_trakcie, linia_partii, MAKS_PARTII,
    obszary_do_zlecenia, plan_przegladu, PLIK_OBSZAROW, PLIK_OBSZAROW_PRZEBIEGU, PLIK_OBSZAROW_PRZYROSTU, PLIK_PARTII,
    PLIK_STARTU_PRZEGLADU, pytanie_o_zrodlo, wczytaj_partie, wczytaj_start_przegladu, zdanie_startowe_przegladu,
)
from czujka_silnik_wzorce import (
    braki_mapy, gdzie_szukamy_dalej, linia_dla_agentow, linia_konca_przegladu, linia_map_podfolderow, podsumowanie,
    pytanie_o_podfolder, wykryj_podfoldery_firm, zapamietaj_propozycje,
)
from czujka_silnik_mostki import (
    na_koniec, odpowiedz_po_mapie, _podpowiedz_akademia_dla_opcji, podpowiedz_akademia_dla_procesu,
    podpowiedzi_akademia_dla_mapy, tekst_opcji_drugiego_poziomu, _tekst_pytan_r2, tekst_wybranej_opcji,
    wykryj_istniejacych_asystentow_akademia,
)
from czujka_silnik_stan import (
    KAMIEN_PIERWSZA_MAPA, KAMIEN_PIERWSZY_KROK, MAPA_PELNA, moment_zespolowy, odnotuj_pierwszy_krok,
)
from czujka_silnik_raport import karta_mapy_html
from czujka_silnik_html import zapisz
from czujka_silnik_propozycje import (
    cofnij_ostatnia_odpowiedz_kroku, jest_nie_prowadzimy, nie_prowadzimy, odrzuc_propozycje_spoza, oznacz_nie_dotyczy,
    przygotuj_migawke_odpowiedzi, przywroc_proces, pytanie_o_propozycje_spoza, zapamietaj_zdjety,
    zapisz_migawke_odpowiedzi, zatwierdz_propozycje_spoza,
)
from czujka_silnik_mapa import (
    buduj_mape, buduj_mape_z_rozmowy, _folder_bez_zmian, meldunek_obszaru, scal_obszary, _wczytaj_mape_przed,
    zmienione_pliki,
)
from czujka_silnik_seria import seria


def _komenda_mostek_akademia(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `mostek-akademia` (dawny blok `main()`)."""
    folder_ma = Path(args.folder).expanduser().resolve()
    if not folder_ma.is_dir():
        print(json.dumps({"contract": CONTRACT, "status": BRAK_DOSTEPU}, ensure_ascii=False, indent=2))
        return 2
    wynik_ma = Path(args.wynik).expanduser().resolve() if args.wynik else folder_ma / FOLDER_WYNIKU
    stan_ma = wczytaj_stan(wynik_ma)
    pominiete_ma = pominiete_foldery(stan_ma)
    istniejacy_ma = wykryj_istniejacych_asystentow_akademia(
        folder_ma, folder_wyniku=wynik_ma, pominiete=pominiete_ma
    )
    mapa_path_ma = wynik_ma / "mapa.json"
    mapa_ma = json.loads(mapa_path_ma.read_text(encoding="utf-8")) if mapa_path_ma.is_file() else {}
    if args.jezyk != "pl":
        print(json.dumps({
            "contract": CONTRACT, "status": "OK", "aktywny": False, "jezyk": args.jezyk,
            "istniejacy_asystenci": sorted(istniejacy_ma), "podpowiedz": None, "podpowiedzi": [], "tekst": "",
        }, ensure_ascii=False, indent=2))
        return 0
    if args.proces:
        cel_norm = bez_ogonkow(args.proces)
        proc_obj: dict | str = next(
            (p for p in (mapa_ma.get("procesy") or [])
             if p.get("id") == args.proces or bez_ogonkow(str(p.get("nazwa") or "")) == cel_norm),
            args.proces,
        )
        podp = podpowiedz_akademia_dla_procesu(proc_obj, jezyk="pl", istniejacy_asystenci=istniejacy_ma)
        print(json.dumps({
            "contract": CONTRACT, "status": "OK", "aktywny": True, "jezyk": "pl",
            "istniejacy_asystenci": sorted(istniejacy_ma),
            "podpowiedz": podp,
            "podpowiedzi": [podp] if podp else [],
            "tekst": podp["linia"] if podp else "",
        }, ensure_ascii=False, indent=2))
        return 0
    podp_lista = podpowiedzi_akademia_dla_mapy(
        mapa_ma, jezyk="pl", istniejacy_asystenci=istniejacy_ma
    ) if mapa_ma else []
    print(json.dumps({
        "contract": CONTRACT, "status": "OK", "aktywny": True, "jezyk": "pl",
        "istniejacy_asystenci": sorted(istniejacy_ma),
        "podpowiedzi": podp_lista,
        "tekst": "\n".join(p["linia"] for p in podp_lista),
    }, ensure_ascii=False, indent=2))
    return 0


def _komenda_propozycja_spoza(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `propozycja-spoza` (dawny blok `main()`)."""
    folder_ps = Path(args.folder).expanduser().resolve()
    if not folder_ps.is_dir():
        print(json.dumps({"contract": CONTRACT, "status": BRAK_DOSTEPU}, ensure_ascii=False, indent=2))
        return 2
    wynik_ps = Path(args.wynik).expanduser().resolve() if args.wynik else folder_ps / FOLDER_WYNIKU
    katalog_ps = wczytaj_katalog(Path(args.katalog))
    if args.dodaj:
        odp = zatwierdz_propozycje_spoza(folder_ps, wynik_ps, katalog_ps, args.dodaj,
                                         nazwa_wlasna=args.nazwa, wykonawca=args.wykonawca, opis=args.opis)
        print(json.dumps(odp, ensure_ascii=False, indent=2))
        return 0 if odp.get("status") == "DODANO" else 2
    if args.odrzuc:
        odp = odrzuc_propozycje_spoza(wynik_ps, args.odrzuc)
        print(json.dumps(odp, ensure_ascii=False, indent=2))
        return 0 if odp.get("status") == "ODRZUCONO" else 2
    mapa_path = wynik_ps / "mapa.json"
    if not mapa_path.is_file():
        print(json.dumps({"contract": CONTRACT, "status": "BRAK_MAPY", "propozycje": [], "tekst": ""},
                         ensure_ascii=False, indent=2))
        return 2
    mapa_ps = json.loads(mapa_path.read_text(encoding="utf-8"))
    propozycje_ps = list(mapa_ps.get("propozycje_spoza_katalogu") or [])
    print(json.dumps({
        "contract": CONTRACT,
        "status": "OK",
        "propozycje": propozycje_ps,
        "tekst": pytanie_o_propozycje_spoza(propozycje_ps),
    }, ensure_ascii=False, indent=2))
    return 0


def _komenda_podfoldery(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `podfoldery` (dawny blok `main()`)."""
    folder_pf = Path(args.folder).expanduser().resolve()
    if not folder_pf.is_dir():
        print(json.dumps({"contract": CONTRACT, "status": BRAK_DOSTEPU}, ensure_ascii=False, indent=2))
        return 2
    wynik_pf = Path(args.wynik).expanduser().resolve() if args.wynik else folder_pf / FOLDER_WYNIKU
    stan_pf = wczytaj_stan(wynik_pf)
    lista_pf = wykryj_podfoldery_firm(folder_pf, pominiete_foldery(stan_pf))
    mapy_pf = [p for p in lista_pf if p.get("ma_mape")]
    print(json.dumps({
        "contract": CONTRACT, "status": "OK",
        "podfoldery": lista_pf,
        "mapy_podfolderow": mapy_pf,
        "pytanie": pytanie_o_podfolder(lista_pf),
        "linia_powrotu": linia_map_podfolderow(mapy_pf),
    }, ensure_ascii=False, indent=2))
    return 0


def _komenda_wywiad(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `wywiad` (dawny blok `main()`): pytania, poprawa albo cofnięcie ostatniej odpowiedzi."""
    if getattr(args, "cofnij", False) or getattr(args, "popraw", None):
        if getattr(args, "cofnij", False) and getattr(args, "popraw", None):
            print(json.dumps({"contract": CONTRACT, "status": "BLAD", "tekst": "Podaj albo --cofnij, albo --popraw, nie oba."},
                             ensure_ascii=False, indent=2))
            return 2
        if not args.folder:
            print(json.dumps({"contract": CONTRACT, "status": "BLAD", "tekst": "Podaj --folder firmy."},
                             ensure_ascii=False, indent=2))
            return 2
        folder_w = Path(args.folder).expanduser().resolve()
        wynik_w = Path(args.wynik).expanduser().resolve() if args.wynik else folder_w / FOLDER_WYNIKU
        if getattr(args, "cofnij", False):
            odp_w = cofnij_wywiad(wynik_w)
            print(json.dumps({"contract": CONTRACT, **odp_w}, ensure_ascii=False, indent=2))
            return 0 if odp_w["status"] == "COFNIETO" else 2
        data_w = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        odp_w = popraw_wywiad(wynik_w, args.popraw, args.tresc or "", data_w)
        print(json.dumps({"contract": CONTRACT, **odp_w}, ensure_ascii=False, indent=2))
        return 0 if odp_w["status"] == "ZAPISANO" else 2
    jezyk_w = args.jezyk
    zasada_w = ("Up to five short questions in one message; you can skip any of them."
                if jezyk_w == "en"
                else "Najwyżej pięć pytań w jednej wiadomości, każde można pominąć.")
    wyjscie = {"contract": CONTRACT, "jezyk": jezyk_w, "pytania": pytania_wywiadu(jezyk_w),
               "zasada": zasada_w}
    if args.bez_folderu:
        wyjscie["bez_folderu"] = True
        wyjscie["tryb"] = TRYB_ROZMOWY_5_PYTAN
        wyjscie["tekst"] = _tekst_pytan_r2(jezyk_w)
    elif args.folder:
        folder_w = Path(args.folder).expanduser().resolve()
        wynik_w = Path(args.wynik).expanduser().resolve() if args.wynik else folder_w / FOLDER_WYNIKU
        stan_w = wczytaj_stan(wynik_w)
        # Sam spis plików i odczyt instrukcji, bez czytania reszty folderu (limit jednego pliku).
        zrodla_w = przejrzyj(folder_w, wynik_w, maks_plikow=1).zrodla_prawdy if folder_w.is_dir() else []
        wyjscie["zrodla_prawdy"] = [{"nazwa": z["nazwa"], "dowod": z["dowody"][0]} for z in zrodla_w]
        wyjscie["pytanie_o_zrodlo"] = pytanie_o_zrodlo(zrodla_w, stan_w)
        wyjscie["pominiete_foldery"] = pominiete_foldery(stan_w)
        wyjscie["zasada_pominietych"] = ZASADA_POMINIETYCH
    print(json.dumps(wyjscie, ensure_ascii=False, indent=2))
    return 0


def _komenda_zgoda_zrodla(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `zgoda-zrodla` (dawny blok `main()`)."""
    if args.tak == args.nie:
        print(json.dumps({"contract": CONTRACT, "status": "BLAD", "komunikat": "Podaj --tak albo --nie."},
                         ensure_ascii=False, indent=2))
        return 2
    folder_z = Path(args.folder).expanduser().resolve()
    wynik_z = Path(args.wynik).expanduser().resolve() if args.wynik else folder_z / FOLDER_WYNIKU
    # Zgoda dotyczy wyłącznie źródła, które silnik sam wskazał w instrukcjach firmy (pole `pytanie_o_zrodlo`).
    znane_zrodla = {z["nazwa"] for z in przejrzyj(folder_z, wynik_z, maks_plikow=1).zrodla_prawdy
                    if (z.get("narzedzie") or {}).get("dozwolone")} if folder_z.is_dir() else set()
    if args.nazwa not in znane_zrodla:
        print(json.dumps({"contract": CONTRACT, "status": "NIEZNANE_ZRODLO",
                          "komunikat": "Ta nazwa nie jest źródłem z narzędziem wyszukiwania w instrukcjach firmy."},
                         ensure_ascii=False, indent=2))
        return 2
    stan_z = wczytaj_stan(wynik_z)
    stan_z["zrodla_zgody"] = {**(stan_z.get("zrodla_zgody") or {}), args.nazwa[:60]: "tak" if args.tak else "nie"}
    zapisz_stan(wynik_z, stan_z)
    print(json.dumps({"contract": CONTRACT, "status": "ZAPISANO", "nazwa": args.nazwa[:60],
                      "zgoda": "tak" if args.tak else "nie"}, ensure_ascii=False, indent=2))
    return 0


def _komenda_pomin(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `pomin` (dawny blok `main()`)."""
    folder_p = Path(args.folder).expanduser().resolve()
    if not folder_p.is_dir():
        print(json.dumps({"contract": CONTRACT, "status": BRAK_DOSTEPU}, ensure_ascii=False, indent=2))
        return 2
    wynik_p = Path(args.wynik).expanduser().resolve() if args.wynik else folder_p / FOLDER_WYNIKU
    print(json.dumps(zmien_pominiete(folder_p, wynik_p, args.dodaj, args.cofnij), ensure_ascii=False, indent=2))
    return 0


def _komenda_zlacza(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `zlacza` (dawny blok `main()`)."""
    ocena = {o.strip(): operacja_zlacza(o.strip()) for o in _lista(args.operacje)}
    print(json.dumps({"contract": CONTRACT, "dozwolone": [k for k, v in ocena.items() if v == DOZWOLONA],
                      "zablokowane": [k for k, v in ocena.items() if v == ZABLOKOWANA]}, ensure_ascii=False, indent=2))
    return 0 if all(v == DOZWOLONA for v in ocena.values()) else 2


# Karta „Mój rok z AI 2026” (sekcja 7A SKILL.md, decyzja Mirka 01.12.2026): Czujka obiecuje czytać tylko folder
# firmy, a karta liczy historię pracy z agentami AI na tym komputerze. Bez jawnego „tak” na to pytanie komenda niczego
# nie czyta i nie pobiera; zgoda nie jest zapamiętywana, więc pytanie pada przy każdej karcie.
PYTANIE_KARTY_ROKU = "Czy mogę policzyć statystyki Twojej pracy z AI? Liczby zostają u Ciebie."
ODMOWA_KARTY_ROKU = "Dobrze, niczego nie liczę i niczego nie czytam poza folderem firmy."
PLIK_KARTY_ROKU = "rok_z_ai_karta.py"


def _komenda_karta_roku(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `karta-roku`: pytanie o zgodę, a po `--tak` liczenie i zapis karty plikiem karty z tego wydania."""
    if args.tak and args.nie:
        print(json.dumps({"contract": CONTRACT, "status": "BLAD", "komunikat": "Podaj --tak albo --nie, nie oba."},
                         ensure_ascii=False, indent=2))
        return 2
    if args.nie:
        print(json.dumps({"contract": CONTRACT, "status": "ODMOWA", "tekst": f"{ODMOWA_KARTY_ROKU}\n\n{menu()}"},
                         ensure_ascii=False, indent=2))
        return 0
    if not args.tak:
        print(json.dumps({"contract": CONTRACT, "status": "PYTANIE_O_ZGODE", "tekst": PYTANIE_KARTY_ROKU},
                         ensure_ascii=False, indent=2))
        return 0
    if not args.podglad and not args.folder:
        print(json.dumps({"contract": CONTRACT, "status": "BLAD", "komunikat": "Podaj --folder albo --podglad."},
                         ensure_ascii=False, indent=2))
        return 2
    import importlib.util
    import sys

    sciezka = HERE / PLIK_KARTY_ROKU
    spec = importlib.util.spec_from_file_location("rok_z_ai_karta", sciezka) if sciezka.is_file() else None
    if spec is None or spec.loader is None:
        print("BŁĄD: W tej wersji Czujki brakuje pliku karty roku. Zaktualizuj Czujkę.", file=sys.stderr)
        return 2
    # Karta ląduje w folderze wyniku Czujki (`czujka/karty-roku/`), bo poza `czujka/` Czujka niczego nie zapisuje.
    argv = ["--podglad"] if args.podglad else ["--folder", str(Path(args.folder).expanduser() / FOLDER_WYNIKU)]
    wyglad = args.wyglad.upper() if args.wyglad else None
    for flaga, wartosc in (("--typ", args.typ), ("--wyglad", wyglad), ("--forma", args.forma)):
        if wartosc:
            argv += [flaga, wartosc]
    try:
        karta = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(karta)
        if args.typ and args.typ not in karta.TYPES:
            print(f"BŁĄD: Nie znam typu {args.typ}. Wybierz jeden z typów z podglądu.", file=sys.stderr)
            return 2
        if wyglad and wyglad not in karta.LOOKS:
            print("BŁĄD: Wygląd karty to A, B albo C.", file=sys.stderr)
            return 2
        return karta.main(argv)
    except (Exception, SystemExit):  # błąd pliku karty albo argumentów: jedna linia dla człowieka, nie zrzut Pythona
        print("BŁĄD: Nie udało się zrobić karty roku.", file=sys.stderr)
        return 2


def _komenda_grywalizacja(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `grywalizacja` (dawny blok `main()`)."""
    if args.wylacz == args.wlacz:
        print(json.dumps({"contract": CONTRACT, "status": "BLAD", "komunikat": "Podaj --wylacz albo --wlacz."},
                         ensure_ascii=False, indent=2))
        return 2
    folder = Path(args.folder).expanduser().resolve()
    folder_wyniku = Path(args.wynik).expanduser().resolve() if args.wynik else folder / FOLDER_WYNIKU
    print(json.dumps({"contract": CONTRACT, **cp.ustaw(folder_wyniku, args.wlacz)}, ensure_ascii=False, indent=2))
    return 0


def _komenda_pytania(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `pytania` (dawny blok `main()`)."""
    if args.wylacz == args.wlacz:
        print(json.dumps({"contract": CONTRACT, "status": "BLAD", "komunikat": "Podaj --wylacz albo --wlacz."},
                         ensure_ascii=False, indent=2))
        return 2
    folder = Path(args.folder).expanduser().resolve()
    folder_wyniku = Path(args.wynik).expanduser().resolve() if args.wynik else folder / FOLDER_WYNIKU
    stan = wczytaj_stan(folder_wyniku)
    stan["pytania_o_opinie"] = "wylaczone" if args.wylacz else "wlaczone"
    zapisz_stan(folder_wyniku, stan)
    komunikat = ("Nie będę już pytać o opinię. Komenda „opinia” działa dalej." if args.wylacz
                 else "Włączone. Zapytam o opinię najwyżej raz w każdym z czterech momentów.")
    print(json.dumps({"contract": CONTRACT, "status": "ZAPISANO", "pytania_o_opinie": stan["pytania_o_opinie"],
                      "komunikat": komunikat}, ensure_ascii=False, indent=2))
    return 0


def _komenda_podpowiedzi(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `podpowiedzi` (dawny blok `main()`)."""
    if args.wylacz == args.wlacz:
        print(json.dumps({"contract": CONTRACT, "status": "BLAD", "komunikat": "Podaj --wylacz albo --wlacz."},
                         ensure_ascii=False, indent=2))
        return 2
    folder = Path(args.folder).expanduser().resolve()
    folder_wyniku = Path(args.wynik).expanduser().resolve() if args.wynik else folder / FOLDER_WYNIKU
    stan = wczytaj_stan(folder_wyniku)
    stan["podpowiedzi_o_zespole"] = "wylaczone" if args.wylacz else "wlaczone"
    zapisz_stan(folder_wyniku, stan)
    print(json.dumps({"contract": CONTRACT, "status": "ZAPISANO", "podpowiedzi_o_zespole": stan["podpowiedzi_o_zespole"]},
                     ensure_ascii=False, indent=2))
    return 0


def _komendy_krok_odpowiedz_zespol(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Komenda `krok`, `odpowiedz`, `zespol` (dawny blok `main()`)."""
    folder = Path(args.folder).expanduser().resolve()
    folder_wyniku = Path(args.wynik).expanduser().resolve() if args.wynik else folder / FOLDER_WYNIKU
    data = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if args.komenda == "zespol":
        # Właściciel sam pyta o zespół: zawsze droga kontaktu, a pytanie o potrzeby zespołu najwyżej
        # raz. Bez folderu wyniku nie da się zapamiętać pytania, więc go nie ma (fail closed).
        pytanie = None
        if folder_wyniku.is_dir():
            pytanie, nowy = pytanie_o_opinie(wczytaj_stan(folder_wyniku), data, PYTANIE_TEMAT_ZESPOLU)
            if pytanie:
                zapisz_stan(folder_wyniku, nowy)
        print(json.dumps({"contract": CONTRACT, "odpowiedz": ODPOWIEDZ_O_ZESPOLE, "pytanie_o_opinie": pytanie},
                         ensure_ascii=False, indent=2))
        return 0
    if args.komenda == "krok":
        try:
            mapa = json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
            kroki = mapa["nastepny_krok"]["kroki"]
        except (OSError, ValueError, KeyError, TypeError):
            mapa, kroki = {}, []
        # Mapa z poprzedniej wersji Czujki ma kroki pisane starym językiem: po aktualizacji pierwsze
        # uruchomienie odświeża mapę (SKILL.md, sekcja 0), zanim cokolwiek pokaże.
        stara_wersja = bool(mapa) and mapa.get("wersja_skilla") != wersja_skilla()
        # Opcja 3 nigdy nie zostaje bez opcji (test Mirka 13.10.2026): przy mapie z innej wersji opcje liczy się
        # z tej mapy, a pole `odswiez_mape` mówi, że po wyborze trzeba ją odświeżyć.
        if stara_wersja and not (args.opcje or args.opcja is not None):
            print(json.dumps({"contract": CONTRACT, "odswiez_mape": True, "linia": "", "kroki": [],
                              "odpowiedz_po_mapie": None, "pytanie_o_opinie": None,
                              "powod": "mapa z innej wersji Czujki"}, ensure_ascii=False, indent=2))
            return 0
        pamiec_k = nk.wczytaj_pamiec(folder_wyniku)
        odpowiedziane = {w["id"] for w in pamiec_k if w["status"] != nk.CZEKA}
        # Wpis „czeka” obok odpowiedzi na tę samą część (plik pamięci z 0.1.20) nie przywraca kroku.
        czekajace = nk.czekajace_kroki(pamiec_k)
        kroki = [x for x in kroki if x["id"] not in odpowiedziane or x["id"] in czekajace]
        # Mapa zapisana przez 0.1.17 może mieć krok „wiadomość do osoby z zespołu”, gdzie osobą jest odpowiedź
        # właściciela o sobie (zgłoszenie z 16.10.2026); taki krok nie wraca także przed odświeżeniem mapy.
        kroki = [x for x in kroki if not (x.get("typ") == nk.OSOBA and odpowiada_wlasciciel(x.get("osoba", "")))]
        # Od 0.1.7 menu na początku rozmowy jest blokiem wyboru, więc bez pytania o opinię pod nim
        # (uwaga Mirka 12.10.2026); pytanie przychodzi w polu `na_koniec` po wybranej opcji.
        pytanie = None
        linia = nk.linia_startowa(kroki)
        linia = cp.linia_na_start(folder_wyniku, linia, datetime.strptime(data, "%Y-%m-%d").date())
        uklad = None
        if mapa.get("pokrycie"):
            try:
                katalog = wczytaj_katalog(Path(args.katalog))
            except (OSError, ValueError):
                katalog = {}
            wywiad = wczytaj_wywiad(folder_wyniku)
            opcje = gdzie_szukamy_dalej(mapa, katalog, wywiad, kroki,
                                        do_podlaczenia=[z for z in mapa.get("zlacza_do_podlaczenia") or []
                                                        if z in ZLACZA_APLIKACJI],
                                        pokazane=wczytaj_stan(folder_wyniku).get(KLUCZ_PROPOZYCJI))
            uklad = odpowiedz_po_mapie({**mapa, "_stan": wczytaj_stan(folder_wyniku)}, opcje)
        # Kamień pierwszego kroku przypominamy na początku każdej rozmowy, bo pomocnik dostępu sam
        # pamięta zgłoszone i drugi raz nic nie wysyła; tak nie ginie, gdy zgłoszenie wcześniej przepadło.
        kamien = KAMIEN_PIERWSZY_KROK if wczytaj_stan(folder_wyniku).get("pierwszy_krok") else None
        if args.opcje or args.opcja is not None:
            opcje_k = (uklad or {}).get("opcje") or []
            stan_k = wczytaj_stan(folder_wyniku)
            if args.opcja is None:
                wyjscie = {"status": "OK", "tekst": tekst_opcji_drugiego_poziomu(opcje_k) if opcje_k else menu(mapa, stan_k)}
                pokazane = opcje_k
                if not braki_mapy(mapa.get("procesy") or []) and mapa.get("pokrycie"):
                    # Pełna mapa z opisanym procesem, który ma wzorzec: zamiast samego menu propozycja automatu.
                    pokazane = opcje_k if any(o.get("rodzaj") == AUTOMAT for o in opcje_k) else []
                    wyjscie["tekst"] = MAPA_PELNA + "\n\n" + (tekst_opcji_drugiego_poziomu(opcje_k) if pokazane else menu(mapa, stan_k))
                # Pokazane propozycje i dokładna lista z numerami zostają w stanie Czujki: kolejna opcja 3 rotuje
                # automaty i pytania, a wybór numeru trafia w to, co właściciel widział.
                if pokazane and folder_wyniku.is_dir():
                    stan_k[KLUCZ_PROPOZYCJI_PRZED] = {k: list(v) for k, v in (stan_k.get(KLUCZ_PROPOZYCJI) or {}).items()
                                                      if isinstance(v, list)}
                    stan_k[KLUCZ_PROPOZYCJI] = zapamietaj_propozycje(stan_k.get(KLUCZ_PROPOZYCJI), pokazane)
                    stan_k[KLUCZ_OSTATNICH_OPCJI] = pokazane
                    zapisz_stan(folder_wyniku, stan_k)
            else:
                wybrana = next((o for o in stan_k.get(KLUCZ_OSTATNICH_OPCJI) or [] if o.get("numer") == args.opcja),
                               None) or next((o for o in opcje_k if o.get("numer") == args.opcja), None)
                if wybrana and wybrana.get("rodzaj") == AUTOMAT and folder_wyniku.is_dir():
                    propozycje = stan_k.setdefault(KLUCZ_PROPOZYCJI, {})
                    propozycje[PROPOZYCJE_WYBRANE] = [*(propozycje.get(PROPOZYCJE_WYBRANE) or []), wybrana.get("wzorzec")]
                    zapisz_stan(folder_wyniku, stan_k)
                krok_w = next((x for x in kroki if wybrana and x["id"] == wybrana.get("id")), None)
                mapa_z_stanem = {**mapa, "_stan": stan_k}
                podp_ak_w = _podpowiedz_akademia_dla_opcji(wybrana, krok_w, mapa_z_stanem) if wybrana else None
                wyjscie = ({"status": "OK", "tekst": tekst_wybranej_opcji(wybrana, krok_w, mapa_z_stanem), "rodzaj": wybrana["rodzaj"],
                            "id": wybrana.get("id"), "typ": (krok_w or {}).get("typ"),
                            **({"podpowiedz_akademia": podp_ak_w} if podp_ak_w else {})} if wybrana
                           else {"status": "BRAK_OPCJI", "tekst": tekst_opcji_drugiego_poziomu(opcje_k)})
                # Krok z kilkoma częściami (szkic, wiadomość do osoby): klucz każdej części do `odpowiedz --pole`
                # i jej nazwa po ludzku (zgłoszenie z 19.10.2026: klucze trzeba było szukać w kodzie).
                pola_k = [w for w in nk.czekajace_wpisy(pamiec_k) if krok_w and w["id"] == krok_w["id"]]
                if len({w["pole"] for w in pola_k}) > 1:
                    wyjscie["pola"] = nk.opis_pol(pola_k)
                # Moment zespołowy (kandydat 0.1.35): ostatnia linia pod gotową wiadomością do osoby z zespołu.
                # Mapa z innej wersji: skill najpierw ją odświeża i tekstu nie pokazuje, więc moment nie jest zużywany.
                if wybrana and folder_wyniku.is_dir() and not stara_wersja:
                    zdanie_z, stan_z = moment_zespolowy(wczytaj_stan(folder_wyniku), data, krok_w)
                    if zdanie_z:
                        wyjscie["tekst"] = f"{wyjscie['tekst']}\n\n{zdanie_z['tekst']}\n{zdanie_z['wylaczenie']}"
                        wyjscie["zdanie_o_zespole"] = zdanie_z
                        zapisz_stan(folder_wyniku, stan_z)
            print(json.dumps({"contract": CONTRACT, **wyjscie, "odswiez_mape": stara_wersja,
                              "kamien_do_zgloszenia": kamien}, ensure_ascii=False, indent=2))
            return 0
        if args.krotko:
            print(json.dumps({"contract": CONTRACT, "status": "OK", "tekst": menu(mapa, wczytaj_stan(folder_wyniku)), "odswiez_mape": False,
                              "kamien_do_zgloszenia": kamien}, ensure_ascii=False, indent=2))
            return 0
        print(json.dumps({"contract": CONTRACT, "odswiez_mape": False, "linia": linia, "kroki": kroki,
                          "odpowiedz_po_mapie": uklad, "pytanie_o_opinie": pytanie,
                          "kamien_do_zgloszenia": kamien}, ensure_ascii=False, indent=2))
        return 0
    if args.opcja is not None and args.id is None:
        try:
            mapa_o = json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            mapa_o = {}
        # Najpierw lista, którą właściciel widział przy opcji 3 (rotacja zmienia kolejność), potem lista z mapy.
        ostatnie = wczytaj_stan(folder_wyniku).get(KLUCZ_OSTATNICH_OPCJI) or []
        args.id = next((o.get("id") for o in ostatnie or mapa_o.get("gdzie_szukamy_dalej") or []
                        if o.get("numer") == args.opcja), None)
    cofnij = bool(getattr(args, "cofnij", False))
    nie_dotyczy = bool(getattr(args, "nie_dotyczy", False))
    migawka_odp = None
    if cofnij:
        if any((args.przywroc, args.tak, args.nie, nie_dotyczy, args.tresc is not None,
                args.proces is not None, args.id is not None, args.opcja is not None)):
            wynik = {"status": "BLAD", "komunikat": "Opcji --cofnij nie łącz z innymi odpowiedziami."}
        else:
            try:
                wynik = cofnij_ostatnia_odpowiedz_kroku(folder_wyniku, wczytaj_katalog(Path(args.katalog)), data)
            except (OSError, ValueError):
                wynik = {"status": "BLAD", "komunikat": "Nie da się wczytać listy procesów Czujki."}
    elif args.przywroc:
        try:
            wynik = przywroc_proces(folder_wyniku, wczytaj_katalog(Path(args.katalog)), args.proces, data)
        except (OSError, ValueError):
            wynik = {"status": "BLAD", "komunikat": "Nie da się wczytać listy procesów Czujki."}
    elif nie_dotyczy:
        if args.tak or args.tresc is not None:
            wynik = {"status": "BLAD", "komunikat": "Podaj tylko jedną odpowiedź: --nie-dotyczy bez --tak i --tresc."}
        else:
            nazwa_nd = args.proces
            if not nazwa_nd and args.id:
                nazwa_nd = next((w["proces"] for w in nk.wczytaj_pamiec(folder_wyniku) if w.get("id") == args.id), None)
            if not nazwa_nd and args.id:
                try:
                    mapa_nd = json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
                    nazwa_nd = next((k.get("proces") for k in (mapa_nd.get("nastepny_krok") or {}).get("kroki") or []
                                     if k.get("id") == args.id), None)
                except (OSError, ValueError, TypeError):
                    nazwa_nd = None
            if nazwa_nd:
                migawka_odp = przygotuj_migawke_odpowiedzi(folder_wyniku, nazwa_nd, id_kroku=args.id,
                                                           sciezka_katalogu=Path(args.katalog))
                wynik = oznacz_nie_dotyczy(folder_wyniku, nazwa_nd, Path(args.katalog), data)
                if wynik["status"] == "ZAPISANO":
                    migawka_odp["proces"] = wynik["proces"]
            else:
                wynik = {"status": "BRAK_PROCESU", "komunikat": "Podaj nazwę procesu albo numer kroku z mapy."}
    elif args.proces is not None and args.id is None:
        migawka_odp = przygotuj_migawke_odpowiedzi(folder_wyniku, args.proces, sciezka_katalogu=Path(args.katalog))
        wynik = nie_prowadzimy(folder_wyniku, args.proces, Path(args.katalog), data,
                               tylko_nie=args.nie and not args.tak and args.tresc is None)
        if wynik["status"] == "ZAPISANO":
            migawka_odp["proces"] = wynik["proces"]
    elif args.id is not None and args.proces is None:
        nazwa_k = next((w["proces"] for w in nk.czekajace_wpisy(nk.wczytaj_pamiec(folder_wyniku)) if w["id"] == args.id), None)
        if nazwa_k:
            migawka_odp = przygotuj_migawke_odpowiedzi(folder_wyniku, nazwa_k, id_kroku=args.id)
        wynik = nk.odpowiedz(folder_wyniku, args.id, tak=args.tak, nie=args.nie, tresc=args.tresc, pole=args.pole)
        if wynik["status"] == "ZAPISANO" and args.nie:
            zdjety = next((w["proces"] for w in nk.wczytaj_pamiec(folder_wyniku)
                           if w["id"] == args.id and jest_nie_prowadzimy(w)), None)
            if zdjety:
                zapamietaj_zdjety(folder_wyniku, zdjety)
    else:
        wynik = {"status": "BLAD", "komunikat": "Podaj identyfikator kroku albo nazwę procesu."}
    if wynik["status"] == "ZAPISANO" and migawka_odp and folder_wyniku.is_dir():
        zapisz_migawke_odpowiedzi(folder_wyniku, migawka_odp)
    kamien = koniec = None
    if wynik["status"] == "ZAPISANO" and folder_wyniku.is_dir():
        nowy, stan = odnotuj_pierwszy_krok(wczytaj_stan(folder_wyniku), data)
        kamien = KAMIEN_PIERWSZY_KROK if nowy else None
        try:
            mapa = json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            mapa = {}
        # Z `--krotko` zdanie o zespole albo pytanie o opinię przychodzi w tekście odświeżonej mapy (`--po-opcji`),
        # nad menu, więc tu go nie liczymy, żeby nie przepadło.
        if mapa.get("pokrycie") and not args.krotko:
            koniec, stan = na_koniec(stan, int(mapa["pokrycie"].get("znane") or 0), data,
                                     ((mapa.get("nastepny_krok") or {}).get("kroki") or [None])[0],
                                     mapa=mapa)
        zapisz_stan(folder_wyniku, stan)
    if args.krotko:
        krotki = {"contract": CONTRACT, "status": wynik["status"], "tekst": wynik.get("komunikat", ""),
                  "kamien_do_zgloszenia": kamien}
        if wynik.get("pola"):
            krotki["pola"] = wynik["pola"]
        if wynik.get("odswiez_mape"):
            krotki["odswiez_mape"] = True
        if wynik.get("procent") is not None:
            krotki["procent"] = wynik["procent"]
        if wynik.get("wszystkie") is not None:
            krotki["wszystkie"] = wynik["wszystkie"]
        print(json.dumps(krotki, ensure_ascii=False, indent=2))
    else:
        print(json.dumps({"contract": CONTRACT, **wynik, "kamien_do_zgloszenia": kamien, "na_koniec": koniec},
                         ensure_ascii=False, indent=2))
    return 0 if wynik["status"] in ("ZAPISANO", "PRZYWROCONO", "COFNIETO") else 2


def _komenda_karta(args: argparse.Namespace, parser: argparse.ArgumentParser, katalog: dict) -> int:
    """Komenda `karta` (dawny blok `main()`)."""
    folder_ka = Path(args.folder).expanduser().resolve()
    wynik_ka = Path(args.wynik).expanduser().resolve() if args.wynik else folder_ka / FOLDER_WYNIKU
    try:
        mapa_ka = json.loads((wynik_ka / "mapa.json").read_text(encoding="utf-8"))
        _ = mapa_ka["pokrycie"]
    except (OSError, ValueError, KeyError):
        print(json.dumps({"contract": CONTRACT, "status": "BRAK_MAPY", "tekst": MENU}, ensure_ascii=False, indent=2))
        return 2
    karta_doc = karta_mapy_html(mapa_ka, katalog, grafika_karty(mapa_ka["pokrycie"]["procent"]))
    wynik_ka.mkdir(parents=True, exist_ok=True)
    (wynik_ka / PLIK_KARTY).write_text(karta_doc, encoding="utf-8")
    dane_ka = karta_do_udostepnienia(mapa_ka, wynik_ka)
    tekst_ka = "\n\n".join([
        f"Zanonimizowana karta mapy gotowa w pliku: {dane_ka['sciezka']}",
        dane_ka["zdanie_do_skopiowania"],
        dane_ka["uwaga_prywatnosci"],
    ])
    print(json.dumps({"contract": CONTRACT, "status": "OK", **dane_ka, "tekst": tekst_ka}, ensure_ascii=False, indent=2))
    return 0


def _komenda_seria(args: argparse.Namespace, parser: argparse.ArgumentParser, katalog: dict) -> int:
    """Komenda `seria` (dawny blok `main()`)."""
    folder_se = Path(args.folder).expanduser().resolve()
    wynik_se = Path(args.wynik).expanduser().resolve() if args.wynik else folder_se / FOLDER_WYNIKU
    wynik = seria(wynik_se, katalog, robimy=args.robimy,
                  czesci={"kto": args.kto, "jak": args.jak, "gotowe": args.gotowe},
                  nie=args.nie or getattr(args, "nie_dotyczy", False), ktos_inny=args.ktos_inny, osoba=args.osoba,
                  pomin=args.pomin, proces=args.proces,
                  sciezka_katalogu=Path(args.katalog), folder=folder_se, potwierdzam=args.potwierdzam,
                  popraw=args.popraw, dobor_koniec=args.dobor_koniec, rzadko=args.rzadko, zdanie=args.zdanie,
                  nie_rzadko=args.nie_rzadko, cofnij_rzadki=args.cofnij_rzadki, planowany=args.planowany,
                  przywroc=args.przywroc, cofnij=args.cofnij)
    print(json.dumps({"contract": CONTRACT, **wynik}, ensure_ascii=False, indent=2))
    return 0 if wynik["status"] in ("PYTANIE", "ZAPISANO", "KONIEC", "DOBOR", "POTWIERDZENIE",
                                    "RZADKO_DO_POTWIERDZENIA", "PRZYWROCONO", "COFNIETO") else 2


def _komenda_obszary(args: argparse.Namespace, parser: argparse.ArgumentParser, katalog: dict) -> int:
    """Komenda `obszary` (dawny blok `main()`)."""
    zlecenie = obszary_do_zlecenia(katalog)
    if args.folder:
        folder_o = Path(args.folder).expanduser()
        if not folder_o.is_dir():
            print(json.dumps({"contract": CONTRACT, "status": BRAK_DOSTEPU}, ensure_ascii=False, indent=2))
            return 2
        folder_o = folder_o.resolve()
        wynik_o = Path(args.wynik).expanduser().resolve() if args.wynik else folder_o / FOLDER_WYNIKU
        plan_o = plan_przegladu(folder_o, wynik_o, zapisz_start=(wynik_o / "mapa.json").is_file())
        zlecenie["przeglad"] = plan_o
        zlecenie["zdanie_startowe"] = zdanie_startowe_przegladu(plan_o)
        if (wynik_o / "mapa.json").is_file():
            # Początek „Szukaj dalej”: pokrycie sprzed przeglądu do linii końca i pusty plik wyników tej partii.
            try:
                mapa_o = json.loads((wynik_o / "mapa.json").read_text(encoding="utf-8"))
                procent_o, wersja_o = mapa_o["pokrycie"]["procent"], mapa_o.get("wersja_skilla")
            except (OSError, ValueError, KeyError, TypeError):
                procent_o = wersja_o = None
            stan_o = wczytaj_stan(wynik_o)
            stan_o[KLUCZ_PRZEGLADU_PARTIAMI] = {"procent_przed": procent_o, "partie": 0,
                                                "przejrzane_przed": plan_o["przejrzane_lacznie"],
                                                "wersja_przed": wersja_o}
            zapisz_stan(wynik_o, stan_o)
            (wynik_o / PLIK_OBSZAROW_PRZEBIEGU).unlink(missing_ok=True)
            (wynik_o / PLIK_PARTII).unlink(missing_ok=True)
            # Nowe „Szukaj dalej” to nowa mapa: dobór braków przed serią rusza dla niej od nowa (0.1.25).
            (wynik_o / PLIK_DOBORU).unlink(missing_ok=True)
    print(json.dumps(zlecenie, ensure_ascii=False, indent=2))
    return 0


def _komenda_meldunek(args: argparse.Namespace, parser: argparse.ArgumentParser, katalog: dict) -> int:
    """Komenda `meldunek` (dawny blok `main()`)."""
    print(json.dumps({"contract": CONTRACT, "linia": meldunek_obszaru(args.obszar, args.pliki)},
                     ensure_ascii=False, indent=2))
    return 0


def _komenda_zmienione(args: argparse.Namespace, parser: argparse.ArgumentParser, katalog: dict) -> int:
    """Komenda `zmienione` (dawny blok `main()`)."""
    folder_z = Path(args.folder).expanduser().resolve()
    wynik_z = Path(args.wynik).expanduser().resolve() if args.wynik else folder_z / FOLDER_WYNIKU
    # Każde odświeżenie zaczyna pusty plik przyrostu, bo `obszar-zapisz` dokłada do niego obszary.
    (wynik_z / PLIK_OBSZAROW_PRZYROSTU).unlink(missing_ok=True)
    print(json.dumps(zmienione_pliki(folder_z, wynik_z), ensure_ascii=False, indent=2))
    return 0


def _komenda_kandydaci(args: argparse.Namespace, parser: argparse.ArgumentParser, katalog: dict) -> int:
    """Komenda `kandydaci` (dawny blok `main()`)."""
    folder_k = Path(args.folder).expanduser()
    if not folder_k.is_dir():
        print(json.dumps({"contract": CONTRACT, "status": BRAK_DOSTEPU}, ensure_ascii=False, indent=2))
        return 2
    wynik_k = Path(args.wynik).expanduser().resolve() if args.wynik else folder_k.resolve() / FOLDER_WYNIKU
    stan_k = wczytaj_stan(wynik_k)
    print(json.dumps(kandydaci_obszarow(folder_k.resolve(), katalog, args.limit_plikow, args.limit_sekund, stan_k,
                                        wynik_k),
                     ensure_ascii=False, indent=2))
    return 0


def _komenda_narzedzia(args: argparse.Namespace, parser: argparse.ArgumentParser, katalog: dict) -> int:
    """Komenda `narzedzia` (dawny blok `main()`)."""
    rodzaje = {r["id"]: r for r in katalog["rodzaje_narzedzi"]}
    lista = [{"nazwa": x["nazwa"], "rodzaj": rodzaje[x["rodzaj"]]["nazwa"], "warstwa": rodzaje[x["rodzaj"]]["warstwa"]}
             for x in katalog["narzedzia"]]
    print(json.dumps({"contract": CONTRACT, "narzedzia": lista}, ensure_ascii=False, indent=2))
    return 0


def _komenda_mapa(args: argparse.Namespace, parser: argparse.ArgumentParser, katalog: dict) -> int:
    """Komenda `mapa` (dawny koniec `main()`): mapa z folderu albo z 5 pytań rozmowy."""
    if args.bez_folderu:
        # Ścieżka R2: mapa wyłącznie z 5 pytań rozmowy startowej, bez otwierania żadnego pliku firmy.
        data = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        nowe = {k: v for k, v in (("branza", args.branza), ("narzedzia", args.narzedzia or None),
                                  ("kto_co_robi", args.kto_co_robi), ("co_boli", args.co_boli),
                                  ("dokumenty", args.dokumenty)) if v is not None}
        wywiad, odrzucone = scal_wywiad({}, nowe, data)
        mapa_r2 = buduj_mape_z_rozmowy(
            katalog,
            wywiad,
            jezyk=args.jezyk,
            odrzucone_odpowiedzi=odrzucone,
            zlacza_dostepne=_lista(args.zlacza),
        )
        if args.krotko:
            print(json.dumps({
                "contract": CONTRACT,
                "status": mapa_r2["status"],
                "tryb_mapy": TRYB_ROZMOWY_5_PYTAN,
                "bez_folderu": True,
                "jezyk": args.jezyk,
                "przejrzane_pliki": 0,
                "tekst": mapa_r2["odpowiedz_po_mapie"]["tekst"],
                "kamien_do_zgloszenia": KAMIEN_PIERWSZA_MAPA,
                "odrzucone_odpowiedzi": (mapa_r2.get("rozmowa_startowa") or {}).get("odrzucone_odpowiedzi") or [],
            }, ensure_ascii=False, indent=2))
            return 0
        print(json.dumps(mapa_r2, ensure_ascii=False, indent=2))
        return 0

    if not args.folder:
        print(json.dumps({"contract": CONTRACT, "status": BRAK_DOSTEPU,
                          "komunikat": "Nie podano folderu firmy. Wskaż --folder albo użyj --bez-folderu dla trybu 5 pytań."},
                         ensure_ascii=False, indent=2))
        return 2
    folder = Path(args.folder).expanduser()
    if not folder.is_dir() or not os.access(folder, os.R_OK | os.X_OK):
        print(json.dumps({"contract": CONTRACT, "status": BRAK_DOSTEPU,
                          "komunikat": "Nie mam odczytu tego folderu. Wskaż folder firmy, który mogę przejrzeć."},
                         ensure_ascii=False, indent=2))
        return 2
    folder = folder.resolve()
    folder_wyniku = Path(args.wynik).expanduser().resolve() if args.wynik else folder / FOLDER_WYNIKU
    data = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    nowe = {k: v for k, v in (("branza", args.branza), ("narzedzia", args.narzedzia or None),
                              ("kto_co_robi", args.kto_co_robi), ("co_boli", args.co_boli),
                              ("dokumenty", args.dokumenty)) if v is not None}
    stary_wywiad = wczytaj_wywiad(folder_wyniku)
    wywiad, odrzucone = scal_wywiad(stary_wywiad, nowe, data)
    stan = wczytaj_stan(folder_wyniku)
    zmienione_w = [k for k in KLUCZE_WYWIADU if wywiad.get(k) != stary_wywiad.get(k)]
    if zmienione_w:
        stan[KLUCZ_WYWIADU_HISTORIA] = {"wywiad_przed": dict(stary_wywiad), "zmienione": zmienione_w}
    decyzje_zlaczy = dict(stan.get("zlacza") or {})
    for nazwy, decyzja in ((args.zlacze_zgoda, "zgoda"), (args.zlacze_odmowa, "odmowa")):
        znane_zl, _ = dopasuj_narzedzia(katalog, _lista(nazwy))
        for n in znane_zl:
            decyzje_zlaczy[n["nazwa"]] = {"decyzja": decyzja, "data": data}
    # Odmowa eksportu dla procesu bez znanego programu (`klucz_odmowy` opcji, „eksport:ID_PROCESU”): Czujka
    # nie wraca z tą propozycją.
    for klucz in _lista(args.zlacze_odmowa):
        if re.fullmatch(r"eksport:[a-z0-9_]{2,40}", klucz):
            decyzje_zlaczy[klucz] = {"decyzja": "odmowa", "data": data}
    stan["zlacza"] = decyzje_zlaczy
    zgody = {k for k, v in decyzje_zlaczy.items() if v.get("decyzja") == "zgoda"}
    nowe_slady, pominiete_slady = slady_ze_zlaczy(katalog, [s for s in re.split(r"[;\n]", args.slady_zlacza) if s.strip()], zgody)
    slady = {k: list(v) for k, v in (stan.get("slady_zlaczy") or {}).items() if isinstance(v, list)}
    for pid, zl in nowe_slady.items():
        slady[pid] = sorted(set(slady.get(pid, [])) | set(zl))
    # Odmowa zgody usuwa ślady tego złącza z mapy.
    slady = {pid: [z for z in zl if z in zgody] for pid, zl in slady.items()}
    stan["slady_zlaczy"] = {pid: zl for pid, zl in slady.items() if zl}
    # Odpowiedź na opcję bez identyfikatora (złącze, dokument, inne miejsce pracy) liczy się jako pierwszy
    # krok tylko przy mapie, która już istniała; rozmowa startowa pierwszej mapy nie jest krokiem.
    kamien = None
    bylo_mapy = (folder_wyniku / "mapa.json").is_file()
    odpowiedz_na_opcje = args.po_opcji or bool(args.zlacze_zgoda or args.zlacze_odmowa or args.slady_zlacza.strip())
    if odpowiedz_na_opcje and not args.bez_zapisu and (folder_wyniku / "mapa.json").is_file():
        nowy, stan = odnotuj_pierwszy_krok(stan, data)
        kamien = KAMIEN_PIERWSZY_KROK if nowy else None
    nowe_procedury = procedury_ze_zlaczy(katalog, [s for s in re.split(r"[;\n]", args.slady_zlacza) if s.strip()], zgody)
    procedury = {k: list(v) for k, v in (stan.get("procedury_zlaczy") or {}).items() if isinstance(v, list)}
    for pid, zl in nowe_procedury.items():
        procedury[pid] = sorted(set(procedury.get(pid, [])) | set(zl))
    stan["procedury_zlaczy"] = {pid: [z for z in zl if z in zgody] for pid, zl in procedury.items() if any(z in zgody for z in zl)}
    # Wyniki przeszukania po obszarach: nowy plik z tego przebiegu albo zapamiętany z poprzedniego.
    # Silnik sprawdza dowody przy każdej mapie, więc dowód, który zniknął z folderu, wypada.
    obszary = cpz.wczytaj_obszary(Path(args.obszary).expanduser()) if args.obszary else cpz.wczytaj_obszary(
        folder_wyniku / PLIK_OBSZAROW)
    # Pliki partii od `kandydaci`: mapa partii czyta dokładnie je; każda inna mapa tylko zużywa stary plik.
    partia_pliki = wczytaj_partie(folder_wyniku, zuzyj=not args.bez_zapisu)
    if not args.partia:
        partia_pliki = None
    if args.obszary:
        # Kolejna partia, kolejne „Szukaj dalej” i odświeżenie przyrostowe dokładają wyniki do zapamiętanych, nie kasują
        # ich (0.1.21). Do 0.1.21 przyrost szedł przez doklejanie listy obszarów, a mapa czyta najwyżej osiem obszarów,
        # więc po trzecim odświeżeniu wynik pełnego śledztwa wypadał (zgłoszenie TASK#wf-24aed8f5b826, 0.1.22).
        # R1 (stabilna liczba): gdy żaden plik w folderze nie uległ zmianie od pełnej mapy, kolejne „Szukaj dalej”
        # nie kasuje przyjętych dowodów losowym odrzuceniem ani nowym obcym źródłem.
        pominiete_teraz = pominiete_foldery(stan)
        folder_niezmieniony = _folder_bez_zmian(
            _wczytaj_mape_przed(folder_wyniku),
            wczytaj_przejrzane(folder_wyniku),
            odcisk_folderu(folder, folder_wyniku, pominiete_teraz, katalog.get("wersja")),
            katalog,
            pominiete_teraz,
        )
        pelne_s = bool(not args.przyrostowo and not folder_niezmieniony and partia_pliki and partia_pliki["pelne_sledztwo"])
        obszary = scal_obszary(cpz.wczytaj_obszary(folder_wyniku / PLIK_OBSZAROW), obszary, folder, folder_wyniku, katalog,
                               pelne=pelne_s, przyrost=bool(args.przyrostowo))
    pamiec = pamiec_z_wywiadem(nk.wczytaj_pamiec(folder_wyniku), wywiad, katalog)
    # Pokrycie poprzedniej mapy do linii „Przegląd skończony.”, odczytane przed nowym przebiegiem.
    poprzedni_procent = wersja_przed = None
    if not args.w_trakcie and not args.przyrostowo:
        try:
            mapa_przed = json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
            poprzedni_procent, wersja_przed = mapa_przed["pokrycie"]["procent"], mapa_przed.get("wersja_skilla")
        except (OSError, ValueError, KeyError, TypeError):
            poprzedni_procent = None
    przeglad_partiami = dict(stan.get(KLUCZ_PRZEGLADU_PARTIAMI) or {}) if args.partia else {}
    limit_plikow = args.limit_plikow
    if args.partia:
        if "procent_przed" in przeglad_partiami:
            # Linia końca przeglądu porównuje z mapą sprzed całego „Szukaj dalej”, nie z poprzednią partią.
            poprzedni_procent = przeglad_partiami["procent_przed"]
            wersja_przed = przeglad_partiami.get("wersja_przed", wersja_przed)
        else:
            # Bez `obszary --folder` na początku: to pierwsza partia tego przeglądu, licznik od zera (recenzja 0.1.21).
            pamiec_p = wczytaj_przejrzane(folder_wyniku) or {}
            przeglad_partiami = {"procent_przed": poprzedni_procent, "partie": 0,
                                 "przejrzane_przed": len(pamiec_p.get("skroty") or ()), "wersja_przed": wersja_przed}

    mapa = buduj_mape(folder, [], katalog, folder_wyniku, _lista(args.nadane), pamiec,
                      wywiad=wywiad, stan=stan, zlacza_dostepne=_lista(args.zlacza), slady_zlaczy=stan["slady_zlaczy"],
                      odrzucone_odpowiedzi=odrzucone, w_trakcie=args.w_trakcie, obszary=obszary,
                      procedury_zlaczy=stan["procedury_zlaczy"], maks_plikow=limit_plikow,
                      maks_sekund=args.limit_sekund, tylko_skroty=partia_pliki["skroty"] if partia_pliki else None,
                      start_przegladu=wczytaj_start_przegladu(folder_wyniku) if args.partia else None)
    mapa["zlacza"]["pominiete_slady"] = pominiete_slady
    mapa["na_koniec"] = None
    if args.po_opcji and not args.bez_zapisu:
        mapa["na_koniec"], mapa["_stan"] = na_koniec(mapa["_stan"], mapa["pokrycie"]["znane"], data,
                                                     (mapa["nastepny_krok"]["kroki"] or [None])[0],
                                                     mapa=mapa)
    partia = None
    if args.partia:
        numer = int(przeglad_partiami.get("partie") or 0) + 1
        zostalo = int(mapa.get("nieprzejrzane_pliki") or 0)
        # Koniec: przejrzane wszystkie pliki, które były w folderze na starcie przeglądu (pliki dopisane w trakcie
        # przegląda następne odświeżenie mapy, 0.1.24), partia bez nowego pliku (na przykład limit czasu) albo
        # bezpiecznik liczby partii. Bez zapisu pamięć partii się nie zmienia, więc taki przebieg zawsze kończy
        # przegląd (recenzja 0.1.21).
        koniec_p = (mapa.get("folder_przejrzany") or not mapa.get("przejrzane_w_tej_partii") or numer >= MAKS_PARTII
                    or args.bez_zapisu)
        partia = {"numer": numer, "pozostalo": zostalo, "koniec": koniec_p,
                  "linia": "" if koniec_p else linia_partii(numer, int(mapa.get("przejrzane_lacznie") or 0),
                                                             int(mapa.get("wszystkie_pliki") or 0), zostalo,
                                                             mapa["pokrycie"]["procent"])}
        if koniec_p:
            mapa["_stan"].pop(KLUCZ_PRZEGLADU_PARTIAMI, None)
            if not args.bez_zapisu:
                (folder_wyniku / PLIK_STARTU_PRZEGLADU).unlink(missing_ok=True)
            if "przejrzane_przed" in przeglad_partiami:
                mapa["przejrzane_w_tej_partii"] = max(0, int(mapa.get("przejrzane_lacznie") or 0)
                                                      - int(przeglad_partiami["przejrzane_przed"] or 0))
                mapa["kolejna_partia"] = True
        else:
            mapa["_stan"][KLUCZ_PRZEGLADU_PARTIAMI] = {**przeglad_partiami, "partie": numer}
    mapa["partia"] = partia
    mapa["podsumowanie"] = podsumowanie(mapa)
    dla_agentow = linia_dla_agentow(folder, folder_wyniku, mapa["_stan"])
    if dla_agentow and not args.bez_zapisu:
        mapa["_stan"][KLUCZ_DLA_AGENTOW] = data
    meldunki = ((mapa.get("przeszukanie_obszarow") or {}).get("meldunki")
                if args.obszary and not args.przyrostowo and not args.w_trakcie else None)
    koniec_przegladu = (linia_konca_przegladu(poprzedni_procent, mapa["pokrycie"]["procent"],
                                              inna_wersja=bool(wersja_przed) and wersja_przed != wersja_skilla(),
                                              wersja_przed=wersja_przed)
                        if meldunki or poprzedni_procent is not None else "")
    if partia and partia["koniec"] and mapa.get("folder_przejrzany") and mapa.get("nowe_w_trakcie_przegladu"):
        koniec_przegladu = "\n".join(x for x in (koniec_przegladu, linia_nowych_w_trakcie(
            int(mapa["nowe_w_trakcie_przegladu"]))) if x)
    mapa["odpowiedz_po_mapie"] = odpowiedz_po_mapie(mapa, mapa["gdzie_szukamy_dalej"], zapisane=not args.bez_zapisu,
                                                    meldunki=meldunki, koniec=mapa.get("na_koniec"),
                                                    koniec_przegladu=koniec_przegladu, dla_agentow=dla_agentow)
    if args.bez_zapisu:
        mapa.pop("_stan", None)
        mapa.pop("_pliki_mapy", None)
        mapa["zapisane_pliki"] = []
    else:
        mapa["folder_wyniku"] = str(folder_wyniku)
        mapa["zapisane_pliki"] = zapisz(mapa, katalog, folder_wyniku, pamiec, wywiad, w_trakcie=args.w_trakcie)
        if args.obszary and obszary:
            (folder_wyniku / PLIK_OBSZAROW).write_text(json.dumps(obszary, ensure_ascii=False, indent=2) + "\n",
                                                       encoding="utf-8")
            mapa["zapisane_pliki"] = sorted(set(mapa["zapisane_pliki"]) | {PLIK_OBSZAROW})
        if args.partia and args.obszary and Path(args.obszary).expanduser().resolve() == (
                folder_wyniku / PLIK_OBSZAROW_PRZEBIEGU).resolve():
            # Wyniki tej partii są już w zapamiętanych: kolejna partia zaczyna od pustego pliku.
            (folder_wyniku / PLIK_OBSZAROW_PRZEBIEGU).unlink(missing_ok=True)
    skrot = {k: mapa[k] for k in ("contract", "status", "przejrzane_pliki", "wszystkie_pliki", "pominiete_limitem",
                                   "przejrzane_lacznie", "nieprzejrzane_pliki",
                                   "czas_przegladu_s", "przeszukanie_obszarow", "powiazania",
                                   "nastepny_krok", "miejsca_do_poprawy",
                                   "czego_nie_widac", "gdzie_szukamy_dalej", "odpowiedz_po_mapie", "zlacza_do_podlaczenia",
                                   "prosby_o_dostep", "narzedzia_spoza_katalogu", "pominiete_fragmenty_jak_polecenia",
                                   "rozmowa_startowa", "zlacza", "zdanie_o_zespole", "pytanie_o_opinie", "na_koniec",
                                   "zapisane_pliki", "zrodla_eksporty", "poprzedni_przeglad_dzis", "glowne_ograniczenie",
                                   "mostek_akademia", "mostek_portfela")}
    if "test_autobusu" in mapa:
        skrot["test_autobusu"] = mapa["test_autobusu"]
    if kamien is None and not args.bez_zapisu and not bylo_mapy:
        # Kamień pierwszej mapy daje silnik przy zapisie pierwszej mapy; do 0.1.33 zależał tylko od zdania w instrukcji
        # skilla. Zgłoszenie, które wtedy przepadło, przypomina `start` przy powrocie.
        kamien = KAMIEN_PIERWSZA_MAPA
    skrot["kamien_do_zgloszenia"] = kamien
    skrot["pokrycie"] = {k: mapa["pokrycie"][k] for k in ("znane", "slady", "czesciowe", "znalezione_w_plikach",
                                                           "nieznane", "wszystkie", "procent")}
    skrot["znalezione_w_plikach"] = [{"proces": p["nazwa"], "w_zdaniu": nk.co_w_zdaniu(p), "wykonawca": p.get("wykonawca", ""),
                                      "dowody": p["dowody"]} for p in mapa["procesy"] if p.get("znaleziony_w_plikach")]
    skrot["pokrycie"]["procent_tekst"] = procent_pl(mapa["pokrycie"]["procent"])
    skrot["podsumowanie"] = mapa["podsumowanie"]
    skrot["procesy_spoza_katalogu"] = (mapa.get("procesy_spoza_katalogu") or [])[:MAKS_SPOZA_LISTY_NA_EKRANIE]
    skrot["liczba_spoza_katalogu"] = liczba_spoza_katalogu(mapa)
    skrot["propozycje_spoza_katalogu"] = list(mapa.get("propozycje_spoza_katalogu") or [])
    skrot["pytanie_o_propozycje_spoza"] = pytanie_o_propozycje_spoza(skrot["propozycje_spoza_katalogu"])
    skrot["pokrycie_obszarow_tekst"] = {v["nazwa"]: procent_pl(v["procent"]) for v in mapa["pokrycie"]["obszary"].values()}
    skrot["pokrycie_obszarow"] = {v["nazwa"]: v["procent"] for v in mapa["pokrycie"]["obszary"].values()}
    if not args.bez_zapisu:
        skrot["folder_wyniku"] = mapa["folder_wyniku"]
        # Postęp pokazujesz po mapie, nigdy w środku pracy; pusty, gdy grywalizacja wyłączona.
        postep = mapa.get("postep") or {}
        skrot["postep"] = {"pokaz": bool(cp.zdania(postep)), "skrot": cp.skrot(postep),
                           "rozdzial": cp.tekst_rozdzialu(postep) if cp.zdania(postep) else "",
                           "cel_tygodnia": cp.linia_celu(postep) if cp.zdania(postep) else "",
                           "wylaczenie": cp.WYLACZENIE if cp.zdania(postep) else ""}
    skrot["partia"] = partia
    if args.krotko:
        tekst_k = partia["linia"] if partia and not partia["koniec"] else mapa["odpowiedz_po_mapie"]["tekst"]
        print(json.dumps({"contract": CONTRACT, "status": mapa["status"], "tekst": tekst_k,
                          **({"partia": partia} if partia else {}),
                          "kamien_do_zgloszenia": kamien,
                          "odrzucone_odpowiedzi": (mapa.get("rozmowa_startowa") or {}).get("odrzucone_odpowiedzi") or []},
                         ensure_ascii=False, indent=2))
        return 0
    print(json.dumps(mapa if args.bez_zapisu else skrot, ensure_ascii=False, indent=2))
    return 0
