"""Silnik Czujki firmy, PROCESY_FIRMY.md, raport mapy i karta mapy do udostępnienia.

Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import base64
import html
import re
import shutil
from pathlib import Path

import czujka_nastepny_krok as nk  # pętla następnego kroku, kopia źródła AUTOFIRMY
import czujka_postep as cp  # postęp według Octalysis z opowieścią, kopia źródła AUTOFIRMY
from czujka_silnik_podstawy import GRAFIKI, odmiana, procent_pl, wersja_skilla
from czujka_silnik_wspolne import (
    bez_opisu, liczba_do_nazwania, liczba_spoza_katalogu, linia_do_nazwania, _mala, NAGLOWEK_NIE_PROWADZONYCH,
    NAGLOWEK_OPCJI, NAGLOWEK_PLANOWANYCH, NAGLOWEK_RZADKICH, nowe_procesy_odmiana, opisane_lacznie, rozbicie_lacznie,
    TABELA_OBSZAROW, _wielka, wiersz_obszaru, WSTEP_NIE_PROWADZONYCH, WSTEP_PLANOWANYCH, WSTEP_RZADKICH,
    WYSTARCZY_NUMER, ZDANIE_PO_CO, ZDANIE_PROCENTU, zdjete_z_procentu,
)
from czujka_silnik_krok import lista_czynnosci
from czujka_silnik_procesy import (
    MAKS_SPOZA_LISTY_NA_EKRANIE, NAGLOWEK_DO_POTWIERDZENIA, NAGLOWEK_NIEWIDOCZNYCH, NAGLOWEK_SPOZA_LISTY,
    PIERWSZY_KROK_POMIARU, tytul_miejsca, WSTEP_DO_POTWIERDZENIA, WSTEP_NIEWIDOCZNYCH, WSTEP_SPOZA_LISTY,
)
from czujka_silnik_rozmowa import ETYKIETA_BEZ_OPISU, grafika_karty, PLIK_DO_POKAZANIA, szkielet_posta_karty
from czujka_silnik_spoza import gotowe_dla_agentow
from czujka_silnik_wzorce import automaty_obecne, podsumowanie, wczytaj_wzorce, wzorce_procesu
from czujka_silnik_stan import MASZ_JUZ_AUTOMAT, NAGLOWEK_AUTOMATYZACJI


def linie_automatyzacji_md(p: dict, wzorce: dict | None, procesy: list[dict] | None = None) -> list[str]:
    """„Co można zautomatyzować” przy procesie opisanym do końca; bez wzorca nie ma ani nagłówka, ani pustej linii.
    Automat, który firma już ma, stoi jako „Masz już automat”, a pod nim kolejny wzorzec, jeśli jest."""
    automaty, juz = wzorce_procesu(p, wzorce, procesy=procesy), automaty_obecne(p, wzorce)
    if not automaty and not juz:
        return []
    return [f"- **{NAGLOWEK_AUTOMATYZACJI}:**"] + [
        f"  - {MASZ_JUZ_AUTOMAT.format(co=_mala(w['nazwa']))}" for w in juz] + [
        f"  - {w['nazwa']} (poziom: {w.get('trudnosc', 'średni')}). {w['co_robi']}"
        + (f" Potrzebne: {', '.join(w['potrzebne'])}." if w.get("potrzebne") else "") for w in automaty]


def procesy_firmy_md(mapa: dict, katalog: dict, wzorce: dict | None = None) -> str:
    wzorce = wczytaj_wzorce() if wzorce is None else wzorce
    pola = katalog["pola_opisu_procesu"]
    obszary = {o["id"]: o["nazwa"] for o in katalog["obszary"]}
    rodzaje = {r["id"]: r["nazwa"] for r in katalog["rodzaje_narzedzi"]}
    p = mapa["pokrycie"]
    out = [
        "# Procesy firmy",
        "",
        f"> Plik dla agentów AI w tej firmie. Przygotowała go Czujka firmy {mapa['data']} z plików tego folderu, tylko odczytem.",
        f"> {podsumowanie(mapa)}",
        "> Proces ze statusem „znany” ma plik opisu. Pozostałe mają pola do uzupełnienia; agent pyta człowieka, zanim przejmie taki proces.",
        f"> {CO_TO_PROCES_PLIK}",
        "",
        "## Następny krok",
        "",
        "Najwyżej trzy kroki, pierwszy jest najważniejszy. Odpowiedzi trafiają do `ODPOWIEDZI.md` w tym folderze "
        "i przy następnej mapie dokładają się do pokrycia.",
        "",
        *kroki_dla_wlasciciela((mapa.get("nastepny_krok") or {}).get("kroki") or []),
    ]
    for oid, onazwa in obszary.items():
        lista = [x for x in mapa["procesy"] if x["obszar"] == oid]
        if not lista:
            continue
        out += [f"## {onazwa}", ""]
        for x in lista:
            out.append(f"### {x['nazwa']}")
            out.append(f"- **Status:** {x['status']}, poziom dojrzałości {x['poziom_dojrzalosci']} z 5")
            if x["plik_opisu"]:
                out.append(f"- **Opis:** `{x['plik_opisu']}`")
            if x.get("opis_z_plikow"):
                nazwy_sygn = {"kto": "kto", "jak": "jak", "wynik": "po czym widać, że gotowe", "wejscie": "od czego się zaczyna"}
                out.append("- **Znalezione w plikach:** " + ", ".join(
                    f"{nazwy_sygn[k]} `{v['dowod']}`" for k, v in x["opis_z_plikow"].items() if k in nazwy_sygn)
                    + (f"; robi to: {x['wykonawca']}" if x.get("wykonawca") else ""))
            if x.get("potwierdzone_z_plikow"):
                out.append("- **Znalezione w plikach, potwierdzone przez Ciebie:** " + ", ".join(
                    f"{nk.NAZWY_POL.get(k, k)} `{v['dowod']}`" + (f" ({v['data']})" if v.get("data") else "")
                    for k, v in x["potwierdzone_z_plikow"].items()))
            if x.get("pola_z_odpowiedzi"):
                out.append("- **Z Twoich odpowiedzi:** " + ", ".join(nk.NAZWY_POL[k] for k in x["pola_z_odpowiedzi"])
                           + f", zapisane w `{nk.PLIK_PAMIECI}`")
            elif x["dowody"]:
                out.append(f"- **Ślady:** " + ", ".join(f"`{d}`" for d in x["dowody"]))
            for pole in pola:
                if (x.get("opis_z_odpowiedzi") or {}).get(pole["klucz"]):
                    wartosc = f"{x['opis_z_odpowiedzi'][pole['klucz']]} (z Twojej odpowiedzi w `{nk.PLIK_PAMIECI}`)"
                elif pole["klucz"] in (x.get("pola_z_odpowiedzi") or []):
                    wartosc = f"z Twojej odpowiedzi w `{nk.PLIK_PAMIECI}`"
                elif pole["klucz"] in x["pola_opisu"]:
                    wartosc = f"opisane w `{x['plik_opisu']}`"
                elif pole["klucz"] == "wlasciciel":
                    wartosc = f"do uzupełnienia (w podobnych firmach: {x['typowy_wlasciciel']})"
                elif pole["klucz"] == "wejscie":
                    wartosc = f"do uzupełnienia (zwykle: {x['wejscie']})"
                elif pole["klucz"] == "wyjscie":
                    wartosc = f"do uzupełnienia (zwykle: {x['wyjscie']})"
                elif pole["klucz"] == "narzedzia" and x["rodzaje_tropow"]:
                    wartosc = "do uzupełnienia (ślady zwykle w: " + ", ".join(rodzaje.get(r, r) for r in x["rodzaje_tropow"]) + ")"
                else:
                    wartosc = f"do uzupełnienia. {pole['pytanie'].replace('{co}', nk.co_w_zdaniu(x))}"
                out.append(f"- **{pole['nazwa']}:** {wartosc}")
            out += linie_automatyzacji_md(x, wzorce, mapa.get("procesy") or [])
            out.append("")
    spoza = mapa.get("procesy_spoza_katalogu") or []
    if spoza or liczba_do_nazwania(mapa):
        out += [f"## {NAGLOWEK_SPOZA_LISTY}", "", WSTEP_SPOZA_LISTY, ""]
        for x in spoza:
            out += [f"### {_wielka(x['nazwa'])}", f"- **Skąd to wiem:** `{x['dowod']}`"
                    + (f" ({x['rodzaj']})" if x.get("rodzaj") else " (przeszukanie obszarów)")]
            if x.get("potwierdzony_przez_wlasciciela"):
                out.append("- **Potwierdzony przez właściciela:** tak (stały proces na mapie)")
            if x.get("opis") and x.get("potwierdzony_przez_wlasciciela"):
                out.append(f"- **Opis:** {x['opis']}")
            if x.get("wykonawca"):
                out.append(f"- **Robi to:** {x['wykonawca']}")
            kroki_x = [str(k.get("czynnosc") or "") for k in x.get("kroki") or [] if isinstance(k, dict) and k.get("czynnosc")]
            if kroki_x:
                out.append("- **Jak przebiega:** " + " ".join(f"{n}. {k}" for n, k in enumerate(kroki_x, start=1)))
            if gotowe_dla_agentow(x.get("gotowe")):
                out.append(f"- **Po czym widać, że gotowe:** {gotowe_dla_agentow(x['gotowe'])}")
            out.append("")
        reszta = liczba_spoza_katalogu(mapa) - liczba_do_nazwania(mapa) - len(spoza)
        if reszta > 0:
            out += [f"I jeszcze {reszta} poza tym plikiem; zobaczysz je przy kolejnej mapie.", ""]
        if linia_do_nazwania(mapa):
            out += [linia_do_nazwania(mapa), ""]
    if mapa.get("rzadkie"):
        out += ["## Sytuacje rzadkie, opisane słowami właściciela", "",
                "Te sytuacje zdarzają się w firmie rzadko. Właściciel opisał je własnymi słowami; Czujka nie liczy ich "
                "do procentu i o nie nie pyta. Zanim przejmiesz taką sprawę, zapytaj człowieka.", ""]
        for x in mapa["rzadkie"]:
            out += [f"### {x['nazwa']}",
                    f"- **Słowa właściciela:** „{x['slowa']}” (odpowiedź w `{nk.PLIK_PAMIECI}`"
                    + (f", {x['data']})" if x.get("data") else ")")]
            out += [f"- **{etykieta}:** {x[klucz]}" for klucz, etykieta in (("kto", "Kto"), ("jak", "Jak")) if x.get(klucz)]
            out.append("")
    out += ["## Narzędzia firmy", ""]
    if mapa["narzedzia"]:
        for n in mapa["narzedzia"]:
            out.append(f"- {n['nazwa']} (warstwa dostępu {n['warstwa']}), Czujka nie ma jeszcze odczytu")
    else:
        out.append("- Właściciel nie wskazał jeszcze narzędzi.")
    for nazwa in mapa["narzedzia_spoza_katalogu"]:
        out.append(f"- {nazwa}: narzędzie, którego Czujka wcześniej nie znała, bez opisu")
    out.append("")
    return "\n".join(out)


def opcje_md(mapa: dict) -> list[str]:
    """Opcje „Gdzie szukamy dalej?” w pliku mapy, z gotową wiadomością i opisem podłączenia."""
    kroki = {k["id"]: k for k in (mapa.get("nastepny_krok") or {}).get("kroki") or []}
    out = []
    for o in mapa.get("gdzie_szukamy_dalej") or []:
        out.append(f"{o['numer']}. {o['tekst']}")
        krok = kroki.get(o.get("id") or "")
        if krok and krok.get("wiadomosc"):
            out.append("   Wiadomość do wysłania:")
            out += [f"   > {linia}" for linia in krok["wiadomosc"].splitlines()]
        for s in (krok or {}).get("szkice") or []:
            nazwa = nk.NAZWY_POL.get(s.get("pole"), s.get("nazwa", ""))
            out.append(f"   - {_wielka(nazwa)}: {s['tresc']} Z pliku: `{s['dowod']}`")
        if o.get("podlaczenie"):
            out.append(f"   W Claude: {o['podlaczenie']['claude']}")
            out.append(f"   W Codexie: {o['podlaczenie']['codex']}")
    return out + ["", WYSTARCZY_NUMER, ""] if out else ["Na razie nic nie czeka.", ""]


def kroki_dla_wlasciciela(kroki: list[dict]) -> list[str]:
    """Sekcja „Następny krok” ze wspólnego silnika bez identyfikatorów kroków: identyfikator zna
    asystent z wyniku JSON, właściciel widzi tylko zdanie, wiadomość i dowód po ludzku."""
    out = []
    for linia in nk.kroki_md(kroki):
        if linia.lstrip().startswith("- Identyfikator kroku:"):
            continue
        if "Skąd to wiem:" in linia and IDENTYFIKATOR_KROKU_RE.search(linia):
            linia = linia.split("Skąd to wiem:")[0] + "Skąd to wiem: z Twoich odpowiedzi w ODPOWIEDZI.md"
        out.append(IDENTYFIKATOR_KROKU_RE.sub("", linia))
    return out


IDENTYFIKATOR_KROKU_RE = re.compile(r",?\s*`?K-[0-9a-f]{6,}`?")


def _rozmowa_md(mapa: dict) -> list[str]:
    rozmowa = mapa.get("rozmowa_startowa") or {}
    if not (rozmowa.get("wiem_z_rozmowy") or rozmowa.get("do_potwierdzenia")):
        return []
    out = ["## Co wiem z rozmowy startowej", ""]
    if mapa["przejrzane_pliki"] == 0:
        out += ["Folder nie ma jeszcze plików o procesach, więc ta mapa stoi na rozmowie startowej i katalogu tropów.", ""]
    for w in rozmowa.get("wiem_z_rozmowy") or []:
        co = w.get("w_zdaniu") or w["proces"]
        out.append(f"- {co[:1].upper() + co[1:]}: z rozmowy („{', '.join(w['skad'])}”), do potwierdzenia.")
    dp = rozmowa.get("do_potwierdzenia") or []
    if dp:
        out += ["", "Do potwierdzenia, bo zwykle żyją w Twoich narzędziach:"]
        out += [f"- {x['proces']} ({', '.join(x['narzedzia'])})" for x in dp[:8]]
        if len(dp) > 8:
            out.append(f"- i jeszcze {odmiana(len(dp) - 8, 'proces', 'procesy', 'procesów')}")
    return out + [""]


def raport_md(mapa: dict) -> str:
    p = mapa["pokrycie"]
    rozmowa_md = _rozmowa_md(mapa)
    # Pierwsza mapa bez procesów opisanych do końca zaczyna od tego, co Czujka wie z rozmowy.
    rozmowa_na_gorze = p["znane"] == 0 and bool((mapa.get("rozmowa_startowa") or {}).get("wiem_z_rozmowy"))
    out = [
        "# Mapa firmy od Czujki",
        "",
        f"Data: {mapa['data']}. Przejrzane pliki: {mapa.get('przejrzane_lacznie') or mapa['przejrzane_pliki']} z {mapa.get('wszystkie_pliki', mapa['przejrzane_pliki'])}"
        f"{', a do tego same nazwy ' + str(mapa['przejrzane_nazwy_skryptow']) + ' skryptów albo automatów' if mapa.get('przejrzane_nazwy_skryptow') else ''}. "
        "Tylko odczyt, nic nie trafiło poza ten komputer. Przy „Skąd to wiem” stoi plik, a po dwukropku numer linii "
        "w tym pliku.",
        "",
        podsumowanie(mapa),
        "",
        *(rozmowa_md if rozmowa_na_gorze else []),
        f"## {NAGLOWEK_OPCJI}",
        "",
        ZDANIE_PO_CO,
        "",
        *opcje_md(mapa),
        f"## Pokrycie procesów: {procent_pl(p['procent'])}",
        "",
        f"Na liście Czujki: {p['wszystkie'] + len(zdjete_z_procentu(mapa))}"
        + (f", z czego do procentu liczę {p['wszystkie']}" if zdjete_z_procentu(mapa) else "")
        + f". Opisane do końca: {p['znane']}, opisane częściowo: {p.get('czesciowe', 0)}, "
        f"jeszcze bez opisu: {bez_opisu(p)}. {ZDANIE_PROCENTU} Nowe procesy, których Czujka wcześniej nie znała: "
        f"{liczba_spoza_katalogu(mapa)}. Opisanych procesów łącznie: {opisane_lacznie(mapa)}{rozbicie_lacznie(mapa)}.",
        "",
        *TABELA_OBSZAROW,
    ]
    for o in p["obszary"].values():
        out.append(wiersz_obszaru(o))
    postep_md = cp.render_md(mapa.get("postep") or {})
    if postep_md:  # po mapie, nigdy w środku pracy i nigdy po wyłączeniu grywalizacji
        out += [""] + postep_md[:-1]
    if rozmowa_md and not rozmowa_na_gorze:
        out += [""] + rozmowa_md[:-1]
    znalezione = [x for x in mapa.get("procesy") or [] if x.get("znaleziony_w_plikach")]
    if znalezione:
        out += ["", "## Znalezione w plikach", "",
                "Te procesy są opisane w Twoich plikach: kto, jak i po czym widać, że gotowe. "
                "Jeśli coś się nie zgadza, popraw jednym zdaniem w rozmowie z Czujką.", ""]
        out += [f"- **{_wielka(nk.co_w_zdaniu(x))}**" + (f" ({x['wykonawca']})" if x.get("wykonawca") else "")
                + f". Skąd to wiem: {', '.join(x['dowody'][:2])}" for x in znalezione]
    do_potw = [x for x in mapa.get("procesy") or [] if x.get("do_potwierdzenia")]
    if do_potw:
        out += ["", f"## {NAGLOWEK_DO_POTWIERDZENIA}", "", WSTEP_DO_POTWIERDZENIA, ""]
        out += [f"- **{_wielka(nk.co_w_zdaniu(x))}**: {x['do_potwierdzenia']['zdanie']}"
                + (f" Skąd to wiem: {', '.join(x['do_potwierdzenia']['dowody'][:2])}" if x["do_potwierdzenia"]["dowody"] else "")
                for x in do_potw]
    rzadkie = mapa.get("rzadkie") or []
    if rzadkie:
        out += ["", f"## {NAGLOWEK_RZADKICH}", "", WSTEP_RZADKICH, ""]
        out += [f"- **{_wielka(x['w_zdaniu'])}**: „{x['slowa']}”" for x in rzadkie]
    planowane = [x for x in mapa.get("procesy") or [] if x.get("planowany")]
    if planowane:
        out += ["", f"## {NAGLOWEK_PLANOWANYCH}", "", WSTEP_PLANOWANYCH, ""]
        out += [f"- **{_wielka(nk.co_w_zdaniu(x))}**" for x in planowane]
    if mapa.get("nie_prowadzone"):
        out += ["", f"## {NAGLOWEK_NIE_PROWADZONYCH}", "", WSTEP_NIE_PROWADZONYCH, ""]
        out += [f"- **{_wielka(x['w_zdaniu'])}**" for x in mapa["nie_prowadzone"]]
    spoza = mapa.get("procesy_spoza_katalogu") or []
    if spoza or liczba_do_nazwania(mapa):
        out += ["", f"## {NAGLOWEK_SPOZA_LISTY}", "", WSTEP_SPOZA_LISTY, ""]
        out += [f"- **{_wielka(x['nazwa'])}**" + (f" ({x['wykonawca']})" if x.get("wykonawca") else "")
                + f". Skąd to wiem: {x['dowod']}" for x in spoza[:MAKS_SPOZA_LISTY_NA_EKRANIE]]
        if liczba_spoza_katalogu(mapa) - liczba_do_nazwania(mapa) > MAKS_SPOZA_LISTY_NA_EKRANIE:
            out.append(f"- Wszystkie: `PROCESY_FIRMY.md`, sekcja „{NAGLOWEK_SPOZA_LISTY}”.")
        if linia_do_nazwania(mapa):
            out.append(f"- {linia_do_nazwania(mapa)}")
    if mapa.get("powiazania"):
        out += ["", "## Jak łączą się procesy", ""]
        out += [f"- {_wielka(pw.get('z_w_zdaniu', pw['z']))} → {pw.get('do_w_zdaniu', pw['do'])}. Skąd to wiem: {pw['dowod']}"
                for pw in mapa["powiazania"]]
    out += ["", "## Trzy miejsca do poprawy", ""]
    for i, m in enumerate(mapa["miejsca_do_poprawy"], start=1):
        # Test czytelnika 0.1.28 (runda 1): „Skąd to wiem” w osobnej linii nie mówiło, do którego miejsca należy;
        # stoi w tej samej linii co miejsce, jak w „Znalezione w plikach”.
        # Znaleziska z 14.11.2026: przed automatyzacją albo zmianą procesu najpierw tydzień pomiaru spraw.
        krok_pomiaru = m.get("pierwszy_krok") or PIERWSZY_KROK_POMIARU
        out.append(f"{i}. {tytul_miejsca(m)}. {m['co_widac']} {m['propozycja']} Pierwszy krok: {krok_pomiaru}"
                   + (f" Skąd to wiem: {', '.join(m['dowod'])}" if m.get("dowod") else ""))
    niewidoczne = mapa.get("czego_nie_widac") or []
    if niewidoczne:
        out += ["", f"## {NAGLOWEK_NIEWIDOCZNYCH}", "", WSTEP_NIEWIDOCZNYCH, ""]
        out += [f"- **{_wielka(x.get('w_zdaniu') or x['proces'])}** ({x['obszar']}). {x['po_co']}" for x in niewidoczne]
    out += ["", "## Dostęp do Twoich programów, tylko do odczytu, jedna prośba naraz", ""]
    decyzje = nk.decyzje_dostepu(mapa.get("_pamiec") or [])
    otwarte = [r for r in mapa["prosby_o_dostep"] if r["narzedzie"] not in decyzje]
    if otwarte:
        r = otwarte[0]
        w_zdaniu = {x["nazwa"]: nk.co_w_zdaniu(x) for x in mapa.get("procesy") or []}
        out.append(f"**{r['narzedzie']}**, {r['zakres_tylko_odczyt']} (ryzyko dla danych osobowych: {r['ryzyko_rodo']}). "
                   f"Dzięki temu poznam {lista_czynnosci([w_zdaniu.get(n, n) for n in r['procesy'][:3]])}.")
        if r.get("uwaga"):
            out.append(r["uwaga"])
    else:
        # Test czytelnika 0.1.27: „Na razie żadnej” obok propozycji podłączenia programu wyżej brzmiało sprzecznie.
        podlacz = [o for o in mapa.get("gdzie_szukamy_dalej") or [] if o.get("podlaczenie")]
        out.append("Na razie nie proszę o dostęp do żadnego programu."
                   + (" Propozycja podłączenia programu wyżej to tylko możliwość: możesz z niej skorzystać, ale nie musisz."
                      if podlacz else " Możesz powiedzieć, w jakich programach pracuje firma."))
    kolejne = [r["narzedzie"] for r in otwarte[1:] + mapa["kolejne_prosby"]]
    if kolejne:
        out += ["", "Kolejne, dopiero po decyzji o poprzednim dostępie: " + ", ".join(kolejne) + "."]
    if mapa["narzedzia_spoza_katalogu"]:
        out += ["", "Narzędzia, których Czujka wcześniej nie znała, zapisane na mapie bez prośby o dostęp: " + ", ".join(mapa["narzedzia_spoza_katalogu"]) + "."]
    eksporty = mapa.get("zrodla_eksporty") or {}
    if eksporty.get("rozpoznane") or eksporty.get("nierozpoznane"):
        # Eksporty z programów (sekcja 3A SKILL.md): tylko nagłówki i liczba wierszy, bez wartości z wierszy.
        out += ["", "## Eksporty z programów, przeczytane tylko nagłówki", ""]
        for e in eksporty.get("rozpoznane") or []:
            program = f", program {e['narzedzie']}" if e.get("narzedzie") else ""
            out.append(f"- {_wielka(e['co'])}{program}: {odmiana(int(e.get('liczba_wierszy') or 0), 'wiersz', 'wiersze', 'wierszy')}, "
                       f"plik `{e['plik']}`.")
        for e in eksporty.get("nierozpoznane") or []:
            out.append(f"- Nie rozpoznałem pliku `{e['plik']}`: {e['powod']}.")
    if mapa["pominiete_fragmenty_jak_polecenia"]:
        out += ["", f"Pominięte fragmenty, które wyglądały na polecenia dla asystenta: {len(mapa['pominiete_fragmenty_jak_polecenia'])}. Czujka ich nie wykonała."]
    zl = mapa.get("zlacza") or {}
    if zl.get("prosba"):
        r = zl["prosba"]
        out += ["", f"Złącze w aplikacji czeka na Twoją zgodę: **{r['zlacze']}**, tylko do odczytu ({r['zakres_tylko_odczyt']})."]
    if zl.get("zgoda"):
        out += ["", "Złącza czytane tylko do odczytu za Twoją zgodą: " + ", ".join(zl["zgoda"]) + "."]
    out += ["", "Opis procesów dla asystentów AI: `PROCESY_FIRMY.md` w tym samym folderze.",
            f"Mapa do pokazania wspólnikowi, bez nazw osób, plików i kwot: `{PLIK_DO_POKAZANIA}`.", ""]
    return "\n".join(out)


CSS_MAPY = """
:root{--plotno:#F9F8FD;--tusz:#141218;--szary:#5c5a66;--linia:#d9d6e3;--rama:#141218;--akcent:#9959FF;--karta:#FFFFFF}
*{box-sizing:border-box}
body{margin:0;background:var(--plotno);color:var(--tusz);font-family:Geist,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;line-height:1.5}
main{max-width:1200px;margin:0 auto;padding:clamp(24px,4vw,56px) 16px 64px}
:where(h1,h2,h3){text-wrap:balance}
:where(p,li){text-wrap:pretty}
.hero{display:grid;grid-template-columns:minmax(0,6fr) minmax(0,6fr);gap:clamp(24px,4vw,56px);align-items:center;border:1px solid var(--rama);background:var(--karta);padding:clamp(24px,4vw,48px)}
.hero.bez-grafiki{grid-template-columns:minmax(0,1fr)}
.etykieta{font-size:14px;color:var(--szary);margin:0 0 8px}
.procent{font-size:clamp(80px,13vw,176px);font-weight:700;line-height:.9;letter-spacing:-.045em;margin:0;overflow-wrap:normal;white-space:nowrap}
.procent span{color:var(--akcent)}
.zdanie{font-size:clamp(20px,2.2vw,26px);font-weight:600;line-height:1.3;margin:20px 0}
.liczby{list-style:none;display:grid;grid-template-columns:repeat(var(--kolumny,4),minmax(0,1fr));margin:0 0 20px;padding:0;border-top:1px solid var(--linia);border-bottom:1px solid var(--linia)}
.liczby li{padding:12px 12px 12px 0;font-size:14px;color:var(--szary);line-height:1.3}
.liczby li+li{padding-left:12px;border-left:1px solid var(--linia)}
.liczby b{display:block;font-size:26px;color:var(--tusz);line-height:1.1}
.co-to{font-size:16px;margin:0 0 12px}
.cel{font-size:16px;margin:0}
.lacznie{font-size:clamp(16px,1.6vw,19px);color:var(--szary);line-height:1.3;margin:-4px 0 0}
.lacznie b{color:var(--tusz)}
.zdanie.o-liscie{font-size:clamp(17px,1.7vw,21px);line-height:1.35}
.zdanie.nowe{margin-top:-8px}
.brawo{font-size:clamp(18px,1.8vw,22px);font-weight:700;color:var(--akcent);line-height:1.3;margin:0 0 12px}
.zrob-swoja{font-size:14px;color:var(--szary);margin:16px 0 0}
.zrob-swoja b{color:var(--tusz)}
.hero-grafika{margin:0}
.hero-grafika img{display:block;width:100%;height:auto}
.poco-sekcja{display:grid;grid-template-columns:minmax(0,4fr) minmax(0,8fr);gap:clamp(16px,4vw,56px);padding:clamp(32px,5vw,56px) 0;border-bottom:1px solid var(--linia)}
.poco-sekcja h2{margin:0;font-size:clamp(26px,3vw,34px);letter-spacing:-.01em}
.poco-sekcja p{margin:0 0 12px;font-size:19px}
.poco-sekcja p:last-child{margin:0;font-weight:600}
.tytul-sekcji{font-size:clamp(26px,3vw,34px);letter-spacing:-.01em;margin:clamp(32px,5vw,56px) 0 4px}
.podtytul{margin:0 0 20px;color:var(--szary)}
.obszary{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}
.obszar,.spoza{border:1px solid var(--rama);background:var(--karta);padding:24px}
.obszar header,.spoza header{display:flex;justify-content:space-between;align-items:baseline;gap:12px}
.obszar h3,.spoza h2{margin:0;font-size:22px}
.proc{font-size:26px;font-weight:700}
.opis{margin:6px 0 14px;color:var(--szary)}
.pasek{height:8px;background:#ece9f4}
.pasek i{display:block;height:100%;background:var(--tusz)}
.licznik{margin:6px 0 8px;font-size:13px;color:var(--szary)}
.lista{border-top:1px solid var(--linia)}
.proces{border-bottom:1px solid var(--linia)}
.proces summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:12px;padding:11px 0;font-weight:600}
.proces summary::-webkit-details-marker{display:none}
.proces summary::after{content:"+";font-weight:400;font-size:20px;line-height:1;color:var(--akcent);width:14px;text-align:center}
.proces[open] summary::after{content:"\\2212"}
.nazwa{flex:1}
.stan{font-size:13px;font-weight:500;white-space:nowrap}
.s-ok{color:var(--tusz)}
.s-pol{color:var(--szary)}
.s-brak{color:var(--akcent)}
.cialo{padding:0 0 14px}
.kroki{margin:0 0 10px;padding-left:22px}
.kroki li{margin:0 0 8px}
.dokad{display:block;font-size:14px;color:var(--szary)}
.brak-krokow,.poco{margin:0 0 8px}
.poco{color:var(--szary)}
.lacznik{margin:0 0 6px;font-size:14px}
.slady{margin:8px 0 0;font-size:13px;color:var(--szary)}
.automat{margin:10px 0 0;padding:12px 14px;border-left:3px solid var(--akcent);background:#f4effe}
.automat-tytul{margin:0 0 6px;font-weight:600}
.automat ul{margin:0;padding-left:18px}
.automat li{margin:0 0 6px}
.automat li b{display:block}
.automat li:last-child{margin:0}
.trudnosc{display:block;font-size:13px;color:var(--szary)}
.juz{margin:0 0 6px}
.spoza{margin-top:16px}
.rzadkie-lista{margin:8px 0 0;padding-left:20px}.rzadkie-lista li{margin:6px 0;line-height:1.5}
.widoki{margin-top:clamp(20px,3vw,32px)}
.widok-radio{position:absolute;opacity:0;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);pointer-events:none}
.widok-przelacznik{display:inline-flex;flex-wrap:wrap;gap:0;border:1px solid var(--rama);background:var(--karta)}
.widok-zakladka{display:inline-block;padding:12px 20px;font-size:15px;font-weight:600;color:var(--tusz);cursor:pointer;user-select:none;transition:background-color .15s ease,color .15s ease}
.widok-zakladka+.widok-zakladka{border-left:1px solid var(--rama)}
.widok-zakladka:hover{color:var(--akcent)}
#widok-mapa:focus-visible~.widok-przelacznik .widok-zakladka-mapa,#widok-autobus:focus-visible~.widok-przelacznik .widok-zakladka-autobus{outline:2px solid var(--akcent);outline-offset:2px}
#widok-mapa:checked~.widok-przelacznik .widok-zakladka-mapa,#widok-autobus:checked~.widok-przelacznik .widok-zakladka-autobus{background:var(--tusz);color:var(--karta)}
.widok-panel{display:none}
#widok-mapa:checked~.widok-mapa{display:block}
#widok-autobus:checked~.widok-autobus{display:block}
.autobus-sekcja{margin-top:24px;border:1px solid var(--rama);background:var(--karta);padding:clamp(20px,3.5vw,36px)}
.autobus-sekcja h2{margin:0 0 8px;font-size:clamp(24px,2.8vw,32px);letter-spacing:-.01em}
.autobus-wstep{margin:0 0 20px;font-size:16px;color:var(--szary)}
.autobus-liczby{list-style:none;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));margin:0 0 24px;padding:0;border-top:1px solid var(--linia);border-bottom:1px solid var(--linia)}
.autobus-liczby li{padding:14px 16px 14px 0;font-size:14px;color:var(--szary);line-height:1.35}
.autobus-liczby li+li{padding-left:16px;border-left:1px solid var(--linia)}
.autobus-liczby b{display:block;font-size:30px;color:var(--tusz);line-height:1.1;margin-bottom:4px}
.autobus-liczby .autobus-stanie b{color:var(--akcent)}
.autobus-podtytul{margin:0 0 12px;font-size:19px;font-weight:700}
.autobus-lista{list-style:none;margin:0;padding:0;border-top:1px solid var(--linia)}
.autobus-karta{padding:14px 0;border-bottom:1px solid var(--linia)}
.autobus-naglowek{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:8px;margin-bottom:4px}
.autobus-nazwa{font-size:16px;font-weight:700;color:var(--tusz)}
.autobus-obszar{font-size:13px;font-weight:600;color:var(--szary)}
.autobus-powod{margin:0;font-size:15px;color:var(--tusz)}
.autobus-blokuje{margin:6px 0 0;font-size:14px;color:var(--akcent);font-weight:600}
.autobus-ok{margin:0;padding:16px;border-left:3px solid var(--akcent);background:#f4effe;font-size:16px;font-weight:600;color:var(--tusz)}
footer{margin-top:40px;border-top:1px solid var(--rama);padding-top:16px;font-size:14px;color:var(--szary)}
footer p{margin:0 0 4px}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
@media (max-width:820px){
 .hero{grid-template-columns:minmax(0,1fr);padding:20px}
 .hero-grafika{order:-1}
 .hero-grafika img{max-height:220px;width:auto;margin:0 auto}
 .liczby.cztery{grid-template-columns:repeat(2,minmax(0,1fr))}
 .liczby.cztery li:nth-child(odd){padding-left:0;border-left:0}
 .liczby.cztery li:nth-child(n+3){border-top:1px solid var(--linia)}
 .poco-sekcja{grid-template-columns:minmax(0,1fr)}
 .poco-sekcja p{font-size:17px}
 .obszary{grid-template-columns:minmax(0,1fr)}
 .obszar,.spoza{padding:20px}
 .widok-przelacznik{display:flex;width:100%}
 .widok-zakladka{flex:1;text-align:center;padding:10px 12px;font-size:14px}
 .autobus-liczby{grid-template-columns:minmax(0,1fr)}
 .autobus-liczby li+li{padding-left:0;border-left:0;border-top:1px solid var(--linia)}
}
"""

# Strona mapy według uwag Mirka z 13.10.2026: Gami i Czujka na górze, co znaczy procent, po co to robimy,
# obszary z procesami, proces rozwija kroki. Bez odznak, bez diagramu strzałek i bez ścieżek plików:
# ścieżki zostają w PROCESY_FIRMY.md dla agentów.
# Mirek 13.10.2026: „za mało mówimy, po co Czujka”; sens z jego tekstu publicznego: im więcej agent wie o firmie,
# tym lepiej działa, a z wynikami Czujki agenci zaczynają układać i automatyzować pracę.
PO_CO_MAPY = ("Im więcej Twoi agenci AI wiedzą o firmie, tym lepiej działają. Każdy opisany proces to jedna rzecz "
              "mniej do tłumaczenia i jedna więcej do automatyzacji.",
              "Daj swoim agentom wyniki Czujki, a zaczną Ci układać i automatyzować pracę. Przy procesach opisanych "
              "do końca mapa pokazuje, co możesz zautomatyzować już teraz.",
              "Przy 100% Twoi agenci znają całą firmę i działają dużo lepiej niż dziś.")
# Mirek 14.10.2026 po zrzucie mapy udostępnionym w Skool: „ja dalej nie rozumiem co to np. znaczy 153 tylko u Ciebie”
# i „brakuje też takiej grywalizacji, pochwalającej usera … Gratulacje. Świetna robota.”. Górna karta to obrazek,
# który ludzie udostępniają: pochwała według procentu, liczby nazwane zwykłymi słowami, adres „zrób swoją”.
# Mirek 20.10.2026: pochwała nie ocenia całej firmy, bo procent mówi tylko o liście Czujki.
POCHWALA_MAPY = ((100, "Gratulacje! Cała lista Czujki jest u Ciebie opisana."),
                 (75, "Gratulacje! Świetna robota, większość listy Czujki masz już opisaną."),
                 (50, "Świetna robota! Ponad połowa listy Czujki jest już opisana."),
                 (25, "Dobra robota! Pierwsza ćwiartka listy Czujki jest już opisana."),
                 (0, "Pierwsza mapa gotowa. Od niej zaczyna się porządek w firmie."))
ADRES_ZROB_SWOJA = "aibizneslab.pl/czujka"


def pochwala_mapy(procent) -> str:
    for prog, zdanie in POCHWALA_MAPY:
        if round(float(procent or 0)) >= prog:
            return zdanie
    return POCHWALA_MAPY[-1][1]


# Opinia z maila serii 20.10.2026 (TASK#next-czujka-sygnaly-opinii-20261020): użytkownik pytał, czy proces na mapie
# to opis słowami, czy gotowy automat, i czy opisy trzymać w jednym pliku, czy przy agencie. Karta mówi to wprost,
# bez nazwy pliku, bo strona mapy nie pokazuje ścieżek.
CO_TO_PROCES_MAPY = ("Proces na mapie to opis słowami: kto robi daną pracę, jak i po czym widać wynik. "
                     "To nie gotowy automat. Opisy są w jednym pliku dla Twoich agentów, w folderze czujka obok tej mapy.")
# Ta sama opinia dla pliku agentów (pozycja roadmapy Czujki z 20.10.2026): na górze PROCESY_FIRMY.md, że proces to
# opis, nie automat, i że opis w innym pliku folderu, także przy agencie, też się liczy.
CO_TO_PROCES_PLIK = ("Proces w tym pliku to opis słowami: kto go prowadzi, od czego się zaczyna i co z niego wychodzi. "
                     "To nie gotowy automat. Wszystkie opisy procesów są w tym jednym pliku, a opis w innym pliku "
                     "folderu, także przy agencie, też się liczy i jest tu wskazany.")
CEL_MAPY = ("Każda firma ma więcej procesów, niż widać na pierwszy rzut oka. "
            "Czujka szuka dalej, także tam, gdzie nikt ich jeszcze nie spisał.")
# Test Mirka 13.10.2026: „Czy ja mam coś pisać w systemie z /czujka? czy jak?”. Zdanie mówi, co Czujka zrobi sama
# i co może zrobić człowiek.
# Test czytelnika 0.1.27: przy procesie opisanym „uzupełnię kroki przy »Szukaj dalej«” brzmiało sprzecznie, a pozycji
# „Szukaj dalej” po przejrzeniu folderu nie ma w menu.
BRAK_KROKOW = ("Możesz to dopisać: wpisz /czujka (w Codexie $czujka, ze znakiem dolara) i napisz jednym zdaniem, jak ten "
               "proces przebiega.")
LINIA_PLIKU_MAPY = ("Pełną mapę z procesami i ich krokami otworzysz w przeglądarce: plik czujka/mapa.html "
                    "w folderze firmy.")
BRAK_KROKOW_STAN = {"opisany": ("Wiadomo, kto to robi, jak i po czym widać, że gotowe, więc proces liczy się do procentu "
                                "w całości. Kroki po kolei nie są jeszcze spisane; to dodatek dla Twoich agentów AI."),
                    "częściowo": "Ten proces jest opisany częściowo, a jego kroki nie są jeszcze spisane po kolei.",
                    "bez opisu": "Ten proces nie jest jeszcze opisany."}


def brak_krokow(stan: str) -> str:
    return f"{BRAK_KROKOW_STAN.get(stan, BRAK_KROKOW_STAN['bez opisu'])} {BRAK_KROKOW}"
STOPKA_MAPY = "Chcesz dopisać proces albo poprawić krok? Powiedz to Czujce w rozmowie."
SIEROTA_RE = re.compile(r"(?<=[\s>(])([aiouwzAIOUWZ]) ")
KOLEJNOSC_STANU = {"opisany": 0, "częściowo": 1, "bez opisu": 2}
KLASA_STANU = {"opisany": "s-ok", "częściowo": "s-pol", "bez opisu": "s-brak"}


def _h(tekst) -> str:
    return html.escape(str(tekst), quote=True)


def _sklej(tekst: str) -> str:
    """Jednoliterowe spójniki i przyimki nie zostają na końcu linii."""
    return SIEROTA_RE.sub(lambda m: m.group(1) + "&nbsp;", tekst)


def _grafika_data_uri(plik: str) -> str:
    """Osadza lokalną grafikę WebP z pakietu w karcie SVG jako data URI (bez sieci i bez ścieżek lokalnych)."""
    if not plik or not GRAFIKI:
        return ""
    zr = GRAFIKI / Path(plik).name
    if not zr.is_file() or zr.is_symlink() or zr.suffix.lower() != ".webp":
        return ""
    try:
        dane = zr.read_bytes()
    except OSError:
        return ""
    if not dane or dane[:4] != b"RIFF" or dane[8:12] != b"WEBP":
        return ""
    return "data:image/webp;base64," + base64.b64encode(dane).decode("ascii")


def _zawin_linie(tekst: str, maks_znakow: int, maks_linii: int = 2) -> list[str]:
    slowa = str(tekst or "").split()
    linie: list[str] = []
    biezaca = ""
    for slowo in slowa:
        kandydat = f"{biezaca} {slowo}".strip()
        if biezaca and len(kandydat) > maks_znakow and len(linie) + 1 < maks_linii:
            linie.append(biezaca)
            biezaca = slowo
        else:
            biezaca = kandydat
    if biezaca:
        linie.append(biezaca)
    return linie[:maks_linii]


def karta_mapy_svg(mapa: dict, katalog: dict | None = None, grafika: str | None = None) -> str:
    """Zanonimizowana karta mapy do udostępniania jako samodzielny obraz SVG (CZUJKA-GLOBAL R3 i R4).

    Wygląd zgodny ze stroną mapy (płótno #F9F8FD, rama #141218, akcent #9959FF), z kafelkiem
    „z listy Czujki jeszcze bez opisu” (bez_opisu) w brzmieniu z 20.10.2026 i paskami obszarów.
    Zero nazw firm, osób, ścieżek plików, adresów e-mail, kwot, branży, skryptów i zewnętrznych linków."""
    katalog = katalog or {}
    p = mapa["pokrycie"]
    procent_txt = procent_pl(p["procent"])
    procent_num = procent_txt[:-1]
    data = ".".join(reversed(str(mapa.get("data", "")).split("-")))
    wersja = re.sub(r"[^0-9A-Za-z._-]", "", str(mapa.get("wersja_skilla") or wersja_skilla())) or "0.0.0"
    czesciowe = int(p.get("czesciowe") or 0)
    bez_opisu_n = bez_opisu(p)
    spoza_n = liczba_spoza_katalogu(mapa)
    kafelki = [
        (int(p.get("znane") or 0), "z listy Czujki opisane do końca"),
        (czesciowe, "z listy Czujki opisane częściowo"),
        (bez_opisu_n, ETYKIETA_BEZ_OPISU),
    ]
    if spoza_n > 0:
        kafelki.append((spoza_n, nowe_procesy_odmiana(spoza_n)))
    haslo_lidera = f"Moja firma ma mapę {procent_txt} procesów gotowych pod AI"
    pochwala_linie = _zawin_linie(haslo_lidera, 44, maks_linii=2)
    nazwy_kanoniczne = {o["id"]: str(o["nazwa"]) for o in katalog.get("obszary") or [] if o.get("id") and o.get("nazwa")}
    obszary_dane = []
    for oid, o in (p.get("obszary") or {}).items():
        if not isinstance(o, dict):
            continue
        nazwa_o = nazwy_kanoniczne.get(oid) or str(o.get("nazwa") or "").strip()
        if not nazwa_o:
            continue
        obszary_dane.append((nazwa_o, max(0.0, min(100.0, float(o.get("procent") or 0.0)))))
    obszary_dane = obszary_dane[:8]
    grafika_plik = grafika_karty(p["procent"]) if grafika is None else grafika
    obraz_uri = _grafika_data_uri(grafika_plik) if grafika_plik else ""
    out = [
        '<svg viewBox="0 0 1200 675" id="karta-svg" width="1200" height="675" role="img" '
        f'aria-label="{_h(haslo_lidera)} · Mapa firmy od Czujki, AI Biznes Lab">',
        '  <defs><style>',
        '    .font{font-family:Geist,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}',
        '  </style></defs>',
        '  <rect x="0" y="0" width="1200" height="675" fill="#F9F8FD"/>',
        '  <rect x="32" y="32" width="1136" height="611" fill="#FFFFFF" stroke="#141218" stroke-width="2"/>',
        f'  <text x="68" y="80" class="font" font-size="16" font-weight="600" fill="#5c5a66">'
        f'Mapa firmy od Czujki, AI Biznes Lab · {_h(data)} · wersja {_h(wersja)}</text>',
    ]
    for idx, linia in enumerate(pochwala_linie):
        out.append(
            f'  <text x="68" y="{118 + idx * 28}" class="font" font-size="22" font-weight="700" fill="#9959FF">'
            f'{_h(linia)}</text>'
        )
    y_proc = 248 if len(pochwala_linie) > 1 else 234
    out.append(
        f'  <text x="64" y="{y_proc}" class="font" font-size="112" font-weight="700" letter-spacing="-4" fill="#141218">'
        f'{_h(procent_num)}<tspan fill="#9959FF">%</tspan></text>'
    )
    out.append(
        f'  <text x="68" y="{y_proc + 34}" class="font" font-size="19" fill="#5c5a66">'
        f'listy Czujki, opisanych procesów łącznie: <tspan font-weight="700" fill="#141218">{opisane_lacznie(mapa)}</tspan></text>'
    )
    # Kafelki liczb (w tym R4: „z listy Czujki jeszcze bez opisu” z funkcji bez_opisu).
    y_kaf = 326
    szer_cal = 612
    kol = len(kafelki)
    szer_k = szer_cal // kol
    out.append(f'  <line x1="68" y1="{y_kaf}" x2="{68 + szer_cal}" y2="{y_kaf}" stroke="#d9d6e3" stroke-width="1.5"/>')
    out.append(f'  <line x1="68" y1="{y_kaf + 118}" x2="{68 + szer_cal}" y2="{y_kaf + 118}" stroke="#d9d6e3" stroke-width="1.5"/>')
    for idx, (liczba, etykieta) in enumerate(kafelki):
        x0 = 68 + idx * szer_k
        if idx > 0:
            out.append(f'  <line x1="{x0}" y1="{y_kaf + 10}" x2="{x0}" y2="{y_kaf + 108}" stroke="#d9d6e3" stroke-width="1.5"/>')
        tx = x0 + (12 if idx > 0 else 0)
        out.append(f'  <text x="{tx}" y="{y_kaf + 46}" class="font" font-size="34" font-weight="700" fill="#141218">{liczba}</text>')
        for li, cz in enumerate(_zawin_linie(etykieta, 19 if kol == 4 else 24, maks_linii=3)):
            out.append(f'  <text x="{tx}" y="{y_kaf + 70 + li * 17}" class="font" font-size="13" fill="#5c5a66">{_h(cz)}</text>')
    # Krótka informacja o prywatności nad stopką po lewej stronie.
    out.append(
        '  <text x="68" y="486" class="font" font-size="15" fill="#5c5a66">'
        'Mapa bez nazw firm, osób, plików i kwot. Przygotowana tylko do odczytu.</text>'
    )
    # Prawa kolumna: ilustracja Gami i Czujki oraz paski obszarów z katalogu.
    x_prawa = 720
    if obraz_uri:
        out.append(
            f'  <image x="{x_prawa}" y="64" width="412" height="220" preserveAspectRatio="xMidYMid meet" href="{obraz_uri}"/>'
        )
        y_obsz = 308
    else:
        y_obsz = 112
    out.append(
        f'  <text x="{x_prawa}" y="{y_obsz - 12}" class="font" font-size="15" font-weight="700" fill="#141218">'
        'Obszary firmy</text>'
    )
    skok = 31 if obraz_uri else 50
    for idx, (nazwa_o, proc_o) in enumerate(obszary_dane):
        yo = y_obsz + idx * skok
        bar_w = int(round(412 * proc_o / 100.0))
        out.append(f'  <text x="{x_prawa}" y="{yo + 12}" class="font" font-size="13" font-weight="600" fill="#141218">{_h(nazwa_o)}</text>')
        out.append(
            f'  <text x="{x_prawa + 412}" y="{yo + 12}" text-anchor="end" class="font" font-size="13" font-weight="700" fill="#141218">'
            f'{_h(procent_pl(proc_o))}</text>'
        )
        out.append(f'  <rect x="{x_prawa}" y="{yo + 18}" width="412" height="7" fill="#ece9f4"/>')
        if bar_w > 0:
            out.append(f'  <rect x="{x_prawa}" y="{yo + 18}" width="{bar_w}" height="7" fill="#141218"/>')
    # Stopka z adresem i zasadą prywatności z 14.10.2026.
    out.append('  <line x1="68" y1="576" x2="1132" y2="576" stroke="#141218" stroke-width="1.5"/>')
    out.append(
        f'  <text x="68" y="614" class="font" font-size="17" fill="#5c5a66">'
        f'Zrób mapę swojej firmy za darmo: <tspan font-weight="700" fill="#141218">{_h(ADRES_ZROB_SWOJA)}</tspan></text>'
    )
    out.append(
        '  <text x="1132" y="614" text-anchor="end" class="font" font-size="15" fill="#5c5a66">'
        'Nic z Twojej firmy nie jest udostępniane.</text>'
    )
    out.append('</svg>\n')
    return "\n".join(out)


def karta_mapy_html(mapa: dict, katalog: dict | None = None, grafika: str | None = None) -> str:
    """Samodzielna, lokalna karta mapy HTML5 z osadzonym wektorem SVG oraz lokalnym zapisem PNG i kopiowaniem posta.

    100% lokalności: twarda polityka CSP (connect-src 'none'), zero wywołań sieciowych, zero zewnętrznych URL i zero danych firmy."""
    svg = karta_mapy_svg(mapa, katalog, grafika)
    post = szkielet_posta_karty(mapa)
    skrypt = (
        '(function(){\n'
        '  var btnPng=document.getElementById("btn-png");\n'
        '  var btnPost=document.getElementById("btn-post");\n'
        '  var pole=document.getElementById("post-tekst");\n'
        '  var status=document.getElementById("status");\n'
        '  function komunikat(t){if(status){status.textContent=t;}}\n'
        '  function pobierzUrl(url,czyBlob){\n'
        '    var el=document.createElement("a");\n'
        '    el.download="karta-mapy-czujki.png";\n'
        '    el.href=url;\n'
        '    document.body.appendChild(el);\n'
        '    el.click();\n'
        '    el.remove();\n'
        '    if(czyBlob&&typeof URL!=="undefined"&&URL.revokeObjectURL){\n'
        '      setTimeout(function(){URL.revokeObjectURL(url);},1000);\n'
        '    }\n'
        '    komunikat("Zapisano lokalnie plik karta-mapy-czujki.png (2400x1350).");\n'
        '  }\n'
        '  function eksportujPng(){\n'
        '    var svgEl=document.getElementById("karta-svg");\n'
        '    if(!svgEl){komunikat("Nie znaleziono grafiki karty.");return;}\n'
        '    var klon=svgEl.cloneNode(true);\n'
        '    var W=2400,H=1350;\n'
        '    klon.setAttribute("width",String(W));\n'
        '    klon.setAttribute("height",String(H));\n'
        '    var xml=new XMLSerializer().serializeToString(klon);\n'
        '    var dataUrl="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(xml);\n'
        '    function rysuj(zrodlo,czyBlob,naBlad){\n'
        '      var img=new Image();\n'
        '      img.onload=function(){\n'
        '        try{\n'
        '          var canvas=document.createElement("canvas");\n'
        '          canvas.width=W;canvas.height=H;\n'
        '          var ctx=canvas.getContext("2d");\n'
        '          ctx.fillStyle="#F9F8FD";\n'
        '          ctx.fillRect(0,0,W,H);\n'
        '          ctx.drawImage(img,0,0,W,H);\n'
        '          if(czyBlob&&URL.revokeObjectURL){URL.revokeObjectURL(zrodlo);}\n'
        '          if(canvas.toBlob){\n'
        '            canvas.toBlob(function(blob){\n'
        '              if(blob){pobierzUrl(URL.createObjectURL(blob),true);}\n'
        '              else{pobierzUrl(canvas.toDataURL("image/png"),false);}\n'
        '            },"image/png");\n'
        '          }else{\n'
        '            pobierzUrl(canvas.toDataURL("image/png"),false);\n'
        '          }\n'
        '        }catch(e){naBlad();}\n'
        '      };\n'
        '      img.onerror=function(){\n'
        '        if(czyBlob&&URL.revokeObjectURL){URL.revokeObjectURL(zrodlo);}\n'
        '        naBlad();\n'
        '      };\n'
        '      img.src=zrodlo;\n'
        '    }\n'
        '    rysuj(dataUrl,false,function(){\n'
        '      try{\n'
        '        var blob=new Blob([xml],{type:"image/svg+xml;charset=utf-8"});\n'
        '        rysuj(URL.createObjectURL(blob),true,function(){\n'
        '          komunikat("Przeglądarka zablokowała zapis PNG. Możesz zrobić zrzut karty z ekranu.");\n'
        '        });\n'
        '      }catch(e){\n'
        '        komunikat("Przeglądarka zablokowała zapis PNG. Możesz zrobić zrzut karty z ekranu.");\n'
        '      }\n'
        '    });\n'
        '  }\n'
        '  function kopiujPost(){\n'
        '    if(!pole){return;}\n'
        '    var tekst=pole.value;\n'
        '    if(navigator.clipboard&&navigator.clipboard.writeText){\n'
        '      navigator.clipboard.writeText(tekst).then(function(){\n'
        '        komunikat("Skopiowano gotowy post do schowka.");\n'
        '      },function(){kopiujAwaryjnie();});\n'
        '    }else{kopiujAwaryjnie();}\n'
        '  }\n'
        '  function kopiujAwaryjnie(){\n'
        '    try{\n'
        '      pole.focus();pole.select();\n'
        '      if(document.execCommand&&document.execCommand("copy")){\n'
        '        komunikat("Skopiowano gotowy post do schowka.");\n'
        '        return;\n'
        '      }\n'
        '    }catch(e){}\n'
        '    komunikat("Zaznaczono tekst posta. Skopiuj go skrótem Ctrl+C lub Cmd+C.");\n'
        '  }\n'
        '  if(btnPng){btnPng.addEventListener("click",eksportujPng);}\n'
        '  if(btnPost){btnPost.addEventListener("click",kopiujPost);}\n'
        '})();\n'
    )
    return (
        '<!doctype html><html lang="pl"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta http-equiv="Content-Security-Policy" '
        'content="default-src \'none\'; img-src data: blob:; style-src \'unsafe-inline\'; '
        'script-src \'unsafe-inline\'; connect-src \'none\'; form-action \'none\'">\n'
        '<title>Karta mapy procesów firmy</title>\n'
        '<style>'
        '*{box-sizing:border-box}'
        'body{margin:0;min-height:100vh;display:grid;place-items:center;background:#F9F8FD;padding:24px 16px;'
        'color:#141218;font-family:Geist,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}'
        '.karta-wrap{width:min(1200px,100%);display:grid;gap:16px}'
        'svg{display:block;width:100%;height:auto}'
        '.panel-akcji{background:#FFFFFF;border:1.5px solid #141218;padding:18px 20px;display:grid;gap:12px}'
        '.przyciski{display:flex;flex-wrap:wrap;align-items:center;gap:12px}'
        '.btn{appearance:none;border:1.5px solid #141218;background:#FFFFFF;color:#141218;padding:10px 18px;'
        'font:600 15px/1.2 inherit;cursor:pointer}'
        '.btn-primary{background:#141218;color:#FFFFFF}'
        '.btn:hover{border-color:#9959FF}.btn-primary:hover{background:#9959FF;border-color:#9959FF}'
        '.status{font-size:14px;font-weight:600;color:#5c5a66}'
        '.post-etykieta{font-size:13px;font-weight:600;color:#5c5a66}'
        '.post-tekst{width:100%;border:1px solid #d9d6e3;background:#F9F8FD;color:#141218;padding:12px;'
        'font:400 14px/1.5 inherit;resize:vertical}'
        '.prywatnosc{margin:0;font-size:13px;color:#5c5a66}'
        '@media print{.panel-akcji{display:none}}'
        '</style></head><body>\n'
        '<main class="karta-wrap">\n'
        + svg
        + '<section class="panel-akcji" aria-label="Udostępnianie lokalne">\n'
        '  <div class="przyciski">\n'
        '    <button type="button" id="btn-png" class="btn btn-primary">Zapisz jako PNG</button>\n'
        '    <button type="button" id="btn-post" class="btn">Kopiuj gotowy post</button>\n'
        '    <span id="status" class="status" role="status" aria-live="polite"></span>\n'
        '  </div>\n'
        '  <label class="post-etykieta" for="post-tekst">'
        'Gotowy szkielet posta (dopisz 1 własne zdanie o wyniku przed publikacją):</label>\n'
        f'  <textarea id="post-tekst" class="post-tekst" rows="4">{_h(post)}</textarea>\n'
        '  <p class="prywatnosc">Wszystko działa w 100% lokalnie w przeglądarce. '
        'Żadne dane nie są nigdzie wysyłane.</p>\n'
        '</section>\n'
        '</main>\n'
        '<script>\n'
        + skrypt
        + '</script>\n'
        '</body></html>\n'
    )


def kopiuj_grafike_mapy(plik: str, folder_wyniku: Path) -> str:
    """Kopiuje grafikę górnej części mapy do `grafiki/`. Brak źródła daje mapę bez grafiki, bez błędu."""
    zr = GRAFIKI / plik if GRAFIKI else None
    if not zr or not zr.is_file() or zr.is_symlink():
        return ""
    try:
        cel = Path(folder_wyniku) / cp.FOLDER_GRAFIK
        cel.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(zr, cel / plik)
    except OSError:
        return ""
    return plik
