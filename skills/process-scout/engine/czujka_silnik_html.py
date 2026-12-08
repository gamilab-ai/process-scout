"""Silnik Czujki firmy, mapa.html, Test Autobusu i zapis plików mapy.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
import czujka_postep as cp  # postęp według Octalysis z opowieścią, kopia źródła AUTOFIRMY
from czujka_silnik_podstawy import (
    bez_ogonkow, DATA_W_SCIEZCE_RE, EMAIL_RE, GRAFIKI, odmiana, procent_pl, TELEFON_RE, ZNANY,
)
from czujka_silnik_wspolne import (
    _bez_sciezki, CONTRACT_STANU, grafika_mapy, liczba_do_nazwania, liczba_spoza_katalogu, linia_do_nazwania, _mala,
    NAGLOWEK_NIE_PROWADZONYCH, NAGLOWEK_PLANOWANYCH, NAGLOWEK_RZADKICH, nie_prowadzone_mapy, nowe_procesy_odmiana,
    opisane_lacznie, PLIK_MIGAWKI, PLIK_STANU, POZIOM_W_ZDANIU, rodzaje_sladow, rozbicie_lacznie, rzadkie_mapy, _wielka,
    WSTEP_NIE_PROWADZONYCH, WSTEP_PLANOWANYCH, WSTEP_RZADKICH, zdanie_listy_mapy, zdanie_nowych, zdanie_opisanych,
    ZDANIE_PROCENTU,
)
from czujka_silnik_folder import PLIK_PRZEJRZANYCH
from czujka_silnik_krok import odpowiada_wlasciciel
from czujka_silnik_procesy import (
    MAKS_SPOZA_LISTY_NA_EKRANIE, NAGLOWEK_DO_POTWIERDZENIA, NAGLOWEK_SPOZA_LISTY, WSTEP_SPOZA_LISTY,
)
from czujka_silnik_rozmowa import grafika_karty, PLIK_DO_POKAZANIA, PLIK_KARTY, PLIK_WYWIADU, render_wywiad
from czujka_silnik_spoza import zdanie_gotowe
from czujka_silnik_wzorce import (
    archiwizuj_poprzednia_mape, automaty_obecne, podsumowanie, wczytaj_wzorce, wzorce_procesu,
)
from czujka_silnik_stan import mapa_do_pokazania_md, MASZ_JUZ_AUTOMAT, NAGLOWEK_AUTOMATYZACJI
from czujka_silnik_raport import (
    ADRES_ZROB_SWOJA, brak_krokow, CEL_MAPY, CO_TO_PROCES_MAPY, CSS_MAPY, _h, karta_mapy_html, KLASA_STANU,
    KOLEJNOSC_STANU, kopiuj_grafike_mapy, PO_CO_MAPY, pochwala_mapy, procesy_firmy_md, raport_md, _sklej, STOPKA_MAPY,
)


def stan_procesu(p: dict) -> str:
    if p.get("status") == ZNANY:
        return "opisany"
    if float(p.get("udzial") or 0) > 0:
        return "częściowo"
    return "bez opisu"


def zdanie_o_sladach(r: dict) -> str:
    czesci = []
    for klucz, formy in (("dokumenty", ("dokument", "dokumenty", "dokumentów")),
                         ("pliki_asystenta", ("plik asystenta", "pliki asystenta", "plików asystenta")),
                         ("automaty", ("automat", "automaty", "automatów")),
                         ("maile", ("mail", "maile", "maili")),
                         ("dyski", ("plik z dysku", "pliki z dysku", "plików z dysku")),
                         ("zlacza", ("wpis z programu", "wpisy z programów", "wpisów z programów"))):
        if r.get(klucz):
            czesci.append(odmiana(r[klucz], *formy))
    if r.get("rozmowa"):
        czesci.append("Twoja odpowiedź w rozmowie")
    # Test czytelnika 0.1.28 (runda 1): „Ślady: 1 automat.” nie mówiło, czego dotyczy liczba ani po co ją podano.
    return PRZED_SLADAMI + ", ".join(czesci) + "." if czesci else ""


PRZED_SLADAMI = "Gdzie Czujka widzi tę pracę: "


def _kroki_html(kroki) -> str:
    pozycje = []
    for k in kroki if isinstance(kroki, list) else []:
        if not isinstance(k, dict):
            continue
        kto, co = _bez_sciezki(k.get("kto")), _bez_sciezki(k.get("czynnosc") or k.get("co"))
        if not co:
            continue
        dokad = _bez_sciezki(k.get("dokad") or k.get("wynik"))
        pozycje.append(f"<li>{'<b>' + _h(_wielka(kto)) + '</b> ' if kto else ''}{_h(co if kto else _wielka(co))}"
                       + (f"<span class=\"dokad\">Trafia do: {_h(dokad)}</span>" if dokad else "") + "</li>")
    return "<ol class=\"kroki\">" + "".join(pozycje) + "</ol>" if pozycje else ""


def _automaty_html(automaty: list[dict], juz: list[dict] | None = None) -> str:
    if not automaty and not juz:
        return ""
    return (f"<div class=\"automat\"><p class=\"automat-tytul\">{_h(NAGLOWEK_AUTOMATYZACJI)}</p>"
            + "".join(f"<p class=\"juz\">{_h(MASZ_JUZ_AUTOMAT.format(co=_mala(w['nazwa'])))}</p>" for w in juz or [])
            + ("<ul>" if automaty else "")
            # Test czytelnika 0.1.27: nazwa i opis bez kropki zlewały się, a „Poziom: średni” nie mówił, czego dotyczy.
            + "".join(f"<li><b>{_h(w['nazwa'])}.</b> {_h(w['co_robi'])}"
                      f"<span class=\"trudnosc\">{_h(_wielka(POZIOM_W_ZDANIU.get(w.get('trudnosc'), POZIOM_W_ZDANIU['średni'])))}"
                      "</span></li>" for w in automaty)
            + ("</ul>" if automaty else "") + "</div>")


def _proces_html(p: dict, po_co: str, nazwy: dict, wczesniej: list[str], potem: list[str],
                 automaty: list[dict] | None = None, juz: list[dict] | None = None) -> str:
    stan = stan_procesu(p)
    cialo = []
    if p.get("opis"):
        cialo.append(f"<p class=\"poco\">{_h(_bez_sciezki(p['opis']))}</p>")
    kroki = _kroki_html(p.get("kroki"))
    if kroki:
        cialo.append(kroki)
    gotowe = _bez_sciezki(zdanie_gotowe(p.get("gotowe") or ""))
    if gotowe:
        cialo.append(f"<p class=\"gotowe\">{_h(gotowe)}</p>")
    if not kroki:
        cialo.append(f"<p class=\"brak-krokow\">{_h(brak_krokow(stan))}</p>")
        if po_co and stan != "opisany":
            cialo.append(f"<p class=\"poco\">{_h(po_co)}</p>")
    if wczesniej:
        cialo.append(f"<p class=\"lacznik\">Przed tym procesem: {_h(', '.join(nazwy[x] for x in wczesniej))}</p>")
    if potem:
        cialo.append(f"<p class=\"lacznik\">Potem trafia do: {_h(', '.join(nazwy[x] for x in potem))}</p>")
    if stan == "opisany":
        cialo.append(_automaty_html(automaty or [], juz))
    if p.get("do_potwierdzenia") and stan != "opisany":
        cialo.append(f"<p class=\"slady\">{_h(NAGLOWEK_DO_POTWIERDZENIA)}: "
                     f"{_h(_bez_sciezki(p['do_potwierdzenia'].get('zdanie', '')))}</p>")
    slady = zdanie_o_sladach(rodzaje_sladow(p))
    if slady:
        cialo.append(f"<p class=\"slady\">{_h(slady)}</p>")
    return (f"<details class=\"proces\" data-proces=\"{_h(p.get('id') or '')}\"><summary><span class=\"nazwa\">"
            f"{_h(_wielka(str(p.get('nazwa') or p.get('w_zdaniu') or '')))}</span>"
            f"<span class=\"stan {KLASA_STANU[stan]}\">{_h(stan)}</span></summary><div class=\"cialo\">{''.join(cialo)}</div></details>")


# Test czytelnika 0.1.28 (CZYT-0128-J149): „3 opisane z 10” obok 33% nie mówiło, skąd różnica, bo licznik pomijał proces
# opisany częściowo, który podnosi procent o swoją część.
def licznik_obszaru(o: dict) -> str:
    """Licznik obszaru na stronie mapy: nazwa obszaru, opisane do końca z wszystkich, a przy opisanych częściowo
    zdanie, że też podnoszą procent. Runda 2 testu czytelnika 0.1.28: samo „0 z 3” nie mówiło, którego obszaru dotyczy."""
    znane, wszystkie, czesciowe = int(o.get("znane") or 0), int(o.get("wszystkie") or 0), int(o.get("czesciowe") or 0)
    nazwa = str(o.get("nazwa") or "").strip()
    tekst = f"Opisane do końca{' w obszarze ' + nazwa if nazwa else ''}: {znane} z {wszystkie}."
    if czesciowe:
        tekst += f" Opisane częściowo: {czesciowe}, każdy taki proces też podnosi procent o swoją część."
    return tekst


# Test Autobusu (28.11.2026): co stanie w firmie po 2 tygodniach nieobecności właściciela, 100% lokalnie.
POWOD_AUTOBUS_WLASCICIEL_BEZ_OPISU = "Prowadzi wyłącznie właściciel i brak pełnego opisu dla zespołu."
POWOD_AUTOBUS_WLASCICIEL_Z_OPISEM = "Prowadzi wyłącznie właściciel, nikt inny nie przejmie bez pytania."
POWOD_AUTOBUS_KLUCZOWY_BEZ_OPISU = "Brak pełnego opisu dla zespołu w kluczowym obszarze firmy."
POWOD_AUTOBUS_BLOKUJE_BEZ_OPISU = "Brak pełnego opisu dla zespołu, a zależą od tego kolejne procesy."
KOMUNIKAT_AUTOBUS_ZERO = "Dobry znak: żaden kluczowy proces nie stanie od razu po Twoim wyjeździe."
_NIE_ZESPOL_AUTOBUS = frozenset({
    "klient", "automat", "asystent", "system", "sklep", "program", "narzedzie", "bot", "skrypt",
})
_STATUSY_POMIJANE_AUTOBUS = frozenset({"nie_prowadzony", "nie prowadzony", "odrzucony", "nie_dotyczy"})


def _czysta_etykieta_autobusu(tekst) -> str:
    czysta = _bez_sciezki(tekst)
    if not czysta:
        return ""
    bez_dat = DATA_W_SCIEZCE_RE.sub(" ", czysta)
    if EMAIL_RE.search(czysta) or TELEFON_RE.search(bez_dat):
        return ""
    return czysta


def _jest_automat_lub_asystent(p: dict) -> bool:
    wyk = bez_ogonkow(str(p.get("wykonawca") or "")).strip()
    if wyk in ("automat", "asystent"):
        return True
    if wyk == "czlowiek":
        return False
    opis_pl = p.get("opis_z_plikow")
    if isinstance(opis_pl, dict):
        for klucz in ("kto", "jak"):
            w = bez_ogonkow(str((opis_pl.get(klucz) or {}).get("wykonawca") or "")).strip()
            if w in ("automat", "asystent"):
                return True
    return False


def _wlasciciel_w_procesie(p: dict) -> tuple[bool, bool]:
    """Zwraca (wylaczny_wlasciciel, inna_osoba) wyłącznie z opis_z_odpowiedzi i kroków procesu."""
    opis_odp = p.get("opis_z_odpowiedzi")
    w_odp = str(opis_odp.get("wlasciciel") or "").strip() if isinstance(opis_odp, dict) else ""
    wlasciciel_odp = False
    inna_odp = False
    if w_odp:
        norm = bez_ogonkow(w_odp).strip()
        if norm == "wlasciciel firmy" or odpowiada_wlasciciel(w_odp):
            wlasciciel_odp = True
        else:
            inna_odp = True

    wlasciciel_kroki = False
    inna_kroki = False
    for krok in p.get("kroki") or []:
        if not isinstance(krok, dict):
            continue
        kto = str(krok.get("kto") or "").strip()
        if not kto:
            continue
        norm_kto = bez_ogonkow(kto).strip()
        if norm_kto == "wlasciciel firmy" or odpowiada_wlasciciel(kto):
            wlasciciel_kroki = True
        elif not any(norm_kto == s or norm_kto.startswith(s + " ") for s in _NIE_ZESPOL_AUTOBUS):
            inna_kroki = True

    inna_osoba = inna_odp or (inna_kroki and not wlasciciel_odp)
    wylaczny_wlasciciel = wlasciciel_odp or (wlasciciel_kroki and not inna_osoba)
    return wylaczny_wlasciciel, inna_osoba


def ocen_test_autobusu(mapa: dict) -> dict:
    """Deterministyczna ocena ryzyka 2 tygodni nieobecności właściciela na już policzonych polach mapy."""
    mapa = mapa if isinstance(mapa, dict) else {}
    obszary_pokr = (mapa.get("pokrycie") or {}).get("obszary") or {}
    nazwy_obszarow = {
        str(oid): _czysta_etykieta_autobusu(o.get("nazwa")) or str(oid)
        for oid, o in obszary_pokr.items()
        if isinstance(o, dict) and o.get("nazwa")
    }
    nie_prowadzone_nazwy = {
        bez_ogonkow(str(n))
        for n in ((mapa.get("nastepny_krok") or {}).get("nie_dotyczy") or [])
        if isinstance(n, str) and n.strip()
    }
    nie_prowadzone_nazwy |= {
        bez_ogonkow(str(x.get("nazwa") or ""))
        for x in (mapa.get("nie_prowadzone") or [])
        if isinstance(x, dict) and x.get("nazwa")
    }

    aktywne: list[dict] = []
    po_id: dict[str, dict] = {}
    nazwy_procesow: dict[str, str] = {}
    for p in mapa.get("procesy") or []:
        if not isinstance(p, dict):
            continue
        pid = str(p.get("id") or "").strip()
        if not pid:
            continue
        if p.get("odrzucony_przez_obszar") or p.get("nie_prowadzony"):
            continue
        if bez_ogonkow(str(p.get("status") or "")).strip() in _STATUSY_POMIJANE_AUTOBUS:
            continue
        nazwa_raw = str(p.get("nazwa") or p.get("w_zdaniu") or "").strip()
        if nazwa_raw and bez_ogonkow(nazwa_raw) in nie_prowadzone_nazwy:
            continue
        nazwa = _czysta_etykieta_autobusu(nazwa_raw)
        if not nazwa:
            continue
        aktywne.append(p)
        po_id[pid] = p
        nazwy_procesow[pid] = _wielka(nazwa)

    sasiedzi: dict[str, list[str]] = {}
    for pw in mapa.get("powiazania") or []:
        if not isinstance(pw, dict):
            continue
        z_id = str(pw.get("z") or "").strip()
        do_id = str(pw.get("do") or "").strip()
        if z_id and do_id and z_id != do_id and z_id in po_id and do_id in po_id:
            lista_do = sasiedzi.setdefault(z_id, [])
            if do_id not in lista_do:
                lista_do.append(do_id)
    for z_id in sasiedzi:
        sasiedzi[z_id].sort(key=lambda pid: (bez_ogonkow(nazwy_procesow[pid]), pid))

    def zalezne_dalej(start_id: str) -> list[str]:
        odwiedzone = {start_id}
        kolejka = list(sasiedzi.get(start_id, ()))
        wynik_nazw: list[str] = []
        idx = 0
        while idx < len(kolejka):
            cid = kolejka[idx]
            idx += 1
            if cid in odwiedzone:
                continue
            odwiedzone.add(cid)
            nazwa_c = nazwy_procesow.get(cid, "")
            if nazwa_c and nazwa_c not in wynik_nazw:
                wynik_nazw.append(nazwa_c)
            for nast in sasiedzi.get(cid, ()):
                if nast not in odwiedzone:
                    kolejka.append(nast)
        return wynik_nazw

    stanie = 0
    zwolni = 0
    pojdzie = 0
    krytyczne_robocze: list[tuple[tuple, dict]] = []

    for p in aktywne:
        pid = str(p["id"]).strip()
        nazwa = nazwy_procesow[pid]
        obszar_id = str(p.get("obszar") or "").strip()
        obszar = nazwy_obszarow.get(obszar_id) or _czysta_etykieta_autobusu(obszar_id) or obszar_id
        kluczowy = bool(p.get("kluczowy_na_start"))
        pelny_opis = p.get("status") == ZNANY
        wyk = bez_ogonkow(str(p.get("wykonawca") or "")).strip()
        jest_auto = _jest_automat_lub_asystent(p)
        wylaczny_wlasciciel, inna_osoba = _wlasciciel_w_procesie(p)
        blokuje = zalezne_dalej(pid)

        if jest_auto:
            pojdzie += 1
            continue

        if (kluczowy or bool(blokuje)) and (wylaczny_wlasciciel or not pelny_opis):
            stanie += 1
            if wylaczny_wlasciciel and not pelny_opis:
                powod = POWOD_AUTOBUS_WLASCICIEL_BEZ_OPISU
            elif wylaczny_wlasciciel:
                powod = POWOD_AUTOBUS_WLASCICIEL_Z_OPISEM
            elif blokuje and not kluczowy:
                powod = POWOD_AUTOBUS_BLOKUJE_BEZ_OPISU
            else:
                powod = POWOD_AUTOBUS_KLUCZOWY_BEZ_OPISU
            wpis = {
                "id": pid,
                "nazwa": nazwa,
                "obszar": obszar,
                "powod": powod,
                "blokuje": blokuje,
                "blokuje_liczba": len(blokuje),
            }
            klucz_sort = (-len(blokuje), not kluczowy, bez_ogonkow(nazwa), pid)
            krytyczne_robocze.append((klucz_sort, wpis))
        elif not pelny_opis or wylaczny_wlasciciel or (wyk == "czlowiek" and not inna_osoba):
            zwolni += 1
        else:
            pojdzie += 1

    krytyczne_robocze.sort(key=lambda para: para[0])
    return {
        "stanie_od_razu": stanie,
        "zwolni": zwolni,
        "pojdzie_bez_ciebie": pojdzie,
        "razem": stanie + zwolni + pojdzie,
        "krytyczne": [wpis for _, wpis in krytyczne_robocze],
    }


def _test_autobusu_html(wynik: dict) -> str:
    """Sekcja widoku „Test Autobusu: znikasz na 2 tygodnie” w 100% czystym HTML i CSS."""
    stanie = int(wynik.get("stanie_od_razu") or 0)
    zwolni = int(wynik.get("zwolni") or 0)
    pojdzie = int(wynik.get("pojdzie_bez_ciebie") or 0)
    razem = int(wynik.get("razem") or (stanie + zwolni + pojdzie))
    krytyczne = [x for x in (wynik.get("krytyczne") or []) if isinstance(x, dict)]
    odniesienie = f"z {razem} procesów na mapie"
    wstep = (
        f"Sprawdzenie dla {odmiana(razem, 'aktywnego procesu', 'aktywnych procesów', 'aktywnych procesów')} "
        "z Twojej mapy: co zatrzyma się bez Ciebie, co zwolni, a co pójdzie dalej samodzielnie."
    )
    czesci = [
        '<section class="widok-panel widok-autobus autobus-sekcja" aria-label="Test Autobusu: znikasz na 2 tygodnie">',
        "<h2>Test Autobusu: znikasz na 2 tygodnie</h2>",
        f'<p class="autobus-wstep">{_h(wstep)}</p>',
        '<ul class="autobus-liczby">',
        f'<li class="autobus-stanie"><b>{stanie}</b> Stanie od razu ({_h(odniesienie)})</li>',
        f'<li><b>{zwolni}</b> Zwolni bez Ciebie ({_h(odniesienie)})</li>',
        f'<li><b>{pojdzie}</b> Pójdzie bez Ciebie ({_h(odniesienie)})</li>',
        "</ul>",
    ]
    if krytyczne:
        czesci.append(f'<h3 class="autobus-podtytul">Stanie od razu po Twoim wyjeździe ({len(krytyczne)})</h3>')
        czesci.append('<ul class="autobus-lista">')
        for item in krytyczne:
            nazwa = _czysta_etykieta_autobusu(item.get("nazwa"))
            if not nazwa:
                continue
            obszar = _czysta_etykieta_autobusu(item.get("obszar"))
            powod = _czysta_etykieta_autobusu(item.get("powod")) or POWOD_AUTOBUS_KLUCZOWY_BEZ_OPISU
            blokuje = [b for b in (_czysta_etykieta_autobusu(x) for x in (item.get("blokuje") or [])) if b]
            czesci.append(
                '<li class="autobus-karta">'
                f'<div class="autobus-naglowek"><span class="autobus-nazwa">{_h(nazwa)}</span>'
                + (f'<span class="autobus-obszar">{_h(obszar)}</span>' if obszar else "")
                + "</div>"
                f'<p class="autobus-powod">{_h(powod)}</p>'
                + (f'<p class="autobus-blokuje">Przez to stanie też: {_h(", ".join(blokuje))}.</p>' if blokuje else "")
                + "</li>"
            )
        czesci.append("</ul>")
    else:
        czesci.append(f'<p class="autobus-ok">{_h(KOMUNIKAT_AUTOBUS_ZERO)}</p>')
    czesci.append("</section>")
    return "".join(czesci)


def mapa_html(mapa: dict, katalog: dict | None = None, grafika: str | None = None, wzorce: dict | None = None) -> str:
    """Lokalna strona mapy w folderze wyniku. Bez skryptów i bez sieci; grafika z podfolderu `grafiki/`."""
    katalog = katalog or {}
    wzorce = wczytaj_wzorce() if wzorce is None else wzorce
    p = mapa["pokrycie"]
    procesy = mapa.get("procesy") or []
    spoza = [x for x in mapa.get("procesy_spoza_katalogu") or [] if isinstance(x, dict) and (x.get("nazwa") or x.get("w_zdaniu"))]
    nazwy = {x["id"]: _wielka(x["nazwa"]) for x in procesy if x.get("id") and x.get("nazwa")}
    po_co = {x["id"]: str(x.get("po_co") or "").strip() for x in katalog.get("procesy") or []}
    opis_obszaru = {o["id"]: o.get("opis", "") for o in katalog.get("obszary") or []}
    wczesniej, potem = {}, {}
    for pw in mapa.get("powiazania") or []:
        if pw.get("z") in nazwy and pw.get("do") in nazwy:
            potem.setdefault(pw["z"], []).append(pw["do"])
            wczesniej.setdefault(pw["do"], []).append(pw["z"])
    grafika = grafika_mapy(p["procent"]) if grafika is None else grafika
    data = ".".join(reversed(str(mapa.get("data", "")).split("-")))
    czesciowe = int(p.get("czesciowe") or 0)
    bez_opisu = max(0, int(p.get("slady") or 0) - czesciowe) + int(p.get("nieznane") or 0)
    wszystkie = p["wszystkie"]
    # Każdy kafelek mówi, czego dotyczy liczba (test czytelnika, Mirek 20.10.2026): trzy pierwsze o liście Czujki,
    # czwarty o nowych procesach, których Czujka wcześniej nie znała.
    liczby = [(p["znane"], "z listy Czujki opisane do końca"), (czesciowe, "z listy Czujki opisane częściowo"),
              (bez_opisu, "z listy Czujki jeszcze bez opisu")]
    if spoza or liczba_do_nazwania(mapa):
        liczby.append((liczba_spoza_katalogu(mapa), nowe_procesy_odmiana(liczba_spoza_katalogu(mapa))))
    zdanie = f"{zdanie_listy_mapy(mapa)} {zdanie_opisanych(p['znane'])}." + (f" {ZDANIE_PROCENTU}" if czesciowe else "")
    nowe = zdanie_nowych(mapa)
    if p["znane"] == 0 and (mapa.get("rozmowa_startowa") or {}).get("wiem_z_rozmowy"):
        # Mapa z rozmowy startowej: zdanie o liście zostaje, bo kafelki mówią „z listy Czujki” (recenzja 0.1.26).
        zdanie = f"{zdanie_listy_mapy(mapa)} {podsumowanie(mapa)}"
    out = [f"<section class=\"hero{'' if grafika else ' bez-grafiki'}\"><div class=\"hero-tekst\">",
           f"<p class=\"etykieta\">Czujka firmy, mapa procesów z {_h(data)}</p>",
           f"<p class=\"brawo\">{_h(pochwala_mapy(p['procent']))}</p>",
           # Test czytelnika 0.1.27 (CZYT-0127-J009): karta pokazywała „12 %”, a mapa do pokazania 11,7%, więc
           # wyglądało to na dwa różne wyniki. Karta i kafelki obszarów mają ten sam zapis co reszta ekranów.
           f"<p class=\"procent\">{procent_pl(p['procent'])[:-1]}<span>%</span></p>",
           # Test czytelnika 20.10.2026: bez rozbicia nie było widać, że łącznie to opisane z listy i nowe.
           f"<p class=\"lacznie\">listy Czujki, a opisanych procesów łącznie: <b>{opisane_lacznie(mapa)}</b>"
           + rozbicie_lacznie(mapa)
           + "</p>",
           f"<p class=\"zdanie o-liscie\">{_h(zdanie)}</p>",
           *([f"<p class=\"zdanie o-liscie nowe\">{_h(nowe)}</p>"] if nowe else []),
           # Trzy liczby stoją w jednym rzędzie także na telefonie; cztery w dwóch rzędach po dwie, bez sieroty.
           f"<ul class=\"liczby{' cztery' if len(liczby) == 4 else ''}\" style=\"--kolumny:{len(liczby)}\">"
           + "".join(f"<li><b>{n}</b> {_h(opis)}</li>" for n, opis in liczby) + "</ul>",
           f"<p class=\"co-to\">{_h(CO_TO_PROCES_MAPY)}</p>",
           f"<p class=\"cel\">{_h(CEL_MAPY)}</p>",
           # Strona działa bez sieci i bez linków; adres jako tekst, bo ludzie udostępniają zrzut tej karty.
           f"<p class=\"zrob-swoja\">Zrób mapę swojej firmy za darmo: <b>{ADRES_ZROB_SWOJA}</b></p></div>"]
    if grafika:
        out.append(f"<figure class=\"hero-grafika\"><img src=\"grafiki/{_h(grafika)}\" "
                   "alt=\"Gami i piesek Czujka nad mapą firmy\" width=\"900\" height=\"600\"></figure>")
    out.append("</section>")
    ma_test_autobusu = mapa.get("jezyk", "pl") == "pl"
    if ma_test_autobusu:
        wynik_autobusu = mapa.get("test_autobusu")
        if not isinstance(wynik_autobusu, dict):
            wynik_autobusu = ocen_test_autobusu(mapa)
        out.append(
            '<div class="widoki">'
            '<input type="radio" id="widok-mapa" name="widok-mapy" class="widok-radio" checked>'
            '<input type="radio" id="widok-autobus" name="widok-mapy" class="widok-radio">'
            '<div class="widok-przelacznik" role="tablist" aria-label="Widok mapy firmy">'
            '<label for="widok-mapa" class="widok-zakladka widok-zakladka-mapa">Cała mapa firmy</label>'
            '<label for="widok-autobus" class="widok-zakladka widok-zakladka-autobus">'
            'Test Autobusu: znikasz na 2 tygodnie</label>'
            '</div>'
            '<div class="widok-panel widok-mapa">'
        )
    out.append("<section class=\"poco-sekcja\"><h2>Po co to robimy</h2><div>"
               + "".join(f"<p>{_h(z)}</p>" for z in PO_CO_MAPY) + "</div></section>")
    out.append("<h2 class=\"tytul-sekcji\">Obszary firmy</h2>"
               "<p class=\"podtytul\">Kliknij proces, żeby zobaczyć, jak dziś przebiega.</p><div class=\"obszary\">")
    for oid, o in p["obszary"].items():
        w_obszarze = sorted((x for x in procesy if x.get("obszar") == oid), key=lambda x: KOLEJNOSC_STANU[stan_procesu(x)])
        out.append(f"<section class=\"obszar\" data-obszar=\"{_h(oid)}\"><header><h3>{_h(o['nazwa'])}</h3>"
                   f"<span class=\"proc\">{procent_pl(o['procent'])}</span></header>"
                   + (f"<p class=\"opis\">{_h(opis_obszaru[oid])}</p>" if opis_obszaru.get(oid) else "")
                   + f"<div class=\"pasek\" role=\"img\" aria-label=\"{_h(o['nazwa'])}: {_h(procent_pl(o['procent']))}\">"
                   f"<i style=\"width:{o['procent']}%\"></i></div>"
                   f"<p class=\"licznik\">{_h(licznik_obszaru(o))}</p>"
                   "<div class=\"lista\">"
                   + "".join(_proces_html(x, po_co.get(x["id"], ""), nazwy, wczesniej.get(x["id"], []), potem.get(x["id"], []),
                                          wzorce_procesu(x, wzorce, procesy=procesy), automaty_obecne(x, wzorce))
                             for x in w_obszarze)
                   + "</div></section>")
    out.append("</div>")
    if spoza or liczba_do_nazwania(mapa):
        reszta_spoza = liczba_spoza_katalogu(mapa) - liczba_do_nazwania(mapa) - MAKS_SPOZA_LISTY_NA_EKRANIE
        out.append(f"<section class=\"spoza\"><header><h2>{_h(NAGLOWEK_SPOZA_LISTY)}</h2></header>"
                   f"<p class=\"opis\">{_h(WSTEP_SPOZA_LISTY)}</p><div class=\"lista\">"
                   + "".join(_proces_html(x, "", nazwy, [], []) for x in spoza[:MAKS_SPOZA_LISTY_NA_EKRANIE]) + "</div>"
                   + (f"<p class=\"opis\">I jeszcze {reszta_spoza}, wszystkie są w PROCESY_FIRMY.md.</p>" if reszta_spoza > 0 else "")
                   + (f"<p class=\"opis\">{_h(linia_do_nazwania(mapa))}</p>" if linia_do_nazwania(mapa) else "")
                   + "</section>")
    if mapa.get("rzadkie"):
        out.append(f"<section class=\"spoza rzadkie\"><header><h2>{_h(NAGLOWEK_RZADKICH)}</h2></header>"
                   f"<p class=\"opis\">{_h(WSTEP_RZADKICH)}</p><ul class=\"rzadkie-lista\">"
                   + "".join(f"<li><b>{_h(_wielka(x['w_zdaniu']))}</b>: „{_h(x['slowa'])}”</li>" for x in mapa["rzadkie"])
                   + "</ul></section>")
    for naglowek, wstep, nazwy in ((NAGLOWEK_PLANOWANYCH, WSTEP_PLANOWANYCH,
                                    [nk.co_w_zdaniu(x) for x in mapa.get("procesy") or [] if x.get("planowany")]),
                                   (NAGLOWEK_NIE_PROWADZONYCH, WSTEP_NIE_PROWADZONYCH,
                                    [x["w_zdaniu"] for x in mapa.get("nie_prowadzone") or []])):
        if nazwy:
            out.append(f"<section class=\"spoza rzadkie\"><header><h2>{_h(naglowek)}</h2></header>"
                       f"<p class=\"opis\">{_h(wstep)}</p><ul class=\"rzadkie-lista\">"
                       + "".join(f"<li><b>{_h(_wielka(n))}</b></li>" for n in nazwy) + "</ul></section>")
    if ma_test_autobusu:
        out.append("</div>")
        out.append(_test_autobusu_html(wynik_autobusu))
        out.append("</div>")
    out.append(f"<footer><p>{_h(STOPKA_MAPY)}</p><p>Przejrzane pliki: {mapa.get('przejrzane_lacznie') or mapa.get('przejrzane_pliki', 0)}, tylko odczyt, "
               "nic nie wyszło poza ten komputer.</p></footer>")
    tresc = re.sub(r">([^<]+)<", lambda m: ">" + _sklej(m.group(1)) + "<", "".join(out))
    return ("<!doctype html><html lang=\"pl\"><head><meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>Mapa procesów firmy</title><style>{CSS_MAPY}</style></head><body><main>\n"
            + tresc + "\n</main></body></html>\n")


def postep_mapy(mapa: dict, folder_wyniku: Path, kroki: list[dict], wpisy: list[dict], *,
                w_trakcie: bool = False) -> dict:
    """Postęp według Octalysis i rozdział opowieści po mapie. Jedyne zapisy: `postep.json`
    i potrzebne grafiki w `grafiki/` folderu wyniku. Wyłączona grywalizacja nic nie liczy."""
    dzis = datetime.strptime(mapa["data"], "%Y-%m-%d").date()
    postep, stan = cp.oblicz(mapa["pokrycie"], mapa.get("procesy") or [], kroki, wpisy, cp.wczytaj(folder_wyniku),
                             dzis, w_trakcie=w_trakcie)
    cp.kopiuj_grafiki(postep, GRAFIKI, folder_wyniku)
    if postep.get("wlaczona"):
        cp.zapisz(folder_wyniku, stan)
    return postep


def zapisz(mapa: dict, katalog: dict, folder_wyniku: Path, pamiec: list[dict] | None = None,
           wywiad: dict | None = None, *, w_trakcie: bool = False) -> list[str]:
    folder_wyniku.mkdir(parents=True, exist_ok=True)
    archiwizuj_poprzednia_mape(folder_wyniku)
    kroki = (mapa.get("nastepny_krok") or {}).get("kroki") or []
    stan = mapa.pop("_stan", None)
    mapa["rzadkie"] = rzadkie_mapy(katalog, pamiec or [])
    mapa["nie_prowadzone"] = nie_prowadzone_mapy(katalog, mapa)
    wpisy = nk.scal_pamiec(pamiec or [], kroki, mapa["data"])
    mapa["postep"] = postep_mapy(mapa, folder_wyniku, kroki, wpisy, w_trakcie=w_trakcie)
    pliki = {
        "mapa.json": json.dumps(mapa, ensure_ascii=False, indent=2) + "\n",
        "PROCESY_FIRMY.md": procesy_firmy_md(mapa, katalog),
        "MAPA_FIRMY.md": raport_md({**mapa, "_pamiec": pamiec or []}),
        PLIK_DO_POKAZANIA: mapa_do_pokazania_md(mapa, katalog),
        PLIK_KARTY: karta_mapy_html(mapa, katalog, grafika_karty(mapa["pokrycie"]["procent"])),
        nk.PLIK_PAMIECI: nk.render_pamiec(wpisy),
        "mapa.html": mapa_html(mapa, katalog, kopiuj_grafike_mapy(grafika_mapy(mapa["pokrycie"]["procent"]), folder_wyniku)),
    }
    if wywiad and wywiad.get("data"):
        pliki[PLIK_WYWIADU] = render_wywiad(wywiad)
    if stan is not None:
        pliki[PLIK_STANU] = json.dumps({"contract": CONTRACT_STANU, **{k: v for k, v in stan.items() if k != "contract"}},
                                       ensure_ascii=False, indent=2) + "\n"
    migawka = mapa.pop("_pliki_mapy", None)
    if migawka is not None:
        pliki[PLIK_MIGAWKI] = json.dumps(migawka, ensure_ascii=False) + "\n"
    przejrzane = mapa.pop("_przejrzane", None)
    if przejrzane is not None:
        pliki[PLIK_PRZEJRZANYCH] = json.dumps(przejrzane, ensure_ascii=False) + "\n"
    for nazwa, tresc in pliki.items():
        (folder_wyniku / nazwa).write_text(tresc, encoding="utf-8")
    if (folder_wyniku / cp.PLIK_POSTEPU).is_file():
        pliki[cp.PLIK_POSTEPU] = ""
    return sorted(pliki)
