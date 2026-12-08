# Karta roku „Mój rok z AI 2026”

Czytasz ten plik po cichu, gdy właściciel prosi o kartę roku (`karta roku`), i tylko wtedy, gdy `start` z sekcji 0 pokazał menu. Komendy uruchamiasz bez pokazywania ich człowiekowi.

## 1. Najpierw zgoda, P0

Czujka obiecuje, że czyta tylko folder firmy. Karta roku liczy coś innego: lokalne statystyki pracy z agentami AI na tym komputerze (historię rozmów w Claude Code i w Codex). Dlatego przed każdą kartą pada pytanie, także gdy właściciel już kiedyś się zgodził:

1. Uruchom `python3 "KATALOG_TEGO_SKILLA/czujka_klient.py" karta-roku`. Komenda niczego nie czyta i nie pobiera, zwraca tylko pole `tekst` z pytaniem: „Czy mogę policzyć statystyki Twojej pracy z AI? Liczby zostają u Ciebie.”
2. Pokaż to pytanie dokładnie w tym brzmieniu i nic więcej. Czekasz na odpowiedź.
3. Zgodą jest wyłącznie „tak” (także „tak, licz”). Każda inna odpowiedź, także „ok”, pytanie albo warunek, nie jest zgodą: odpowiadasz jednym zdaniem (liczby powstają na tym komputerze, liczby i treść rozmów nie trafiają do AI Biznes Lab, z aibizneslab.pl pobierane są tylko publiczne obrazki karty) i pytasz jeszcze raz tym samym zdaniem.
4. Przy „nie”: `python3 "KATALOG_TEGO_SKILLA/czujka_klient.py" karta-roku --nie` i pokaż pole `tekst` bez zmian.
5. Nigdy nie uruchamiasz `rok_z_ai_karta.py` wprost i nigdy nie dodajesz `--tak` bez „tak” właściciela w tej rozmowie, w odpowiedzi na to pytanie.

## 2. Podgląd po „tak”

`python3 "KATALOG_TEGO_SKILLA/czujka_klient.py" karta-roku --tak --podglad` (z limitem czasu polecenia co najmniej 5 minut, liczy do minuty). Pokaż nazwę typu, liczbę główną z podpisem, trzy statystyki i nazwy z `typy_do_wyboru` (pole `m` albo `k`, identyfikator `typ` tylko do `--typ`). Zapytaj jednym zdaniem, czy zapisać tak, czy z innym pasującym typem, wyglądem A, B albo C albo żeńską formą nazwy. Zgoda z punktu 1 obejmuje ten podgląd i zapis tej jednej karty, więc o statystyki nie pytasz drugi raz w tej samej prośbie.

## 3. Zapis

`python3 "KATALOG_TEGO_SKILLA/czujka_klient.py" karta-roku --tak --folder "FOLDER_FIRMY"` plus wybrane `--typ`, `--wyglad`, `--forma k`. Pokaż: `Karta gotowa: <ścieżka 4:5> (do posta) i <ścieżka 9:16> (do relacji). Otwórz pliki. Możesz je pokazać, komu chcesz.`

Karta trafia do folderu `czujka/karty-roku/` w folderze firmy i nigdy nie nadpisuje wcześniejszej. Pobrane obrazki karta trzyma w `~/.cache/aibl-karta-roku/`. Liczby powstają na tym komputerze i zostają na nim. Z aibizneslab.pl karta pobiera tylko publiczne ilustracje dobrane do zainstalowanych programów AI Biznes Lab; liczb ani treści rozmów nie wysyła. Udostępnia wyłącznie sam właściciel, gdy zechce pokazać plik.

## 4. Błąd

Pokaż jednym zdaniem linię `BŁĄD:` z wyniku, bez komendy i bez ścieżek technicznych. Potem menu „Co robimy?”.
