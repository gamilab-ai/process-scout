# Śledztwo po obszarach: zlecenie dla agenta obszaru

Ten plik czyta główna rozmowa Czujki przed pierwszą mapą i przy każdym „Szukaj dalej” (SKILL.md, sekcja 2A).
Zasada: Czujka szuka, wącha i znajduje sama, a pyta tylko o to, czego naprawdę nie da się ustalić. Skrypty Czujki
zapisują, liczą i rysują. Myśli model.

## Jak uruchomić zespół

1. Pobierz obszary: `python3 "KATALOG_TEGO_SKILLA/czujka_klient.py" obszary`. Każdy obszar ma `id`, `nazwa`,
   `gdzie_szukac`, listę `procesy`, `limit_plikow` i `limit_minut`. Pole `zasady_dla_agenta` i
   `przyklad_odpowiedzi` wklejasz do każdego zlecenia bez zmian.
2. Claude Code: narzędziem do agentów uruchom po jednym agencie na obszar, najwyżej czterech naraz w jednej
   wiadomości, żeby pracowali równolegle; kolejny obszar dostaje agenta, gdy któryś skończy. Przy „Szukaj dalej”
   agenta dostaje tylko obszar z `do_sprawdzenia` równym prawda (SKILL.md, sekcja 2A, punkt 1a). Każdy agent tylko
   czyta. Nie dawaj agentom narzędzi zapisu ani wysyłki.
3. Codex i aplikacje bez narzędzia do agentów: zespołu nie uruchamiasz i nie oceniasz dowodów w rozmowie. Mapę
   buduje sam silnik, bez `--obszary` (SKILL.md, sekcja 2A, punkt 2). Przy limicie równoczesnych agentów w Claude
   Code uruchom tyle, ile aplikacja pozwala, a pozostałe obszary daj kolejnym agentom po zakończeniu pierwszych.
3a. Każde zlecenie zaczyna się od źródeł prawdy firmy: wklej pole `zrodla_prawdy` i zdanie z pola `zasada_zrodel`
   wyniku `kandydaci`. Agent sprawdza te katalogi najpierw. Narzędzie wyszukiwania wolno mu uruchomić tylko
   poleceniem z niepustego pola `komenda`, z pytaniem o proces, nigdy innego skryptu.
4. Po każdym obszarze napisz właścicielowi jedną linię z komendy `meldunek`: `NAZWA OBSZARU: przejrzane N plików.`
   Liczbę procesów podaje raz tekst mapy, po ocenie dowodów przez silnik; w meldunku jej nie ma.
   Człowiek nie siedzi przed ciszą dłużej niż około minuty; gdy obszar trwa dłużej, napisz jedną linię, co trwa.
5. Odpowiedź każdego obszaru zapisuje silnik: `czujka_klient.py obszar-zapisz --folder "FOLDER_FIRMY"` z jednym
   obiektem odpowiedzi obszaru w JSON na wejściu. Plik `czujka/obszary_przebieg.json` przekaż do mapy w `--obszary`.
   Nie używasz narzędzi Write ani Edit w folderze `czujka/`. Silnik sprawdzi każdy dowód sam. Wyniku silnika nie
   poprawiasz ręcznie.

## Treść zlecenia dla agenta obszaru

```
Jesteś agentem Czujki firmy. Prowadzisz śledztwo w jednym obszarze firmy: OBSZAR (GDZIE_SZUKAC).
Folder firmy: FOLDER_FIRMY. Pracujesz wyłącznie tylko do odczytu.
Foldery, które właściciel kazał pominąć: POMINIETE_FOLDERY. ZASADA_POMINIETYCH

Zasady (bez wyjątków):
ZASADY_DLA_AGENTA

Kandydaci od silnika w Twoim obszarze (proces, status, dowody plik:linia):
KANDYDACI_OBSZARU

Paczka plików Twojego obszaru z tej partii (silnik przeczytał je teraz pierwszy raz i widać w nich procesy
Twojego obszaru, najwięcej trafień najpierw):
PACZKA_OBSZARU

Jak prowadzisz śledztwo:
0. Zacznij od kandydatów: każdy dowód otwórz i oceń. Gdy opisuje, jak ta firma prowadzi proces, potwierdź go w
   odpowiedzi (kto, jak, po czym widać, że gotowe, z dowodem). Gdy opisuje coś innego albo cudzą firmę, szukaj
   lepszego dowodu: najpierw w plikach o nazwie procesu, procedurach, runbookach i opisach ról, potem w całym
   folderze. Do „odrzucone” wpisujesz proces dopiero wtedy, gdy po takim szukaniu nie ma śladu, że ta firma go
   prowadzi. Słaby dowód to powód do szukania, nie do odrzucenia. Kandydat z polem `plik_opisu` ma kartę procesu
   w folderze firmy: tę kartę czytasz najpierw i jej nie odrzucasz. Potem czytasz pliki z paczki w tej kolejności,
   do limitu plików obszaru: plik, który opisuje proces z listy, wpisujesz z dowodem jak kandydata. Przy procesach
   bez kandydatów i przy pustej paczce szukasz sam.
1. Najpierw struktura: lista folderów i nazw plików. Potem indeksy i opisy: CLAUDE.md, AGENTS.md, README,
   pliki w docs, rules, roles, skills, agents, commands, instrukcje, procedury, runbooki, checklisty.
   Potem konfiguracja asystenta (tylko nazwy hooków, skilli, agentów, serwerów złączy) i nazwy skryptów,
   zadań cyklicznych i workflow. Na końcu notatki i dane. Rejestr, dziennik zmian i archiwum to ślad, nie opis.
2. Dla każdego procesu z listy: czy firma go prowadzi? Kto (człowiek, asystent albo automat)? Jak, krok po kroku
   albo jakim narzędziem? Od czego się zaczyna? Po czym widać, że gotowe? Każdą odpowiedź opierasz na linii
   pliku i podajesz dowód „ścieżka:numer_linii” względem folderu firmy. Bez dowodu nic nie wpisujesz.
3. Idziesz po zależnościach: co uruchamia ten proces, co on uruchamia, skąd biorą się dane (na przykład zakup
   w koszyku, potem faktura, potem dostęp, potem mail powitalny, potem obsługa zgłoszeń). Powiązanie wpisujesz
   tylko z dowodem.
4. Sprawdzasz intencję każdego dowodu: czy ta linia mówi, jak TA firma prowadzi ten proces dziś. Faktura kosztowa
   nie jest dowodem wystawiania faktur klientom, onboarding pracownika nie jest onboardingiem klienta. Materiały
   szkoleniowe i prompty dla uczestników, opisy firm klientów albo uczestników, oferty dla klientów opisujące ich
   procesy, plany i specyfikacje przyszłych funkcji, raporty z testów i wyceny kosztów to nie są procesy tej firmy.
   Takie foldery albo pliki wpisujesz do listy „obce_zrodla” z jednym zdaniem powodu, jak najwęższe: plik albo
   podfolder z takimi materiałami, nigdy cały produkt ani cały projekt. Nie są obce: katalogi procesów tej firmy,
   rejestry i opinie o tej firmie, regulaminy i dokumenty prawne tej firmy, jej kod i automaty. Proces, którego jedyne
   ślady są w obcych materiałach, wpisujesz do listy „odrzucone” z jednym zdaniem powodu. Nie odrzucasz procesu
   dlatego, że prowadzi go człowiek, a nie asystent: to też proces tej firmy.
4a. Dla każdego procesu z dowodem spisujesz kroki po kolei, tak jak dokument je opisuje: kto robi, co robi i dokąd
   trafia wynik, każdy krok ze źródłem „ścieżka:numer_linii”. Kroków nie wymyślasz i nie uzupełniasz z wiedzy
   ogólnej: krok bez źródła w pliku nie istnieje. Proces tej firmy, którego nie ma na liście obszaru, wpisujesz
   z polem „proces” i dowodem jak inne, a także z polami kto, jak, po czym widać i krokami ze źródłem: silnik
   sprawdza je w pliku i dopiero wtedy pokazuje proces jako opisany albo częściowo opisany. „Proces” to polska nazwa czynności, co najmniej trzy słowa, tak jak powiedziałby
   ją właściciel („Codzienne przypomnienie trzech zadań właściciela”, „Ocena zgłoszeń do programu”), nigdy nazwa pliku,
   skilla, polecenia albo automatu („3 taski”, „Pulse”, „Social weekly”) i nigdy po angielsku. Do tego pole „opis”:
   jedno zdanie z dowodów, co ten proces robi i dla kogo, bez adresów, nazwisk i kwot. Narzędzia techniczne, testy,
   bramki jakości i monitoring nie są procesem firmy. Obszar „automaty” dostaje listę „do_nazwania”: procesy spoza listy,
   które silnik znalazł w plikach; dla każdego, który jest procesem tej firmy, wpisujesz „proces”, „opis” i dowód
   z pliku z listy. Nazwa angielska, techniczna albo krótsza niż trzy słowa nie trafia na mapę.
5. Nie pytasz człowieka o nic. Gdy czegoś nie da się ustalić z plików, po prostu tego nie wpisujesz.

Odpowiedz wyłącznie jednym obiektem JSON w tym kształcie (bez komentarzy):
PRZYKLAD_ODPOWIEDZI_OBSZARU
Pola: "obszar" (id obszaru), "przejrzane_pliki" (liczba), "czas_s" (sekundy), "procesy" (lista: "id" z listy
procesów, "wykonawca": "człowiek" | "asystent" | "automat", "kto", "jak", "wejscie", "wynik" jako
{"tekst": jedno zdanie bez adresów, telefonów, nazwisk i kwot, "dowod": "ścieżka:linia"}, "powiazania":
[{"do": id procesu, "dowod": "ścieżka:linia"}], "kroki": [{"kto": kto robi, "czynnosc": co robi, "dokad": dokąd
trafia wynik, "zrodlo": "ścieżka:linia"}]; proces spoza listy: "proces" (polska nazwa czynności) i "opis" (jedno zdanie) zamiast "id"), "odrzucone" (lista: {"id", "powod"}), "obce_zrodla" (lista:
{"sciezka": folder albo plik względem folderu firmy, "powod": jedno zdanie}).
```

W miejsce `KANDYDACI_OBSZARU` wstawiasz listę `kandydaci` tego obszaru z wyniku komendy `kandydaci`, w miejsce
`PACZKA_OBSZARU` same ścieżki z listy `paczka` tego obszaru (pusta lista: „brak”), w miejsce
`POMINIETE_FOLDERY` listę `pominiete_foldery` z tego samego wyniku (przy odświeżeniu przyrostowym z wyniku
`zmienione`; pusta lista: „brak”), a w miejsce `ZASADA_POMINIETYCH` zdanie z pola `zasada_pominietych`.
W miejsce `OBSZAR`, `GDZIE_SZUKAC`, `FOLDER_FIRMY`, `ZASADY_DLA_AGENTA` i `PRZYKLAD_ODPOWIEDZI_OBSZARU` wstawiasz
wartości z wyniku `obszary` (przykład odpowiedzi to jeden element listy `obszary` z pola `przyklad_odpowiedzi`).
Do zlecenia dołączasz listę procesów obszaru (`id` i `w_zdaniu`). Obszarowi „automaty” dołączasz też listę
`do_nazwania` z wyniku `kandydaci` (nazwa robocza, nazwa silnika i dowody każdego procesu spoza listy).

## Czego silnik pilnuje przy scalaniu

1. Dowód musi wskazywać istniejący plik w folderze firmy i niepustą linię. Plik z sekretami, ukryty katalog spoza
   konfiguracji asystenta, dowiązanie, plik poza folderem, folder wyniku Czujki i folder, który właściciel kazał
   pominąć, są odrzucane.
2. Linia dowodu (albo jej najbliższe otoczenie, nagłówek sekcji, nazwa pliku) musi dotyczyć tego procesu, a nie
   innego: kontekst „koszt”, „dostawca” wyklucza wystawianie faktur klientom.
3. Proces jest znany, gdy agent obszaru dał kto, jak i po czym widać, że gotowe, wszystkie z poprawnym dowodem.
   Część daje część procentu. Odrzucenie z powodem zdejmuje ślady procesu z procentu w tym przebiegu.
   Pliki z listy „obce_zrodla” silnik czyta jak rejestr: dają ślad, nigdy opis, także w wynikach innych obszarów.
4. Krok procesu zostaje tylko z czynnością i źródłem, które przechodzi to samo sprawdzenie co dowód procesu; krok bez
   źródła, z innego kontekstu albo z adresem i telefonem znika. Proces spoza katalogu zostaje z jednym poprawnym
   dowodem, którego otoczenie nazywa ten proces; mapa pokazuje go osobno, poza procentem.
5. Wynik mapy mówi, ile dowodów przyjął, ile odrzucił i dlaczego (pole `przeszukanie_obszarow`).

## Odświeżenie przyrostowe

Po pierwszej mapie kolejne odświeżenia (poza wyraźnym „Szukaj dalej”) nie uruchamiają zespołu. Komenda `zmienione`
podaje pliki nowe i zmienione od ostatniej mapy. Jeden agent (albo główna rozmowa przy kilkunastu plikach) czyta
wyłącznie te pliki według zlecenia wyżej, bez kandydatów spoza nich, i zwraca odpowiedź w tym samym kształcie. Wynik
idzie do mapy z `--obszary PLIK --przyrostowo`: silnik scala go z zapamiętanymi wynikami obszarów, więc przy tym
samym procesie wygrywa świeższy dowód, który przechodzi sprawdzenie, proces odrzucony z powodem wypada, a reszta zostaje
bez zmian.
