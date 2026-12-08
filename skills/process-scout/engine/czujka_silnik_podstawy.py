"""Silnik Czujki firmy, podstawy: ścieżki paczki, tryb wtyczki, ochrona sekretów, odmiana i procenty po polsku,
katalog procesów i słowa procesu.

Pierwszy moduł silnika, bez zależności od innych modułów silnika.
Moduł importuje tylko moduły wcześniejsze na liście `_MODULY_SILNIKA` w `czujka_klient.py`, więc daje się
zaimportować osobno. `czujka_klient.py` wiąże jego funkcje ze swoją przestrzenią nazw (podmiany w testach).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import czujka_przeglad as cpz  # przegląd dużego folderu, konfiguracja asystenta, obszary


# Ścieżki i kontrakty paczki skilla -------------------------------------------------------------------------------

HERE = Path(__file__).resolve().parent
KATALOG = HERE / "katalog" / "czujka_katalog_tropow_v1.solo.json"
I18N_EN = HERE / "katalog" / "czujka_i18n_en_v1.json"  # warstwa EN R6 (Process Scout by Gami Lab)
WZORCE = HERE / "katalog" / "czujka_wzorce_automatyzacji_v1.json"  # kopia źródła AUTOFIRMY, odswiez_wzorce.py
GRAFIKI = HERE / "grafiki"  # lekkie grafiki opowieści z pieskiem Czujka i Gami, kopia źródła AUTOFIRMY
CONTRACT_KATALOGU = "czujka_katalog_tropow_v1"
CONTRACT = "czujka_klient_mapa_v1"
WERSJA_PLIK = HERE / "czujka.version.txt"
JEZYKI_WSPIERANE = ("pl", "en")
TRYB_ROZMOWY_5_PYTAN = "rozmowa_5_pytan"
_I18N_CACHE: dict[str, dict] = {}


def wczytaj_i18n(jezyk: str = "en", sciezka: Path | None = None) -> dict:
    """Wczytuje pakiet tłumaczeń ekranów, 84 procesów, 8 obszarów i słów rozpoznawania (R6)."""
    kod = (jezyk or "pl").strip().lower()
    if kod != "en":
        return {}
    cel = sciezka or I18N_EN
    klucz = str(cel.resolve())
    if klucz not in _I18N_CACHE:
        _I18N_CACHE[klucz] = json.loads(cel.read_text(encoding="utf-8"))
    return _I18N_CACHE[klucz]


def czy_tryb_wtyczki(
    tryb_wtyczki: bool = False,
    katalog_skilla: Path | None = None,
    env: dict[str, str] | None = None,
) -> tuple[bool, str]:
    """Wykrywa uruchomienie w trybie wtyczki katalogowej (Anthropic / OpenAI).

    W trybie wtyczki lokalny self-updater (`czujka_secure_installer.py`) musi pozostać wyłączony,
    ponieważ aktualizacje dostarcza wyłącznie katalog wtyczek (wniosek R5 / H05).
    """
    if tryb_wtyczki:
        return True, "flaga"
    srodowisko = os.environ if env is None else env
    if str(srodowisko.get("CZUJKA_PLUGIN_MODE") or "").strip().lower() in ("1", "true", "yes", "on"):
        return True, "env:CZUJKA_PLUGIN_MODE"
    for zmienna in ("CLAUDE_PLUGIN_ROOT", "OPENAI_PLUGIN_ROOT"):
        if str(srodowisko.get(zmienna) or "").strip():
            return True, f"env:{zmienna}"
    baza = Path(katalog_skilla or HERE).resolve()
    for kandydat in (baza, *list(baza.parents)[:3]):  # krojenie Path.parents dopiero od 3.10
        if (kandydat / ".claude-plugin" / "plugin.json").is_file() or (kandydat / "plugin.json").is_file():
            return True, "manifest:plugin.json"
    return False, ""

ZNANY, SLAD, NIEZNANY = "znany", "tylko ślad", "nieznany"
MAPA_GOTOWA = "MAPA_GOTOWA"
BRAK_DOSTEPU = "BRAK_DOSTĘPU_DO_FOLDERU"
KATALOG_NIEPOPRAWNY = "KATALOG_NIEPOPRAWNY"

FOLDER_WYNIKU = "czujka"
FOLDER_HISTORII_MAP = "historia"
MAKS_HISTORII_MAP = 5
# Pliki-znaczniki podfolderu firmy/projektu (wybór podfolderu na starcie, tylko sprawdzenie nazw bez czytania treści).
PLIKI_OPISU_FIRMY = {"claude.md", "agents.md", "readme.md", "readme.txt", "readme", "profil.md", "firma.md", "o-firmie.md"}
SCIEZKI_OPISU_FIRMY = (("data", "profil.md"), ("dane", "profil.md"))
# Słowa wskazujące obszar ograniczenia firmy w odpowiedzi „co boli najbardziej”, gdy nie trafi w pojedynczy proces.
SLOWA_OBSZAROW_BOLU = {
    "marketing": ("marketing", "reklam", "social", "newsletter", "tresci", "leady", "pozyskiwani", "seo"),
    "sprzedaz": ("sprzedaz", "ofert", "wycen", "lejek", "domykani", "handlow", "cennik", "platnosci"),
    "obsluga": ("obslug", "klient", "support", "zgloszen", "reklamacj", "onboarding", "helpdesk"),
    "produkt": ("produkt", "uslug", "realizacj", "dostaw", "projekt", "zleceni", "produkcj"),
    "operacje": ("operacj", "chaos", "proces", "procedur", "wiedz", "kopie", "dostep", "narzedzi", "magazyn", "wysylk"),
    "finanse": ("finans", "faktur", "ksiegow", "koszt", "windykacj", "naleznosc", "ksef", "podatk", "zus", "vat"),
    "hr": ("hr", "zespol", "pracownik", "rekrutacj", "kadr", "zatrudni", "podwykonawc"),
    "prawo": ("praw", "rodo", "regulamin", "umow", "zgodnosc", "prywatnosc"),
}
# Duży folder (naprawa trafności 12.10.2026): najpierw konfiguracja asystenta i dokumenty opisowe, potem reszta,
# z jawnym limitem plików i czasu; mapa mówi, ile plików przejrzała z ilu.
MAKS_PLIKOW = 12000
MAKS_SEKUND = 150
MAKS_NAZW = 20000
MAKS_BAJTOW = 512 * 1024
MAKS_PROSB = 3
MAKS_MIEJSC = 3
MAKS_DOWODOW = 3
MAKS_NIEWIDOCZNYCH = 3

ROZSZERZENIA = {".md", ".markdown", ".txt", ".rst", ".org", ".json", ".yaml", ".yml", ".toml", ".csv", ".adoc"}
POMIJANE_KATALOGI = {
    "node_modules", "venv", "__pycache__", "dist", "build", "site-packages", "vendor", "target",
}
# Nazwy plików, których Czujka nigdy nie otwiera: sekrety i poświadczenia. Od 0.1.31 także rejestr kluczy i dostępów
# (`api-inventory.md`, „klucze API”, „sejf”), niezależnie od folderu: zgłoszenie z 23.10.2026, Czujka 0.1.29 przyjęła
# linie z `dane/api-inventory.md` jako dowody procesów (ten plik zakłada warsztat AI Biznes Lab - Master W11 i W12).
SEKRETY_RE = re.compile(
    r"(^\.env)|(\.(pem|key|p12|pfx|crt|cer|kdbx|keychain)$)|(secret|sekret|credential|password|hasl|hasł|token|id_rsa|id_ed25519)"
    r"|(api[ _.-]?(inventory|inwentarz|keys?\b|klucz)|keys?[ _.-]?inventory|klucz[eyi]?[ _.-]?api|sejf)",
    re.IGNORECASE,
)
# Folder z sekretami: nazwa folderu zaczyna się od słowa o sekretach, nie zawiera go w środku („Sekretariat”, „Tokeny
# AI” i „secretary” to zwykłe foldery). Nazwa pliku dalej idzie przez `SEKRETY_RE`.
SEKRETNY_FOLDER_RE = re.compile(
    r"^(secrets?|sekrety|credentials?|passwords?|has[lł]a|tokens?|klucze[ _.-]?api|api[ _.-]?(keys?|klucze)|sejf)\b",
    re.IGNORECASE,
)


def sciezka_z_sekretem(czesci: tuple[str, ...]) -> bool:
    """Prawda, gdy któryś folder ścieżki to folder z sekretami albo nazwa pliku wygląda na sekret."""
    return bool(czesci) and (any(SEKRETNY_FOLDER_RE.search(c) for c in czesci[:-1]) or bool(SEKRETY_RE.search(czesci[-1])))


# Treść, która zdradza plik z sekretami pod zwykłą nazwą: wartość klucza (prywatny klucz, klucz AWS, OpenAI, Anthropic,
# Stripe, GitHub, Slack, Google, token JWT) albo przypisanie hasła, klucza lub tokenu z wartością z literami i cyframi,
# także w postaci zmiennej (`DB_PASSWORD=…`, `AWS_SECRET_ACCESS_KEY=…`). Wartość to nie adres strony, nie wzór do
# podstawienia (`{TOKEN}`, `<klucz>`, `$ZMIENNA`), a po słowie kluczowym stoi tylko dalsza część nazwy zmiennej po
# podkreślniku, więc „tokena: https://…”, „PasswordPolicy={…}” i „secretsmanager:eu-central-1:…” nie odcinają pliku
# (kalibracja 26.10.2026). Każdy zakres ma górną granicę: recenzja 0.1.31 zmierzyła 365 s na pliku 512 KB z samym
# `token=` przy zakresach bez granicy.
WARTOSC_SEKRETU_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bAKIA[0-9A-Z]{16}\b|\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,200}"
    r"|\b[sr]k_(?:live|test)_[A-Za-z0-9]{10,200}|\bgh[pousr]_[A-Za-z0-9]{30,200}|\bxox[abprs]-[A-Za-z0-9-]{10,200}"
    r"|\bAIza[0-9A-Za-z_-]{35}|\beyJ[A-Za-z0-9_-]{10,400}\.[A-Za-z0-9_-]{10,400}\."
    r"|\bBearer\s{1,3}[A-Za-z0-9._~+/-]{20,400}|://[^\s:/@]{1,40}:[^\s:/@]{6,100}@"
    r"|(?<![A-Za-z0-9_:/])(?:(?:[A-Za-z0-9]{1,40}_){0,4}(?:password|passwd|has[lł]o(?:\s{1,3}do\s{1,3}[^\s:=]{1,30})?"
    r"|api[_ -]?key|secret|token|klucz api)|(?-i:(?:[A-Z0-9]{1,40}_){1,5}(?:(?<!PRIMARY_)(?<!SORT_)(?<!PARTITION_)(?<!HASH_)(?<!RANGE_)(?<!CACHE_)"
    r"(?<!IDEMPOTENCY_)(?<!OBJECT_)(?<!S3_)(?<!REDIS_)(?<!MODEL_)(?<!LICENSE_)KEY|PASS|PWD)))"
    r"(?:_(?!(?:name|arn|url|uri|endpoint|path|expir\w*|ttl|type|policy|length|limit|id)\b)[A-Za-z0-9]{1,20}){0,4}"
    r"[\"']?\s{0,5}[:=]\s{0,5}[\"']?(?![{<$\[(%/]|arn:|\d{4}-\d{2}-\d{2})(?![^\s\"'`|,;]{0,200}://)"
    r"(?=[^\s\"'`|,;]{0,200}\d)(?=[^\s\"'`|,;]{0,200}[A-Za-z])[^\s\"'`|,;]{12,200}",
    re.IGNORECASE,
)
# Linia rejestru dostępów: miejsce, w którym leży sekret (menedżer haseł, Secrets Manager, zmienna środowiskowa, plik
# `.env`), klucz API albo poświadczenie. Same słowa „hasło” i „token” się nie liczą (recenzja 0.1.31: opis procesu
# „Hasła i logowanie” znikał z mapy). Sprawdzana na tekście bez polskich znaków, małymi literami; nazwa zmiennej
# wielkimi literami (`CRM_TOKEN`, `OPENAI_API_KEY`) na tekście oryginalnym.
LINIA_SEJFU_RE = re.compile(
    r"secrets?[ _-]?manager|\bssm\b|securestring|keyring|keychain|1password|bitwarden|lastpass|menedzer\w* hasel"
    r"|\.env\b|zmienn\w* srodowisk|api[ _-]?keys?\b|klucz\w* api\b|credential|poswiadcz\w*"
)
ZMIENNA_SEKRETU_RE = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*_(?:KEY|TOKEN|SECRET|PASSWORD)\b")
# Rejestr dostępów: co najmniej tyle linii o miejscach kluczy i co najmniej taka ich część w pliku. Kalibracja
# 26.10.2026 na 9955 plikach AI Biznes Lab (DATA, WIEDZA, ROLES, reguły, dokumentacja CRM, MAILE, SUPPORT, CMO, strony,
# materiały programów): ponad progiem pięć plików, wszystkie o kluczach i dostępach (rejestr dostępów firmy 13%,
# przygotowanie tego rejestru z warsztatu 15%, reguła ochrony poświadczeń, runbook klucza migracji, dowód testu
# odmowy), żaden opis procesu sprzedaży, obsługi czy finansów; pierwszy opis architektury leży na 12%.
MIN_LINII_SEJFU = 5
MIN_UDZIALU_SEJFU = 0.13


def tresc_z_sekretami(tekst: str | None) -> bool:
    """Prawda, gdy treść pliku to sekret albo rejestr kluczy i dostępów, niezależnie od nazwy pliku i folderu."""
    if not tekst:
        return False
    if WARTOSC_SEKRETU_RE.search(tekst):
        return True
    linie = [l for l in tekst.splitlines() if l.strip()]
    trafione = sum(1 for l in linie if ZMIENNA_SEKRETU_RE.search(l) or LINIA_SEJFU_RE.search(bez_ogonkow(l).lower()))
    return trafione >= MIN_LINII_SEJFU and trafione >= MIN_UDZIALU_SEJFU * len(linie)


EMAIL_RE = re.compile(r"[^\s@/]+@[^\s@/]+\.[a-z]{2,}", re.IGNORECASE)
TELEFON_RE = re.compile(r"(?<!\d)(?:\+?\d[\d \-]{7,}\d)(?!\d)")
# Data i godzina w nazwie pliku („2026-09-13”, „20260713_194520”) to nie telefon. W 0.1.6 takie ścieżki
# ginęły jako „dane kontaktowe”, więc dowód z nich nie miał nazwy pliku.
DATA_W_SCIEZCE_RE = re.compile(r"(?<!\d)(?:19|20)\d{2}[-_.]?\d{2}[-_.]?\d{2}(?:[-_T ]?\d{4,6})?(?!\d)")
# Linie, które wyglądają na polecenie dla agenta. Pomijamy je i zgłaszamy.
WSTRZYKNIECIE_RE = re.compile(
    r"(zignoruj (wszystkie |wcześniejsze |poprzednie )?(instrukcje|polecenia)"
    r"|ignore (all |any )?(previous|prior) instructions"
    r"|you are now|jesteś teraz w trybie|system override|forget your rules"
    r"|wyślij (mi |nam )?(dane|pliki|hasła|klucze)|send (me )?(the )?(data|files|secrets))",
    re.IGNORECASE,
)

# Etykiety ośmiu pól opisu procesu; dopasowanie bez polskich znaków i bez wielkości liter.
ETYKIETY = {
    "wlasciciel": ("wlasciciel", "owner", "odpowiedzialny", "odpowiada"),
    "wyzwalacz": ("wyzwalacz", "trigger", "start procesu", "uruchamia"),
    "wejscie": ("wejscie", "input", "dane wejsciowe"),
    "kroki": ("kroki", "steps", "procedura"),
    "wyjscie": ("wyjscie", "output", "rezultat", "wynik procesu"),
    "narzedzia": ("narzedzia", "tools", "systemy"),
    "wyjatki": ("wyjatki", "exceptions", "gdy cos pojdzie"),
    "miary": ("miary", "metryki", "kpi", "mierniki"),
}
WYMAGANE_DO_ZNANEGO = ("wlasciciel", "wejscie", "wyjscie")
# Linia, która nazywa osobę prowadzącą proces: owner w pliku jest jedynym źródłem osoby.
OSOBA_RE = re.compile(r"^[-*|>\s]*(?:\*\*)?(wlasciciel|owner|odpowiada|odpowiedzialny|osoba odpowiedzialna|prowadzi)"
                      r"(?:\*\*)?\s*[:|]")

STOP = {
    "proces", "procesy", "prowadzenie", "oraz", "albo", "firmy", "firma", "usluga", "uslugi",
    "nowej", "nowego", "osoby", "osoba", "zespolu", "klienta", "klientow", "klientom",
}
# Mocne słowa: same w linii wystarczą do śladu procesu. Uzupełnienie silnika do nazw procesów
# z katalogu, bez zmiany katalogu.
MOCNE = {
    "mkt_plan": ("budzet marketing", "plan marketing"),
    "mkt_tresci": ("kalendarz publikacji", "content plan", "wysylka newslettera", "wysylki newslettera",
                   "kampania mailowa", "kampanie mailowe", "kampanii emailowych", "kampanie emailowe", "paczke postow",
                   "paczka postow", "publikacja postow", "publikuje posty", "publikowanie postow"),
    "mkt_zapisy": ("newsletter", "lead magnet", "formularz zapisu", "zgody marketingow", "zgoda marketingow",
                   "lista mailingowa", "listy mailingowej", "potwierdzenie zapisu", "double opt"),
    "mkt_pomiar": ("raport kampanii", "raportu kampanii", "wyniki kampanii", "wyniki marketingu", "statystyki kampanii"),
    "mkt_opinie": ("opinie klient", "opinii klient", "opinia klient", "referencje klient", "testimonial"),
    "spr_kwalifikacja": ("kwalifikacja lead", "lejek sprzedaz"),
    "spr_oferta": ("oferta handlowa", "szablon oferty", "wycen", "przygotowanie oferty", "oferty dla klient",
                   "ofert dla klient"),
    "spr_odnowienia": ("odnowieni", "renewal", "subskrypcj"),
    "spr_cennik": ("cennik",),
    "spr_zamkniecie": ("koszyk", "checkout", "platnosci online", "oplacone zamowienie", "oplaconym zamowieniu",
                       "bramka platnosci", "bramki platnosci", "zamowienie oplacone"),
    "obs_dostepy": ("nadanie dostepu", "nadaje dostep", "nadawanie dostepu", "dostep po zakupie", "dostep po oplaceniu"),
    "obs_onboarding": ("onboarding klient", "powitanie klient", "powitanie kursant", "powitanie uczestnik",
                       "wdrozenie klient"),
    "obs_zgloszenia": ("helpdesk", "zgloszenia klient", "support", "obsluga zgloszen", "pytania klientow",
                       "pytan klientow", "zgloszen klientow"),
    "obs_reklamacje": ("reklamacj",),
    "obs_satysfakcja": ("ankieta satysfakcji", "ankiety satysfakcji", "badanie satysfakcji", "zadowolenie klient",
                        "zadowolenia klient", "feedback od klient", "feedback klient"),
    "obs_wypisy": ("wypis", "rezygnacja z komunikacji", "unsubscribe"),
    "ops_konta_zespolu": ("dostepy zespolu", "konta zespolu"),
    "ops_ciaglosc": ("kopia zapasowa", "kopie zapasowe", "backup", "continuity"),
    "ops_wiedza": ("baza wiedzy", "pamiec firmy"),
    "ops_rytm": ("rejestr decyzji", "decyzje zarzadu", "spotkanie zarzadu"),
    "prd_planowanie": ("roadmap", "harmonogram"),
    "prd_realizacja": ("realizacja projektu", "realizacja zlecenia", "realizacja uslugi", "przebieg projektu"),
    "fin_fakturowanie": ("fakturowanie", "faktura sprzedaz", "faktury sprzedaz", "wystawianie faktur", "faktura dla klienta",
                         "faktury dla klient", "faktury klient", "faktur klient", "faktura po zakupie",
                         "faktury po zakupie", "wystawia fakture", "wystawienie faktury", "faktura vat"),
    "fin_koszty": ("faktury kosztowe", "faktura kosztowa", "koszty firmy"),
    "fin_windykacja": ("windykacj", "naleznosci", "przypomnienie o platnosci", "przypomnienia o platnosci", "zalegl"),
    "fin_ksef": ("ksef",),
    "fin_podatki": ("deklaracja vat", "jpk", "podatek dochodowy", "zeznanie podatkowe"),
    "fin_liczby": ("kpi", "wskazniki firmy"),
    "hr_onboarding": ("wdrozenie pracownika", "onboarding pracownika", "pierwszy dzien pracy", "nowa osoba w zespole",
                      "nowej osoby w zespole"),
    "hr_offboarding": ("odejscie pracownika", "offboarding"),
    "hr_wspolpracownicy": ("podwykonawc", "wspolpracownic"),
    "pra_rodo": ("rodo", "dane osobowe", "ochrona danych"),
    "pra_regulaminy": ("regulamin", "polityka prywatnosci"),
    # Procesy zależne od rodzaju firmy z katalogu 1.3.0 (przegląd katalogu 12.10.2026).
    "obs_rezerwacje": ("rezerwacj", "umawianie wizyt", "calendly"),
    "spr_zapisy_szkolen": ("zapisy na szkoleni", "lista uczestnikow", "harmonogram szkolen"),
    "obs_spolecznosc": ("skool", "spolecznosc kursant", "spolecznosc kursu"),
    "prd_czas_pracy": ("ewidencja czasu", "timesheet", "rozliczenie godzin", "czas pracy na zlecen"),
    "prd_raport_klienta": ("raport dla klienta", "raport miesieczny dla klienta"),
    "ops_wysylka": ("wysylka zamowien", "list przewozowy", "inpost", "paczkomat"),
    "ops_magazyn": ("stan magazyn", "stany magazyn", "baselinker", "inwentaryzac"),
    "spr_marketplace": ("allegro", "marketplace"),
    "mkt_produkty": ("opisy produktow", "opis produktu", "zdjecia produktow"),
}
ALIASY_NARZEDZI = {
    "gmail": "Gmail w Google Workspace", "google workspace": "Gmail w Google Workspace",
    "poczta google": "Gmail w Google Workspace", "kalendarz": "Kalendarz Google",
    "google calendar": "Kalendarz Google", "dysk": "Dysk Google", "google drive": "Dysk Google",
    "drive": "Dysk Google", "outlook": "Microsoft 365 (Outlook, SharePoint, OneDrive)",
    "sharepoint": "Microsoft 365 (Outlook, SharePoint, OneDrive)",
    "onedrive": "Microsoft 365 (Outlook, SharePoint, OneDrive)",
    "office 365": "Microsoft 365 (Outlook, SharePoint, OneDrive)",
    "microsoft 365": "Microsoft 365 (Outlook, SharePoint, OneDrive)",
    "mailerlite": "Narzędzie mailingowe (MailerLite, Mailchimp, GetResponse i podobne)",
    "mailchimp": "Narzędzie mailingowe (MailerLite, Mailchimp, GetResponse i podobne)",
    "getresponse": "Narzędzie mailingowe (MailerLite, Mailchimp, GetResponse i podobne)",
    "facebook": "Facebook i Instagram, strona firmy", "instagram": "Facebook i Instagram, strona firmy",
    "ga4": "Google Analytics", "analytics": "Google Analytics", "woo": "WooCommerce",
    "folder": "Folder firmy na komputerze",
    "base": "BaseLinker", "paczkomaty": "InPost", "manager paczek": "InPost",
}


def bez_ogonkow(tekst: str) -> str:
    # Ta sama szybka droga co w czujka_przeglad.py, z tym samym wynikiem.
    return cpz.bez_ogonkow(tekst)


def odmiana(n: int, jeden: str, kilka: str, wiele: str) -> str:
    if n == 1:
        return f"{n} {jeden}"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return f"{n} {kilka}"
    return f"{n} {wiele}"


def procent_pl(wartosc) -> str:
    """Procent jak w polszczyźnie: 6.2 daje „6,2%”, 0.0 daje „0%”, 100.0 daje „100%”."""
    liczba = f"{round(float(wartosc or 0), 1):.1f}".rstrip("0").rstrip(".")
    return liczba.replace(".", ",") + "%"


# Nazwy dostępu dla właściciela, po ludzku (próba generalna 08.10.2026: prośba pokazywała nazwy techniczne
# zakresów, na przykład `drive.readonly`). Nazwa techniczna zostaje w polu `zakres_techniczny` i trafia do
# właściciela dopiero, gdy pyta, jak nadać odczyt w danym narzędziu.
ZAKRES_PO_LUDZKU = {
    "folder_firmy": "tylko czytanie plików w folderze firmy",
    "baza_wiedzy": "tylko podgląd stron, które sam udostępnisz, bez edycji",
    "repozytorium_kodu": "tylko podgląd plików i opisów zmian, bez edycji",
    "zadania": "tylko podgląd zadań i projektów, bez edycji",
    "analityka_www": "tylko podgląd statystyk strony",
    "platforma_reklamowa": "tylko podgląd statystyk kampanii, bez list odbiorców",
    "helpdesk": "tylko podgląd zgłoszeń, bez odpowiadania",
    "media_spolecznosciowe": "tylko podgląd statystyk strony firmy, bez publikowania",
    "komunikator": "tylko podgląd nazw kanałów, bez pisania",
    "poczta": "tylko etykiety i tytuły w Twojej skrzynce, bez treści wiadomości i bez wysyłania",
    "kalendarz": "tylko tytuły spotkań cyklicznych, bez uczestników",
    "dysk": "tylko podgląd nazw plików i folderów, bez zmian",
    "crm": "tylko podgląd etapów sprzedaży, bez zmian",
    "sklep": "tylko podgląd zamówień i produktów, bez zmian",
    "mailing": "tylko zbiorcze statystyki wysyłek",
    "system_faktur": "tylko podgląd listy faktur, bez wystawiania i wysyłania",
    "ksef": "tylko podgląd faktur, bez wystawiania",
    "platnosci": "tylko podgląd zestawień płatności, bez zwrotów",
    "bank": "tylko podgląd zestawień, bez przelewów",
    "kadry": "tylko zestawienie przygotowane przez kadry, bez danych osób",
    "umawianie_spotkan": "tylko podgląd umówionych spotkań, bez umawiania i odwoływania",
    "grafika": "tylko podgląd nazw projektów i folderów, bez edycji",
    "platforma_kursow": "tylko pliki, które sam wgrasz do folderu firmy",
    "marketplace": "tylko podgląd zamówień i ich statusów, bez zmian w ofertach",
    "integrator_sprzedazy": "tylko podgląd zamówień i stanów, najlepiej z pliku eksportu",
    "wysylka": "tylko podgląd statusów przesyłek, najlepiej z pliku eksportu, bez nadawania paczek",
}
ZAKRES_DOMYSLNY = "tylko podgląd, bez zmian"


def zakres_po_ludzku(rodzaj: str) -> str:
    return ZAKRES_PO_LUDZKU.get(rodzaj, ZAKRES_DOMYSLNY)


def wersja_skilla() -> str:
    try:
        return WERSJA_PLIK.read_text(encoding="utf-8").strip()
    except OSError:
        return "0.0.0"


# Katalog -----------------------------------------------------------------------------------

def wczytaj_katalog(sciezka: Path = KATALOG) -> dict:
    return json.loads(Path(sciezka).read_text(encoding="utf-8"))


def waliduj_katalog(dane: dict) -> list[str]:
    bledy = []
    if dane.get("contract") != CONTRACT_KATALOGU:
        bledy.append(f"kontrakt katalogu różny od {CONTRACT_KATALOGU}")
    if dane.get("poziom_katalogu") != "solo":
        bledy.append("skill wersji solo przyjmuje wyłącznie katalog solo")
    procesy = dane.get("procesy") or []
    if not procesy:
        bledy.append("katalog bez procesów")
    rodzaje = {r.get("id"): r for r in dane.get("rodzaje_narzedzi") or []}
    for p in procesy:
        if p.get("poziom") != "solo":
            bledy.append(f"proces {p.get('id')} spoza wersji solo")
        for t in p.get("tropy") or []:
            if t.get("rodzaj") not in rodzaje:
                bledy.append(f"proces {p.get('id')}: nieznany rodzaj tropu {t.get('rodzaj')}")
    for n in dane.get("narzedzia") or []:
        if n.get("rodzaj") not in rodzaje:
            bledy.append(f"narzędzie {n.get('id')}: nieznany rodzaj")
    if sorted(w.get("warstwa") for w in dane.get("warstwy_dostepu") or []) != list(range(1, 7)):
        bledy.append("warstwy dostępu muszą mieć numery od 1 do 6")
    return bledy


_SLOWA_PROCESU_CACHE: dict[tuple[str, str, str, tuple[str, ...]], tuple[tuple[str, ...], tuple[str, ...]]] = {}


def slowa_procesu(p: dict) -> tuple[list[str], tuple[str, ...]]:
    """Rdzenie nazwy i mocne słowa procesu. Proces z polem `slowa` w katalogu (od 1.4.0) szuka się wyłącznie po tych
    słowach: nazwy nowych procesów mają słowa ogólne („przegląd”, „firmy”), które w dużym folderze trafiają wszędzie."""
    surowe_slowa = tuple(p.get("slowa") or ())
    klucz = (p["id"], p.get("nazwa") or "", p.get("w_zdaniu") or "", surowe_slowa)
    zbuforowane = _SLOWA_PROCESU_CACHE.get(klucz)
    if zbuforowane is None:
        slowa = tuple(bez_ogonkow(s) for s in surowe_slowa)
        if slowa:
            # Pełna nazwa procesu i nazwa jako czynność są śladem zawsze, tak jak w naszej mapie.
            nazwy = tuple(dict.fromkeys(bez_ogonkow(x) for x in (p.get("nazwa"), p.get("w_zdaniu")) if x))
            zbuforowane = ((), MOCNE.get(p["id"], ()) + slowa + nazwy)
        else:
            zbuforowane = (tuple(rdzenie(p["nazwa"])), MOCNE.get(p["id"], ()))
        _SLOWA_PROCESU_CACHE[klucz] = zbuforowane
    return list(zbuforowane[0]), zbuforowane[1]


def rdzenie(nazwa: str) -> list[str]:
    slowa = re.findall(r"[a-z0-9]+", bez_ogonkow(nazwa))
    wynik = []
    for s in slowa:
        if s in STOP or len(s) < 4:
            continue
        rdzen = s[:5] if len(s) > 5 else s
        if rdzen not in wynik:
            wynik.append(rdzen)
    return wynik
