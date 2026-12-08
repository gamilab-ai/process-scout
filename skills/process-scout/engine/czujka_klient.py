#!/usr/bin/env python3
"""Czujka firmy, tryb klienta: pierwsza mapa procesów firmy z folderu, tylko odczyt.

Decyzja Mirka 07.10.2026: Czujkę dostarczamy jako instalowalny skill (`/czujka` w Claude
Code, `$czujka` w Codexie). Pierwsze uruchomienie daje efekt od razu: mapa procesów
z procentem pokrycia, trzy miejsca do poprawy z dowodem, blok „Czego u Ciebie nie widać”
(najwyżej trzy procesy bez żadnego śladu, każdy ze zdaniem, po co jest firmie), najwyżej trzy prośby o dostęp
tylko do odczytu w kolejności warstw 1 do 6 oraz plik `PROCESY_FIRMY.md` dla agentów.
Karta produktu: `PROJEKTY/NEXT-LEVEL/docs/CZUJKA_FIRMY_PRODUKT_2026-10.md`.

Silnik czyta katalog tropów w wersji solo, dołączony do skilla
(`katalog/czujka_katalog_tropow_v1.solo.json`, źródło
`PROJEKTY/AUTOFIRMA/_support/config/czujka_katalog_tropow_v1.json`).

Jak liczymy, tą samą zasadą co mapa u nas (`czujka_mapa.py`, sekcja 11 `CZUJKA_FIRMY.md`):
1. Proces jest „znany”, gdy w folderze jest plik opisu tego procesu z etykietą właściciela,
   wejścia i wyjścia (nagłówek, pogrubienie albo `Etykieta:` na początku linii).
2. „Tylko ślad”: proces widać w nazwach plików albo w treści, ale brakuje opisu.
3. „Nieznany”: proces z katalogu bez żadnego śladu w przejrzanych plikach.
4. Pokrycie = znane / wszystkie procesy katalogu solo, łącznie i per obszar.

Następny krok (zasada produktu, Mirek 07.10.2026: „Czujka powinna zawsze uzupełniać dane,
promptować następne kroki i dawać bardzo prosto i nie dużo rzeczy do dodania, aby poznać
procesy”): po każdej mapie silnik wybiera najwyżej trzy kroki, pierwszy najważniejszy, wspólnym
modułem `czujka_nastepny_krok.py` (kopia źródła AUTOFIRMY): szkic brakującego pola z dowodem,
jedna prośba o dostęp, wiadomość do osoby ze śladów albo jedno pytanie. Odpowiedzi trzyma
`czujka/ODPOWIEDZI.md`; potwierdzone pola liczą się do pokrycia, a Czujka nie pyta drugi raz.

Granice, sprawdzane testami:
1. Tylko odczyt folderu firmy. Jedyny zapis to folder wyniku Czujki (domyślnie `czujka/`
   w folderze firmy). Opcja `--bez-zapisu` nie zapisuje niczego.
2. Nic nie trafia do nas: silnik nie używa sieci.
3. Silnik nie czyta plików z sekretami (`.env`, klucze, poświadczenia), katalogów
   ukrytych, zależności ani własnego folderu wyniku, nie podąża za dowiązaniami.
4. Dowód to ścieżka pliku i numer linii, bez cytowania treści. Ścieżka z adresem e-mail
   albo numerem telefonu jest zastępowana opisem.
5. Linia, która wygląda na polecenie dla agenta, jest pomijana i zgłaszana.

Użycie:
    python3 czujka_klient.py mapa --folder FOLDER_FIRMY --narzedzia "Asana, Fakturownia"
    python3 czujka_klient.py mapa --folder FOLDER_FIRMY --bez-zapisu
    python3 czujka_klient.py narzedzia
    python3 czujka_klient.py krok --folder FOLDER_FIRMY
    python3 czujka_klient.py odpowiedz --folder FOLDER_FIRMY --id K-xxxxxxxx --tak
    python3 czujka_klient.py odpowiedz --folder FOLDER_FIRMY --id K-xxxxxxxx --tresc "Jedno zdanie."
    python3 czujka_klient.py grywalizacja --folder FOLDER_FIRMY --wylacz

Postęp według Octalysis (decyzja Mirka 08.10.2026) liczy wspólny moduł `czujka_postep.py`
(kopia źródła AUTOFIRMY): poziom, cel tygodnia, seria, odznaki i rozdział opowieści z pieskiem
Czujka i Gami, z grafiką z `grafiki/`. Blok stoi po mapie w `MAPA_FIRMY.md` i w lokalnym
`mapa.html`, nigdy przy odświeżeniu w środku pracy (`--w-trakcie`); wyłącza go „wyłącz grywalizację”.

Silnik leży w modułach dziedzinowych `czujka_silnik_*.py` (lista `_MODULY_SILNIKA` niżej, kolejność zależności).
Każdy moduł ma jawne importy, importuje wyłącznie moduły wcześniejsze na liście i daje się zaimportować osobno.
Ten plik ładuje je z własnego katalogu, wiąże ich funkcje ze swoją przestrzenią nazw (dzięki temu podmiany
`monkeypatch.setattr(czujka_klient, ...)` działają tak jak w jednym pliku) i zostaje punktem wejścia wiersza poleceń.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import czujka_nastepny_krok as nk  # noqa: E402, pętla następnego kroku, kopia źródła AUTOFIRMY
import czujka_przeglad as cpz  # noqa: E402, przegląd dużego folderu, konfiguracja asystenta, obszary

# Silnik w modułach dziedzinowych (plan 020 kroki 10 i 11, 29.11.2026). Kolejność jest kolejnością zależności:
# każdy moduł importuje wyłącznie moduły wcześniejsze na tej liście, więc nie ma cykli importu.
_MODULY_SILNIKA = (
    "czujka_silnik_podstawy",
    "czujka_silnik_wspolne",
    "czujka_silnik_folder",
    "czujka_silnik_krok",
    "czujka_silnik_procesy",
    "czujka_silnik_rozmowa",
    "czujka_silnik_spoza",
    "czujka_silnik_obszary",
    "czujka_silnik_wzorce",
    "czujka_silnik_mostki",
    "czujka_silnik_stan",
    "czujka_silnik_raport",
    "czujka_silnik_html",
    "czujka_silnik_propozycje",
    "czujka_silnik_mapa",
    "czujka_silnik_dobor",
    "czujka_silnik_seria",
    "czujka_silnik_komendy",
)


def _zaladuj_moduly_silnika() -> tuple:
    """Ładuje moduły silnika z katalogu tego pliku, zawsze od nowa, i rejestruje je pod ich nazwami.

    Kopia skilla w innym katalogu (bramka trafności, testy na kopii paczki) dostaje własne moduły, nie moduły
    z pamięci importu po pierwszej kopii. Brak pliku modułu w paczce daje czytelny błąd z nazwą modułu."""
    import importlib.util

    for nazwa in _MODULY_SILNIKA:
        sys.modules.pop(nazwa, None)
    moduly = []
    for nazwa in _MODULY_SILNIKA:
        sciezka = HERE / f"{nazwa}.py"
        if not sciezka.is_file():
            raise ImportError(f"W paczce Czujki brakuje modułu silnika {nazwa}.py ({HERE}). Zainstaluj Czujkę "
                              "ponownie.", name=nazwa, path=str(sciezka))
        spec = importlib.util.spec_from_file_location(nazwa, sciezka)
        modul = importlib.util.module_from_spec(spec)
        sys.modules[nazwa] = modul
        try:
            spec.loader.exec_module(modul)
        except BaseException:
            sys.modules.pop(nazwa, None)
            raise
        moduly.append(modul)
    return tuple(moduly)


_MODULY = _zaladuj_moduly_silnika()

from czujka_silnik_podstawy import (  # noqa: E402
    BRAK_DOSTEPU, CONTRACT, czy_tryb_wtyczki, FOLDER_WYNIKU, JEZYKI_WSPIERANE, KATALOG, KATALOG_NIEPOPRAWNY,
    MAKS_PLIKOW, MAKS_SEKUND, procent_pl, TRYB_ROZMOWY_5_PYTAN, waliduj_katalog, wczytaj_katalog, wersja_skilla,
)
from czujka_silnik_wspolne import MENU, menu, PLIK_STANU, wczytaj_stan, zapisz_stan  # noqa: E402
from czujka_silnik_folder import pominiete_foldery  # noqa: E402
from czujka_silnik_rozmowa import pytania_wywiadu, wczytaj_wywiad  # noqa: E402
from czujka_silnik_spoza import do_nazwania_z_mapy, nazwij_spoza  # noqa: E402
from czujka_silnik_obszary import (  # noqa: E402
    PLIK_OBSZAROW_PRZEBIEGU, PLIK_OBSZAROW_PRZYROSTU, TEKST_ODMOWY_ZGODY, TEKST_ZGODY, uwagi_obszaru, WYWOLANIE,
    ZDANIE_STARTOWE, ZDANIE_STARTOWE_SILNIK,
)
from czujka_silnik_wzorce import (  # noqa: E402
    _folder_ma_instrukcje_glowna, linia_map_podfolderow, mapy_podfolderow, podsumowanie, pytanie_o_podfolder,
    wykryj_podfoldery_firm,
)
from czujka_silnik_mostki import (  # noqa: E402
    _domyslny_jezyk_instalacji, DOSTEP_DO_PRACY, _ekran, LIMIT_PLANU_AKTUALIZACJI, LIMIT_SPRAWDZENIA_WERSJI,
    LINIA_WERSJI_NIEPOBRANEJ, odpowiedz_po_mapie, _sciezka_sesji, STATUS_POMOCNIKA_RE, TEKST_BLAD_DOSTEPU,
    TEKST_BRAK_DOSTEPU, TEKST_BRAK_ZAPISU, TEKST_DOWIAZANIE, TEKST_LOGOWANIA, TEKST_LOGOWANIE_NIEDOSTEPNE,
    _tekst_pytan_r2,
)
from czujka_silnik_stan import _dzien, KAMIEN_PIERWSZA_MAPA, KLUCZ_OSTATNIEJ_WIZYTY, linia_powrotu  # noqa: E402
from czujka_silnik_raport import LINIA_PLIKU_MAPY  # noqa: E402
from czujka_silnik_html import zapisz  # noqa: E402
from czujka_silnik_dobor import dobor_zapisz  # noqa: E402
from czujka_silnik_komendy import (  # noqa: E402
    _komenda_grywalizacja, _komenda_kandydaci, _komenda_karta, _komenda_karta_roku, _komenda_mapa, _komenda_meldunek,
    _komenda_mostek_akademia, _komenda_narzedzia, _komenda_obszary, _komenda_podfoldery, _komenda_podpowiedzi,
    _komenda_pomin, _komenda_propozycja_spoza, _komenda_pytania, _komenda_seria, _komenda_wywiad, _komenda_zgoda_zrodla,
    _komenda_zlacza, _komenda_zmienione, _komendy_krok_odpowiedz_zespol,
)


# Wiązanie nazw (wzorzec fasady jak `_bind_submodules` w AI Marketing Lab, PR 773): funkcje i metody klas modułów
# silnika dostają przestrzeń nazw tego pliku. Wywołania między modułami szukają więc nazw tutaj, a podmiana
# `monkeypatch.setattr(czujka_klient, NAZWA, ...)` działa dla całego silnika, tak jak gdy silnik był jednym plikiem.
_POMIJANE = frozenset({
    "__name__", "__doc__", "__package__", "__loader__", "__spec__", "__file__", "__cached__", "__builtins__",
    "__all__", "annotations",
})


def _przepnij(fn: types.FunctionType, przestrzen: dict) -> types.FunctionType:
    nowa = types.FunctionType(fn.__code__, przestrzen, fn.__name__, fn.__defaults__, fn.__closure__)
    nowa.__kwdefaults__ = fn.__kwdefaults__
    nowa.__annotations__ = dict(fn.__annotations__)
    nowa.__doc__ = fn.__doc__
    nowa.__qualname__ = fn.__qualname__
    nowa.__dict__.update(fn.__dict__)
    return nowa


def _wlasna(fn, modul) -> bool:
    return isinstance(fn, types.FunctionType) and fn.__globals__ is vars(modul) and fn.__code__.co_filename == modul.__file__


def _powiaz_moduly_silnika(przestrzen: dict, moduly: tuple) -> None:
    przepiete: dict[int, types.FunctionType] = {}
    for modul in moduly:
        for nazwa, obj in vars(modul).items():
            if nazwa in _POMIJANE:
                continue
            if _wlasna(obj, modul):
                przestrzen[nazwa] = przepiete[id(obj)] = _przepnij(obj, przestrzen)
                continue
            if isinstance(obj, type) and obj.__module__ == modul.__name__:
                for klucz, metoda in list(vars(obj).items()):
                    if _wlasna(metoda, modul):
                        setattr(obj, klucz, _przepnij(metoda, przestrzen))
            if nazwa not in przestrzen:
                przestrzen[nazwa] = obj
    # Stała z funkcją w środku (na przykład `LINIE_PROCESU`) dostaje kopię z funkcją związaną z tym plikiem, tak jak
    # w dawnej jednej przestrzeni nazw; obiekt w module zostaje bez zmian.
    for nazwa, obj in list(przestrzen.items()):
        if isinstance(obj, dict) and any(id(v) in przepiete for v in obj.values()):
            przestrzen[nazwa] = {k: przepiete.get(id(v), v) for k, v in obj.items()}
        elif isinstance(obj, (list, tuple)) and any(id(v) in przepiete for v in obj):
            przestrzen[nazwa] = type(obj)(przepiete.get(id(v), v) for v in obj)


_powiaz_moduly_silnika(globals(), _MODULY)


# Funkcje pliku wejściowego: testy i bramki wydania czytają albo podmieniają ich tekst właśnie w czujka_klient.py
# (pomocnik instalatora, sprawdzanie wersji w `start`, wejście ze stdin i komendy, które je czytają).

def _pomocnik(args: list[str], limit: int = 30) -> dict:
    """Wynik pomocnika: JSON instalatora albo jedna linia statusu `czujka_dostep.py` jako {"status": …}.
    Awaria uruchomienia albo nieczytelny wynik daje {"blad": ETYKIETA}, nigdy pusty słownik."""
    import subprocess
    # Zgłoszenie z 16.10.2026 (Windows): pomocnik pisał UTF-8, a wynik czytało kodowanie systemu (cp1250) i start
    # padał na „DOSTĘP_AKTYWNY”. Obie strony mówią UTF-8, a nieczytelny bajt daje etykietę błędu, nie wyjątek.
    srodowisko = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    try:
        wynik = subprocess.run([sys.executable, *args], capture_output=True, encoding="utf-8", errors="replace",
                               timeout=limit, cwd=str(HERE), env=srodowisko)
    except subprocess.TimeoutExpired:
        return {"blad": "przekroczony_czas"}
    except (OSError, subprocess.SubprocessError):
        return {"blad": "nie_uruchomiono"}
    tekst = (wynik.stdout or "").strip()
    if not tekst:
        return {"blad": "pusty_wynik"}
    try:
        dane = json.loads(tekst)
    except ValueError:
        return {"status": tekst} if STATUS_POMOCNIKA_RE.fullmatch(tekst) else {"blad": "nieczytelny_wynik"}
    return dane if isinstance(dane, dict) else {"blad": "nieczytelny_wynik"}


def start(folder: Path | None, folder_wyniku: Path | None, aplikacja: str, *, bez_sieci: bool = False,
          bez_wersji: bool = False, dzis=None, tryb_wtyczki: bool = False,
          bez_folderu: bool = False, jezyk: str | None = None) -> dict:
    if jezyk is None:
        jezyk = _domyslny_jezyk_instalacji()
    jezyk = jezyk if jezyk in JEZYKI_WSPIERANE else "pl"
    wtyczka_aktywna, zrodlo_wtyczki = czy_tryb_wtyczki(tryb_wtyczki=tryb_wtyczki)
    if wtyczka_aktywna:
        # W trybie wtyczki katalogowej (Anthropic / OpenAI) lokalny self-updater jest wyłączony (R5 / H05):
        # aktualizacje dostarcza katalog, bez tworzenia drugiej kopii skilla w katalogu domowym.
        wersja = {"sprawdzona": False, "powod": "tryb_wtyczki",
                  "aktualizacja_lokalna_wylaczona": True, "zrodlo_trybu": zrodlo_wtyczki}
    elif not bez_sieci and not bez_wersji:
        # Zgłoszenie Mirka 19.10.2026: start na 0.1.8 dał menu bez propozycji aktualizacji, choć 0.1.20 była w kanale
        # od rana. Pełny plan instalatora pobiera wszystkie pliki wydania (pomiar: od 12,8 do 20,7 s), a dostawał
        # 30 s, więc przy wolniejszym łączu kończył się przekroczeniem czasu i start szedł do menu. Najpierw krótkie
        # sprawdzenie podpisanego manifestu (dwa zapytania), pełny plan z długim limitem przy nowej wersji, przy plikach
        # różnych od podpisanych sum i przy braku instalacji w celu planu; tylko „aktualna” kończy sprawdzenie od razu.
        szybko = _pomocnik([str(HERE / "czujka_secure_installer.py"), "check-version", aplikacja],
                           limit=LIMIT_SPRAWDZENIA_WERSJI)
        if szybko.get("status") in ("NOWA_WERSJA", "NAPRAWA", "BRAK_INSTALACJI"):
            plan = _pomocnik([str(HERE / "czujka_secure_installer.py"), "check-skill", aplikacja],
                             limit=LIMIT_PLANU_AKTUALIZACJI)
        else:
            plan = {"status": "JUŻ_GOTOWE"} if szybko.get("status") == "AKTUALNA" else szybko
        # Sprawdzanie wersji nigdy nie blokuje logowania ani mapy (SKILL.md, sekcja 0), ale awaria ma etykietę w wyniku.
        wersja = {"sprawdzona": plan.get("status") in ("GOTOWE_DO_ZGODY", "JUŻ_GOTOWE"),
                  "powod": plan.get("blad") or plan.get("status") or "nieznany_wynik"}
        if szybko.get("status") == "NOWA_WERSJA" and plan.get("status") != "GOTOWE_DO_ZGODY":
            # Wiadomo o nowej wersji, ale pełny plan nie zdążył: jedna linia nad menu zamiast ciszy (zgłoszenie 19.10.2026).
            wersja["linia"] = LINIA_WERSJI_NIEPOBRANEJ.format(nowa=szybko.get("version_new") or "nowsza",
                                                              obecna=szybko.get("version_current") or wersja_skilla(),
                                                              wywolanie=WYWOLANIE.get(aplikacja, "/czujka"))
        if plan.get("status") == "GOTOWE_DO_ZGODY" and (plan.get("repair") or plan.get("version_new") != plan.get("version_current")):
            if plan.get("repair"):
                tekst = ("Część plików Czujki na tym komputerze różni się od oryginału. Mogę przywrócić oryginalne pliki tej "
                         "samej wersji. Przywrócić? Odpowiedz „tak”. Mapa i pliki w folderze firmy zostają.")
                return {"tryb": "naprawa", "tekst": tekst, "approval": plan.get("approval")}
            zakres = [l.strip() for l in str(plan.get("scope") or "").splitlines() if l.strip()]
            tekst = "\n".join([f"Cześć, tu Czujka firmy od AI Biznes Lab. Jest nowa wersja Czujki: {plan.get('version_new')} "
                               f"(masz {plan.get('version_current')}). Co się zmieniło:",
                               *[f"{n}. {l}" for n, l in enumerate(zakres, start=1)],
                               "Zaktualizować teraz? Odpowiedz „tak”. Mapa i pliki w folderze firmy zostają."])
            return {"tryb": "aktualizacja", "tekst": tekst, "approval": plan.get("approval")}
    else:
        wersja = {"sprawdzona": False, "powod": "pominiete"}
    dodatki_trybu = ({
        "tryb_wtyczki": True,
        "aktualizacja_lokalna_wylaczona": True,
    } if wtyczka_aktywna else {})
    if jezyk != "pl":
        dodatki_trybu["jezyk"] = jezyk
    if not bez_sieci:
        # Odczyt odświeża tokeny i pyta konto, więc limit z zapasem na dwa zapytania sieciowe pomocnika.
        wynik_dostepu = _pomocnik([str(HERE / "czujka_dostep.py"), "status"], limit=60)
        dostep = wynik_dostepu.get("status")
        if dostep == "WYMAGA_LOGOWANIA":
            wynik_logowania = {
                "tryb": "logowanie",
                "tekst": _ekran("logowanie", TEKST_LOGOWANIA, jezyk),
                "wersja": wersja,
                **dodatki_trybu,
            }
            if jezyk == "en":
                wynik_logowania["send_code_args"] = ["--brand", "gamilab", "--lang", "en"]
            return wynik_logowania
        if dostep == "CZUJKA_NIEDOSTĘPNA":
            return {"tryb": "brak_dostepu", "tekst": _ekran("brak_dostepu", TEKST_BRAK_DOSTEPU, jezyk), "wersja": wersja, **dodatki_trybu}
        if dostep == "LOGOWANIE_NIEDOSTĘPNE":
            return {"tryb": "logowanie_niedostepne", "tekst": _ekran("logowanie_niedostepne", TEKST_LOGOWANIE_NIEDOSTEPNE, jezyk), "wersja": wersja, **dodatki_trybu}
        if dostep in ("BRAK_ZAPISU_LOKALNIE", "KATALOG_SESJI_DOWIĄZANY"):
            wzor = (_ekran("brak_zapisu", TEKST_BRAK_ZAPISU, jezyk) if dostep == "BRAK_ZAPISU_LOKALNIE"
                    else _ekran("dowiazanie", TEKST_DOWIAZANIE, jezyk))
            return {"tryb": "brak_zapisu", "powod": "brak_zapisu" if dostep == "BRAK_ZAPISU_LOKALNIE" else "dowiazanie",
                    "tekst": wzor.format(sciezka=_sciezka_sesji(wynik_dostepu)), "wersja": wersja, **dodatki_trybu}
        if dostep not in DOSTEP_DO_PRACY:
            powod = wynik_dostepu.get("blad") or ("blad_pomocnika" if dostep == "BŁĄD_POMOCNIKA" else "nieznany_status")
            return {"tryb": "blad_dostepu", "powod": powod, "tekst": _ekran("blad_dostepu", TEKST_BLAD_DOSTEPU, jezyk), "wersja": wersja, **dodatki_trybu}
    if bez_folderu or folder is None:
        # Ścieżka R2: czat / wtyczka bez dostępu do lokalnego folderu — 5 pytań diagnostycznych, zero otwieranych plików.
        return {
            "tryb": TRYB_ROZMOWY_5_PYTAN,
            "bez_folderu": True,
            "pytania": pytania_wywiadu(jezyk),
            "tekst": _tekst_pytan_r2(jezyk),
            "wersja": wersja,
            **dodatki_trybu,
        }
    if folder_wyniku is not None and (folder_wyniku / "mapa.json").is_file():
        # Powrót: tylko menu. Nic nie przeglądamy, dopóki człowiek nie wybierze numeru (także po aktualizacji).
        try:
            mapa_p = json.loads((folder_wyniku / "mapa.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            mapa_p = None
        mapa_p = mapa_p if isinstance(mapa_p, dict) else None
        stan_p = wczytaj_stan(folder_wyniku)
        dzien = dzis or datetime.now(timezone.utc).date()
        menu_p = menu(mapa_p, stan_p)
        try:
            powrot = linia_powrotu(mapa_p, stan_p, dzien)
        except (AttributeError, TypeError, ValueError, KeyError, IndexError):
            # Nietypowy mapa.json albo stan.json nie może zatrzymać menu (recenzja 13.11.2026).
            powrot = ""
        # Data wizyty zostaje u klienta; stan z innym kontraktem zostaje nietknięty. Linia przypomnienia stoi tylko
        # wtedy, gdy wizytę udało się zapisać, inaczej wracałaby przy każdym starcie tego samego dnia.
        zapisana = False
        if stan_p or not (folder_wyniku / PLIK_STANU).exists():
            try:
                zapisz_stan(folder_wyniku, {**stan_p, KLUCZ_OSTATNIEJ_WIZYTY: dzien.isoformat()})
                zapisana = True
            except OSError:
                pass
        if not zapisana:
            powrot = ""
        if mapa_p is not None and not bez_sieci and dostep != "TRYB_LOKALNY":
            # Kamień pierwszej mapy przypominamy przy każdym powrocie: pomocnik sam pamięta zgłoszone i drugi raz nic
            # nie wysyła. Do 0.1.33 zgłaszał go tylko model po pierwszej mapie, więc pominięte zgłoszenie przepadało.
            _pomocnik([str(HERE / "czujka_dostep.py"), "zglos", "--kamien", KAMIEN_PIERWSZA_MAPA], limit=30)
        inne_mapy = mapy_podfolderow(folder, pominiete_foldery(stan_p))
        linia_firm = linia_map_podfolderow(inne_mapy)
        tekst = "\n\n".join(x for x in (wersja.get("linia"), powrot, linia_firm, menu_p) if x)
        return {"tryb": "powrot", "tekst": tekst, "wersja": wersja, **dodatki_trybu,
                **({"przypomnienie": powrot} if powrot else {}),
                **({"mapy_podfolderow": inne_mapy} if inne_mapy else {})}
    # Pierwsza mapa zaczyna się od zgody: do odpowiedzi właściciela nic z folderu firmy nie jest czytane (0.1.17).
    # Wyjątek (tylko nazwy plików 1 poziom głębiej): gdy w folderze bez własnej instrukcji asystenta jest kilka
    # podfolderów z opisem firmy albo mapą, Czujka pyta przed zgodą, który podfolder przejrzeć osobno.
    podfoldery = wykryj_podfoldery_firm(folder) if not _folder_ma_instrukcje_glowna(folder) else []
    pytanie_pf = pytanie_o_podfolder(podfoldery) if len(podfoldery) >= 2 else ""
    mapy_pf = [p for p in podfoldery if p.get("ma_mape")]
    tekst_zgody_teraz = _ekran("zgoda", TEKST_ZGODY, jezyk)
    tekst_start = f"{pytanie_pf}\n\n{tekst_zgody_teraz}" if pytanie_pf else tekst_zgody_teraz
    zdanie_po = (_ekran("zdanie_startowe_silnik", ZDANIE_STARTOWE_SILNIK, jezyk) if aplikacja == "codex"
                 else _ekran("zdanie_startowe", ZDANIE_STARTOWE, jezyk))
    tekst_odmowy = (_ekran("odmowa_zgody", TEKST_ODMOWY_ZGODY, jezyk).format(wywolanie=WYWOLANIE.get(aplikacja, "/czujka"))
                    if "{wywolanie}" in _ekran("odmowa_zgody", TEKST_ODMOWY_ZGODY, jezyk)
                    else _ekran("odmowa_zgody", TEKST_ODMOWY_ZGODY, jezyk))
    return {"tryb": "pierwsza_mapa", "tekst": tekst_start,
            "zdanie_po_zgodzie": zdanie_po,
            "tekst_odmowy": tekst_odmowy,
            "wersja": wersja, **dodatki_trybu,
            **({"podfoldery": podfoldery, "pytanie_o_podfolder": pytanie_pf} if pytanie_pf else {}),
            **({"mapy_podfolderow": mapy_pf} if mapy_pf else {})}


# Wejście z stdin (JSON od rozmowy) czytają wyłącznie te trzy komendy; test pilnuje tego w pliku wejściowym.
def _wejscie_utf8() -> str:
    """Wejście JSON od asystenta zawsze w UTF-8. Na Windows `sys.stdin.read()` czytał kodowaniem systemu (cp1250),
    więc „Ł” albo „Ę” dawały błąd odczytu i pusty obiekt bez komunikatu (recenzja poprawki 0.1.18)."""
    bufor = getattr(sys.stdin, "buffer", None)
    if bufor is None:
        return sys.stdin.read()
    return bufor.read().decode("utf-8-sig", errors="replace")

def _komendy_do_nazwania_nazwij(args: argparse.Namespace, parser: argparse.ArgumentParser, katalog: dict) -> int:
    """Komenda `do-nazwania`, `nazwij` (dawny blok `main()`)."""
    folder_n = Path(args.folder).expanduser().resolve()
    wynik_n = Path(args.wynik).expanduser().resolve() if args.wynik else folder_n / FOLDER_WYNIKU
    try:
        mapa_n = json.loads((wynik_n / "mapa.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        print(json.dumps({"contract": CONTRACT, "status": "BRAK_MAPY", "tekst": MENU}, ensure_ascii=False, indent=2))
        return 2
    if args.komenda == "do-nazwania":
        print(json.dumps(do_nazwania_z_mapy(mapa_n), ensure_ascii=False, indent=2))
        return 0
    try:
        odpowiedz_n = json.loads(_wejscie_utf8() or "{}")
    except ValueError:
        odpowiedz_n = {}
    katalog_n = wczytaj_katalog(Path(args.katalog))
    mapa_n, przyjete_n, odrzucone_n = nazwij_spoza(mapa_n, odpowiedz_n, katalog_n)
    mapa_n["odpowiedz_po_mapie"] = odpowiedz_po_mapie({**mapa_n, "_stan": wczytaj_stan(wynik_n)},
                                                     mapa_n.get("gdzie_szukamy_dalej") or [])
    zapisz(mapa_n, katalog_n, wynik_n, nk.wczytaj_pamiec(wynik_n), wczytaj_wywiad(wynik_n))
    print(json.dumps({"contract": CONTRACT, "status": "ZAPISANO", "przyjete": len(przyjete_n),
                      "odrzucone": odrzucone_n, "tekst": mapa_n["odpowiedz_po_mapie"]["tekst"]},
                     ensure_ascii=False, indent=2))
    return 0

def _komendy_start_pokaz_obszar_zapisz(args: argparse.Namespace, parser: argparse.ArgumentParser, katalog: dict) -> int:
    """Komenda `start`, `pokaz`, `obszar-zapisz` (dawny blok `main()`)."""
    if args.komenda == "start":
        if args.bez_folderu:
            folder_s = None
            wynik_s = None
        elif args.folder:
            folder_s = Path(args.folder).expanduser().resolve()
            wynik_s = Path(args.wynik).expanduser().resolve() if args.wynik else folder_s / FOLDER_WYNIKU
        else:
            print(json.dumps({"contract": CONTRACT, "status": BRAK_DOSTEPU,
                              "komunikat": "Podaj --folder albo uruchom tryb rozmowy z --bez-folderu."},
                             ensure_ascii=False, indent=2))
            return 2
        print(json.dumps({"contract": CONTRACT, "status": "OK", **start(folder_s, wynik_s, args.aplikacja,
                                                                      bez_sieci=args.bez_sieci,
                                                                      bez_wersji=args.bez_wersji,
                                                                      dzis=_dzien(args.dzis),
                                                                      tryb_wtyczki=args.tryb_wtyczki,
                                                                      bez_folderu=args.bez_folderu,
                                                                      jezyk=args.jezyk)},
                         ensure_ascii=False, indent=2))
        return 0
    folder_s = Path(args.folder).expanduser().resolve()
    wynik_s = Path(args.wynik).expanduser().resolve() if args.wynik else folder_s / FOLDER_WYNIKU
    if args.komenda == "pokaz":
        try:
            mapa_s = json.loads((wynik_s / "mapa.json").read_text(encoding="utf-8"))
            p_s = mapa_s["pokrycie"]
        except (OSError, ValueError, KeyError):
            print(json.dumps({"contract": CONTRACT, "status": "BRAK_MAPY", "tekst": MENU}, ensure_ascii=False, indent=2))
            return 0
        obsz = [f"{o['nazwa']}: {procent_pl(o['procent'])}" for o in p_s["obszary"].values() if o["procent"] > 0]
        # Mirek 13.10.2026: „Znam 22 z 43 … to 79,8%” było niezrozumiałe; to samo zdanie wyniku co po mapie.
        # Test czytelnika 0.1.27: menu obiecuje „co jest w czujka/mapa.html”, a ekran pokazywał same procenty.
        tekst = "\n".join([podsumowanie(mapa_s), *obsz, "", LINIA_PLIKU_MAPY, "", menu(mapa_s, wczytaj_stan(wynik_s))])
        print(json.dumps({"contract": CONTRACT, "status": "OK", "tekst": tekst, "plik_mapy": str(wynik_s / "mapa.html")},
                         ensure_ascii=False, indent=2))
        return 0
    try:
        nowy_obszar = json.loads(_wejscie_utf8() or "{}")
    except ValueError:
        nowy_obszar = {}
    if isinstance(nowy_obszar, dict) and not nowy_obszar.get("obszar") and "obszary" in nowy_obszar:
        # Zgłoszenie 14.10.2026: agent podał całą odpowiedź z `przyklad_odpowiedzi` (opakowanie z listą obszary).
        lista_o = nowy_obszar.get("obszary")
        if isinstance(lista_o, list) and len(lista_o) == 1 and isinstance(lista_o[0], dict) and lista_o[0].get("obszar"):
            nowy_obszar = lista_o[0]
        else:
            print(json.dumps({"contract": CONTRACT, "status": "BLAD", "komunikat": (
                "Na wejściu jeden obiekt obszaru z polem obszar, nie cała odpowiedź z listą obszary. Zapisz każdy "
                "obszar osobno: podaj jeden element listy obszary, na przykład {\"obszar\": \"finanse\", "
                "\"przejrzane_pliki\": 120, \"procesy\": [...]}.")}, ensure_ascii=False, indent=2))
            return 2
    if not isinstance(nowy_obszar, dict) or not nowy_obszar.get("obszar"):
        print(json.dumps({"contract": CONTRACT, "status": "BLAD", "komunikat": "Na wejściu jeden obiekt obszaru w JSON."},
                         ensure_ascii=False, indent=2))
        return 2
    nazwa_pliku = PLIK_OBSZAROW_PRZEBIEGU if args.plik == "przebieg" else PLIK_OBSZAROW_PRZYROSTU
    wynik_s.mkdir(parents=True, exist_ok=True)
    dane_s = cpz.wczytaj_obszary(wynik_s / nazwa_pliku) or {"contract": cpz.CONTRACT_OBSZAROW, "obszary": []}
    dane_s["obszary"] = [o for o in dane_s["obszary"] if o.get("obszar") != nowy_obszar["obszar"]] + [nowy_obszar]
    (wynik_s / nazwa_pliku).write_text(json.dumps(dane_s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    uwagi_s = uwagi_obszaru(nowy_obszar, wczytaj_katalog(Path(args.katalog)))
    print(json.dumps({"contract": CONTRACT, "status": "ZAPISANO_Z_UWAGAMI" if uwagi_s else "ZAPISANO",
                      "obszary": len(dane_s["obszary"]), "plik": str(wynik_s / nazwa_pliku),
                      **({"uwagi": uwagi_s} if uwagi_s else {})}, ensure_ascii=False))
    return 0

def _komenda_dobor_zapisz(args: argparse.Namespace, parser: argparse.ArgumentParser, katalog: dict) -> int:
    """Komenda `dobor-zapisz` (dawny blok `main()`)."""
    folder_db = Path(args.folder).expanduser().resolve()
    wynik_db = Path(args.wynik).expanduser().resolve() if args.wynik else folder_db / FOLDER_WYNIKU
    try:
        odpowiedz_db = json.loads(_wejscie_utf8() or "null")
    except ValueError:
        odpowiedz_db = None
    if not isinstance(odpowiedz_db, (dict, list)):
        print(json.dumps({"contract": CONTRACT, "status": "BLAD", "komunikat": (
            "Na wejściu jeden obiekt JSON odpowiedzi agenta doboru w kształcie z treści zlecenia.")},
            ensure_ascii=False, indent=2))
        return 2
    try:
        wynik = dobor_zapisz(folder_db, wynik_db, katalog, args.zlecenie, odpowiedz_db)
    except TimeoutError:
        wynik = {"status": "ZAJETE", "tekst": "Inny zapis doboru jeszcze trwa. Zapisz tę odpowiedź jeszcze raz."}
    print(json.dumps({"contract": CONTRACT, **wynik}, ensure_ascii=False, indent=2))
    return 0 if wynik["status"] == "ZAPISANO" else 2


def _parser() -> argparse.ArgumentParser:
    """Interfejs wiersza poleceń Czujki (bez zmian od podziału `main()`)."""
    parser = argparse.ArgumentParser(description="Czujka firmy, tryb klienta: mapa procesów z folderu, tylko odczyt.")
    sub = parser.add_subparsers(dest="komenda", required=True)
    m = sub.add_parser("mapa", help="Zbuduj mapę procesów firmy z folderu albo z 5 pytań rozmowy (--bez-folderu).")
    m.add_argument("--folder", default=None, help="Folder firmy, czytany tylko do odczytu (opcjonalny przy --bez-folderu).")
    m.add_argument("--bez-folderu", action="store_true",
                   help="Ścieżka R2: buduje mapę z 5 pytań bez dostępu do lokalnego folderu i bez otwierania plików.")
    m.add_argument("--jezyk", choices=JEZYKI_WSPIERANE, default="pl", help="Język rozmowy i ekranów (pl albo en).")
    m.add_argument("--narzedzia", default="", help="Narzędzia firmy oddzielone przecinkami.")
    m.add_argument("--nadane", default="", help="Narzędzia, do których Czujka ma już odczyt.")
    m.add_argument("--wynik", default=None, help=f"Folder wyniku, domyślnie {FOLDER_WYNIKU}/ w folderze firmy.")
    m.add_argument("--bez-zapisu", action="store_true", help="Nie zapisuj żadnego pliku, wypisz wynik.")
    m.add_argument("--katalog", default=str(KATALOG), help="Ścieżka katalogu tropów solo.")
    m.add_argument("--branza", default=None, help="Rozmowa startowa: branża i wielkość firmy.")
    m.add_argument("--kto-co-robi", default=None, help="Rozmowa startowa: kto co robi w firmie.")
    m.add_argument("--co-boli", default=None, help="Rozmowa startowa: co boli najbardziej.")
    m.add_argument("--dokumenty", default=None, help="Rozmowa startowa: gdzie są dokumenty.")
    m.add_argument("--zlacza", default="", help="Złącza podłączone w aplikacji Claude albo Codex.")
    m.add_argument("--zlacze-zgoda", default="", help="Złącze, na którego odczyt właściciel się zgodził.")
    m.add_argument("--zlacze-odmowa", default="", help="Złącze, na którego odczyt właściciel się nie zgodził.")
    m.add_argument("--slady-zlacza", default="", help="Tytuły z odczytu złącza: „Złącze: tytuł; Złącze: tytuł”.")
    m.add_argument("--w-trakcie", action="store_true", help="Odświeżenie w środku pracy: bez zdania o zespole.")
    m.add_argument("--obszary", default=None,
                   help="Plik z wynikami przeszukania po obszarach od zespołu agentów (kontrakt czujka_obszary_v1).")
    m.add_argument("--krotko", action="store_true", help="Na wyjściu tylko status i tekst dla człowieka.")
    m.add_argument("--przyrostowo", action="store_true",
                   help="Wyniki obszarów z --obszary dołączają do zapamiętanych (sprawdzenie tylko zmienionych plików).")
    m.add_argument("--limit-plikow", type=int, default=None, help=f"Najwyżej tyle plików z treścią, domyślnie {MAKS_PLIKOW}.")
    m.add_argument("--limit-sekund", type=float, default=None, help=f"Najwyżej tyle sekund czytania, domyślnie {MAKS_SEKUND}.")
    m.add_argument("--partia", action="store_true",
                   help="Kolejna partia przeglądu całego folderu przy „Szukaj dalej” zespołem agentów (od 0.1.21).")
    m.add_argument("--po-opcji", action="store_true",
                   help="Odświeżenie po odpowiedzi właściciela na opcję „Gdzie szukamy dalej?” bez identyfikatora kroku.")
    ob = sub.add_parser("obszary", help="Obszary przeszukania dla zespołu agentów i kontrakt odpowiedzi.")
    ob.add_argument("--katalog", default=str(KATALOG))
    ob.add_argument("--folder", default=None,
                    help="Folder firmy: zdanie startowe z liczbą plików do przejrzenia i początek przeglądu partiami.")
    ob.add_argument("--wynik", default=None)
    st = sub.add_parser("start", help="Jedno wejście: wersja, dostęp, menu przy powrocie albo start pierwszej mapy.")
    st.add_argument("--folder", default=None, help="Folder firmy (opcjonalny przy --bez-folderu).")
    st.add_argument("--wynik", default=None)
    st.add_argument("--aplikacja", choices=("claude", "codex", "antigravity"), default="claude")
    st.add_argument("--bez-sieci", action="store_true", help="Bez sprawdzania wersji i dostępu (testy).")
    st.add_argument("--bez-wersji", action="store_true", help="Po odmowie aktualizacji: bez ponownego pytania o wersję.")
    st.add_argument("--bez-folderu", action="store_true",
                    help="Ścieżka R2: start rozmowy z 5 pytań w trybie czatu bez dostępu do lokalnego folderu.")
    st.add_argument("--tryb-wtyczki", "--plugin-mode", dest="tryb_wtyczki", action="store_true",
                    help="Tryb wtyczki katalogowej: wyłącza lokalny self-updater.")
    st.add_argument("--jezyk", choices=JEZYKI_WSPIERANE, default=None, help="Język ekranów (pl albo en; bez podania wykrywa instalację Process Scout).")
    st.add_argument("--dzis", default=None, help="Dzień wizyty RRRR-MM-DD (testy i test czytelnika).")
    st.add_argument("--katalog", default=str(KATALOG))
    pk = sub.add_parser("pokaz", help="Opcja 2: procent pokrycia z ostatniej mapy i menu.")
    pk.add_argument("--folder", required=True)
    pk.add_argument("--wynik", default=None)
    pk.add_argument("--katalog", default=str(KATALOG))
    dn = sub.add_parser("do-nazwania", help="Procesy spoza listy do nazwania w rozmowie (droga Codexa).")
    dn.add_argument("--folder", required=True)
    dn.add_argument("--wynik", default=None)
    dn.add_argument("--katalog", default=str(KATALOG))
    nz = sub.add_parser("nazwij", help="Nazwy procesów spoza listy od rozmowy (JSON na wejściu); odświeża pliki mapy.")
    nz.add_argument("--folder", required=True)
    nz.add_argument("--wynik", default=None)
    nz.add_argument("--katalog", default=str(KATALOG))
    oz = sub.add_parser("obszar-zapisz", help="Zapisz odpowiedź obszaru (JSON na wejściu) w folderze wyniku.")
    oz.add_argument("--folder", required=True)
    oz.add_argument("--wynik", default=None)
    oz.add_argument("--plik", choices=("przebieg", "przyrost"), default="przebieg")
    oz.add_argument("--katalog", default=str(KATALOG))
    zm = sub.add_parser("zmienione", help="Pliki nowe i zmienione od ostatniej mapy, bez zapisu.")
    zm.add_argument("--folder", required=True)
    zm.add_argument("--wynik", default=None)
    zm.add_argument("--katalog", default=str(KATALOG))
    me = sub.add_parser("meldunek", help="Jedna linia meldunku po obszarze, z odmianą liczb.")
    me.add_argument("--obszar", required=True)
    me.add_argument("--pliki", type=int, required=True)
    # Od 0.1.9 meldunek na żywo nie podaje liczby procesów; argument zostaje dla zgodności i nie zmienia linii.
    me.add_argument("--procesy", type=int, default=None, help=argparse.SUPPRESS)
    me.add_argument("--katalog", default=str(KATALOG))
    ka = sub.add_parser("kandydaci", help="Kandydaci od silnika dla agentów obszarów: proces, status, dowody i paczki; zapisuje tylko listę plików partii.")
    ka.add_argument("--folder", required=True)
    ka.add_argument("--wynik", default=None)
    ka.add_argument("--katalog", default=str(KATALOG))
    ka.add_argument("--limit-plikow", type=int, default=None)
    ka.add_argument("--limit-sekund", type=float, default=None)
    w = sub.add_parser("wywiad", help="Pięć pytań rozmowy startowej z podpowiedziami.")
    w.add_argument("--katalog", default=str(KATALOG))
    w.add_argument("--folder", default=None, help="Folder firmy: dodaje źródła prawdy i pytanie o narzędzie wyszukiwania.")
    w.add_argument("--bez-folderu", action="store_true", help="Ścieżka R2: bez odczytu folderu lokalnego.")
    w.add_argument("--jezyk", choices=JEZYKI_WSPIERANE, default="pl", help="Język pytań wywiadu (pl albo en).")
    w.add_argument("--wynik", default=None)
    w.add_argument("--cofnij", action="store_true", help="Cofnij ostatnią zmianę w rozmowie startowej (WYWIAD.md).")
    w.add_argument("--popraw", default=None, help="Klucz pytania rozmowy startowej do poprawy (np. branza, kto_co_robi).")
    w.add_argument("--tresc", default=None, help="Nowa odpowiedź przy --popraw (puste albo „pomiń” czyści odpowiedź).")
    zr = sub.add_parser("zgoda-zrodla", help="Zgoda właściciela na narzędzie wyszukiwania wiedzy firmy, tylko do wyszukiwania.")
    zr.add_argument("--folder", required=True)
    zr.add_argument("--wynik", default=None)
    zr.add_argument("--nazwa", required=True)
    zr.add_argument("--tak", action="store_true")
    zr.add_argument("--nie", action="store_true")
    zr.add_argument("--katalog", default=str(KATALOG))
    pm = sub.add_parser("pomin", help="Foldery i pliki, których Czujka nie czyta: dodaj, przywróć albo wypisz.")
    pm.add_argument("--folder", required=True)
    pm.add_argument("--wynik", default=None)
    pm.add_argument("--dodaj", action="append", default=[], help="Folder albo plik do pominięcia; można podać kilka razy.")
    pm.add_argument("--cofnij", action="append", default=[], help="Folder albo plik, który Czujka ma znowu czytać.")
    pm.add_argument("--katalog", default=str(KATALOG))
    z = sub.add_parser("zlacza", help="Które narzędzia złącza wolno wywołać: tylko odczyt.")
    z.add_argument("--operacje", required=True, help="Nazwy narzędzi złącza oddzielone przecinkami.")
    z.add_argument("--katalog", default=str(KATALOG))
    pz = sub.add_parser("podpowiedzi", help="Włącz albo wyłącz zdanie o rozwiązaniu dla całej firmy.")
    pz.add_argument("--folder", required=True)
    pz.add_argument("--wynik", default=None)
    pz.add_argument("--wylacz", action="store_true")
    pz.add_argument("--wlacz", action="store_true")
    pz.add_argument("--katalog", default=str(KATALOG))
    po = sub.add_parser("pytania", help="Włącz albo wyłącz pytania o opinię w trzech momentach.")
    po.add_argument("--folder", required=True)
    po.add_argument("--wynik", default=None)
    po.add_argument("--wylacz", action="store_true")
    po.add_argument("--wlacz", action="store_true")
    po.add_argument("--katalog", default=str(KATALOG))
    gr = sub.add_parser("grywalizacja", help="Włącz albo wyłącz cele, serie, odznaki i opowieść postępu.")
    gr.add_argument("--folder", required=True)
    gr.add_argument("--wynik", default=None)
    gr.add_argument("--wylacz", action="store_true")
    gr.add_argument("--wlacz", action="store_true")
    gr.add_argument("--katalog", default=str(KATALOG))
    n = sub.add_parser("narzedzia", help="Wypisz narzędzia z katalogu, żeby zapytać o nie właściciela.")
    n.add_argument("--katalog", default=str(KATALOG))
    k = sub.add_parser("krok", help="Następny krok z ostatniej mapy, bez nowego przeglądu folderu.")
    k.add_argument("--folder", required=True)
    k.add_argument("--opcje", action="store_true", help="Opcja 3 menu: drugi poziom „Gdzie szukamy dalej?”.")
    k.add_argument("--opcja", type=int, default=None, help="Wybrany numer drugiego poziomu: co Czujka zrobi i krok.")
    k.add_argument("--krotko", action="store_true")
    k.add_argument("--wynik", default=None)
    k.add_argument("--katalog", default=str(KATALOG))
    ze = sub.add_parser("zespol", help="Właściciel pyta o zespół, współpracowników albo wersję płatną.")
    ze.add_argument("--folder", required=True)
    ze.add_argument("--wynik", default=None)
    ze.add_argument("--katalog", default=str(KATALOG))
    o = sub.add_parser("odpowiedz", help="Zapisz odpowiedź właściciela na krok w czujka/ODPOWIEDZI.md.")
    o.add_argument("--folder", required=True)
    o.add_argument("--wynik", default=None)
    o.add_argument("--id")
    o.add_argument("--opcja", type=int, default=None, help="Numer opcji drugiego poziomu zamiast identyfikatora kroku.")
    o.add_argument("--krotko", action="store_true")
    o.add_argument("--proces", help="Proces z mapy (np. z bloku „Czego u Ciebie nie widać”), z --nie albo --nie-dotyczy.")
    o.add_argument("--tak", action="store_true")
    o.add_argument("--nie", action="store_true")
    o.add_argument("--nie-dotyczy", action="store_true",
                   help="Oznacz proces jako nieistniejący w firmie i wyłącz go od razu z mianownika pokrycia.")
    o.add_argument("--cofnij", action="store_true",
                   help="Cofnij ostatnią odpowiedź zapisaną komendą odpowiedz i przywróć poprzedni stan.")
    o.add_argument("--przywroc", action="store_true",
                   help="Przywróć proces zapisany jako „nie prowadzimy” albo jako plan: z --proces wskazany, bez niego ostatni.")
    o.add_argument("--tresc")
    o.add_argument("--pole")
    o.add_argument("--katalog", default=str(KATALOG))
    se = sub.add_parser("seria", help="Seria do 100%%: jedno pytanie o jeden brakujący proces naraz (od 0.1.24).")
    se.add_argument("--folder", required=True)
    se.add_argument("--wynik", default=None)
    se.add_argument("--robimy", default=None, help="Odpowiedź 1: zdanie właściciela, kto, jak i po czym widać, że gotowe.")
    se.add_argument("--kto", default="", help="Z --robimy: część zdania o tym, kto to robi.")
    se.add_argument("--jak", default="", help="Z --robimy: część zdania o tym, jak to wygląda.")
    se.add_argument("--gotowe", default="", help="Z --robimy: część zdania o tym, po czym widać, że gotowe.")
    se.add_argument("--nie", action="store_true", help="Odpowiedź 2: nie prowadzimy tego.")
    se.add_argument("--nie-dotyczy", action="store_true",
                    help="Alias dla --nie: oznacz proces jako nieistniejący w firmie (wyłączony z mianownika).")
    se.add_argument("--ktos-inny", action="store_true", help="Odpowiedź 3: robi to ktoś inny.")
    se.add_argument("--osoba", default="", help="Z --ktos-inny: kto to robi, gdy właściciel to powiedział.")
    se.add_argument("--pomin", action="store_true", help="Odpowiedź 4: pomiń na razie.")
    se.add_argument("--planowany", action="store_true",
                    help="Odpowiedź 5: nie mamy tego, ale chcemy zrobić; proces zostaje brakiem i nie wraca w serii.")
    se.add_argument("--przywroc", action="store_true",
                    help="Przywróć proces zapisany jako „nie prowadzimy” albo jako plan: z --proces wskazany, bez niego ostatni.")
    se.add_argument("--rzadko", default=None,
                    help="Zdanie właściciela, że ta sytuacja zdarza się rzadko albo dawno jej nie było (od 0.1.27).")
    se.add_argument("--zdanie", default="",
                    help="Z --ktos-inny: dokładne słowa właściciela; słowo o rzadkości daje najpierw pytanie, czy to rzadkie.")
    se.add_argument("--nie-rzadko", action="store_true",
                    help="Właściciel odpowiedział, że to nie jest rzadkie: zapis bez pytania o rzadkość.")
    se.add_argument("--cofnij-rzadki", action="store_true",
                    help="Z --proces: proces zapisany jako rzadki wraca na mapę po odświeżeniu.")
    se.add_argument("--cofnij", action="store_true",
                    help="Cofnij ostatnią odpowiedź albo ostatnie potwierdzenie z listy w serii i przelicz procent.")
    se.add_argument("--proces", default=None, help="Proces, którego dotyczy odpowiedź (domyślnie bieżące pytanie).")
    se.add_argument("--potwierdzam", action="store_true",
                    help="Ekran potwierdzenia po doborze braków: „tak”, wszystkie procesy z listy się zgadzają (od 0.1.25).")
    se.add_argument("--popraw", default=None,
                    help="Ekran potwierdzenia: numery do poprawy („3, 5” albo „wszystkie”); reszta listy się zgadza.")
    se.add_argument("--dobor-koniec", action="store_true",
                    help="Koniec doboru braków z tym, co zapisane, także gdy aplikacja nie może przeszukać plików.")
    se.add_argument("--katalog", default=str(KATALOG))
    db = sub.add_parser("dobor-zapisz", help="Zapisz odpowiedź jednego zlecenia doboru braków (JSON na wejściu, od 0.1.25).")
    db.add_argument("--folder", required=True)
    db.add_argument("--wynik", default=None)
    db.add_argument("--zlecenie", required=True)
    db.add_argument("--katalog", default=str(KATALOG))
    ka = sub.add_parser("karta", help="Zapisz zanonimizowaną kartę mapy (HTML/SVG) i podaj zdanie z linkiem do skopiowania (R3/R4).")
    ka.add_argument("--folder", required=True)
    ka.add_argument("--wynik", default=None)
    ka.add_argument("--katalog", default=str(KATALOG))
    kr = sub.add_parser("karta-roku", help="Karta „Mój rok z AI 2026”: bez --tak tylko pytanie o zgodę, nic nie czyta.")
    kr.add_argument("--tak", action="store_true", help="Właściciel odpowiedział „tak” na pytanie o statystyki.")
    kr.add_argument("--nie", action="store_true", help="Właściciel odmówił: nic nie liczę.")
    kr.add_argument("--podglad", action="store_true", help="Z --tak: sam plan karty, bez obrazu.")
    kr.add_argument("--folder", default=None, help="Z --tak: folder, w którym powstaje karty-roku/.")
    kr.add_argument("--typ", default=None)
    kr.add_argument("--wyglad", default=None)
    kr.add_argument("--forma", default=None, choices=("m", "k"))
    pf = sub.add_parser("podfoldery", help="Wykryj podfoldery firm/projektów i ich mapy Czujki, bez czytania treści plików.")
    pf.add_argument("--folder", required=True)
    pf.add_argument("--wynik", default=None)
    pf.add_argument("--katalog", default=str(KATALOG))
    ps = sub.add_parser("propozycja-spoza", help="Lista, zatwierdzenie albo odrzucenie powtarzalnego tematu spoza listy Czujki.")
    ps.add_argument("--folder", required=True)
    ps.add_argument("--wynik", default=None)
    ps.add_argument("--katalog", default=str(KATALOG))
    ps.add_argument("--lista", action="store_true", help="Wypisz propozycje nowych tematów z pytaniem do właściciela.")
    ps.add_argument("--dodaj", default=None, help="Zatwierdź propozycję (id albo nazwa) jako stały proces w PROCESY_FIRMY.md.")
    ps.add_argument("--odrzuc", default=None, help="Odrzuć propozycję (id albo nazwa), żeby nie wracała.")
    ps.add_argument("--nazwa", default="", help="Opcjonalna własna nazwa procesu przy --dodaj.")
    ps.add_argument("--wykonawca", default="", help="Opcjonalny wykonawca procesu przy --dodaj.")
    ps.add_argument("--opis", default="", help="Opcjonalny opis procesu przy --dodaj.")
    ma = sub.add_parser("mostek-akademia", help="Opcjonalna podpowiedź darmowego asystenta na Akademia.pl dla luk mapy (A28, tylko PL).")
    ma.add_argument("--folder", required=True)
    ma.add_argument("--wynik", default=None)
    ma.add_argument("--katalog", default=str(KATALOG))
    ma.add_argument("--proces", default=None, help="Opcjonalny identyfikator albo nazwa procesu do sprawdzenia.")
    ma.add_argument("--jezyk", default="pl", choices=JEZYKI_WSPIERANE)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.komenda == "mostek-akademia":
        return _komenda_mostek_akademia(args, parser)
    if args.komenda == "propozycja-spoza":
        return _komenda_propozycja_spoza(args, parser)
    if args.komenda == "podfoldery":
        return _komenda_podfoldery(args, parser)
    if args.komenda == "wywiad":
        return _komenda_wywiad(args, parser)
    if args.komenda == "zgoda-zrodla":
        return _komenda_zgoda_zrodla(args, parser)
    if args.komenda == "pomin":
        return _komenda_pomin(args, parser)
    if args.komenda == "zlacza":
        return _komenda_zlacza(args, parser)
    if args.komenda == "karta-roku":
        return _komenda_karta_roku(args, parser)
    if args.komenda == "grywalizacja":
        return _komenda_grywalizacja(args, parser)
    if args.komenda == "pytania":
        return _komenda_pytania(args, parser)
    if args.komenda == "podpowiedzi":
        return _komenda_podpowiedzi(args, parser)
    if args.komenda in ("krok", "odpowiedz", "zespol"):
        return _komendy_krok_odpowiedz_zespol(args, parser)
    try:
        katalog = wczytaj_katalog(Path(args.katalog))
        bledy = waliduj_katalog(katalog)
    except (OSError, ValueError) as exc:
        bledy = [f"nie da się wczytać katalogu: {exc.__class__.__name__}"]
    if bledy:
        print(json.dumps({"contract": CONTRACT, "status": KATALOG_NIEPOPRAWNY, "bledy": bledy}, ensure_ascii=False, indent=2))
        return 3
    if args.komenda == "karta":
        return _komenda_karta(args, parser, katalog)
    if args.komenda == "seria":
        return _komenda_seria(args, parser, katalog)
    if args.komenda == "dobor-zapisz":
        return _komenda_dobor_zapisz(args, parser, katalog)
    if args.komenda == "obszary":
        return _komenda_obszary(args, parser, katalog)
    if args.komenda in ("do-nazwania", "nazwij"):
        return _komendy_do_nazwania_nazwij(args, parser, katalog)
    if args.komenda in ("start", "pokaz", "obszar-zapisz"):
        return _komendy_start_pokaz_obszar_zapisz(args, parser, katalog)
    if args.komenda == "meldunek":
        return _komenda_meldunek(args, parser, katalog)
    if args.komenda == "zmienione":
        return _komenda_zmienione(args, parser, katalog)
    if args.komenda == "kandydaci":
        return _komenda_kandydaci(args, parser, katalog)
    if args.komenda == "narzedzia":
        return _komenda_narzedzia(args, parser, katalog)
    return _komenda_mapa(args, parser, katalog)


if __name__ == "__main__":
    sys.exit(main())
