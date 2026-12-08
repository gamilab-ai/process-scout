# Tryb czatu 5 pytań (R2), język angielski (R6) i tryb wtyczki katalogowej

Ten plik otwieraj po cichu, gdy rozmowa działa bez dostępu do lokalnego folderu firmy (czat albo wtyczka katalogowa), gdy właściciel odmówił przeglądu plików i wybrał mapę z rozmowy, albo gdy rozmowa toczy się po angielsku (`Process Scout` by `Gami Lab`).

### Tryb 5 pytań bez dostępu do folderu lokalnego (R2)

Gdy w środowisku czatu lub wtyczki nie ma dostępu do lokalnego dysku, albo właściciel odmówi zgody na odczyt folderu firmy i poprosi o mapę z samej rozmowy:

1. Nie otwierasz, nie listujesz i nie czytasz żadnego pliku na dysku.
2. Na starcie uruchom (bez pokazywania komendy):
   `python3 "KATALOG_TEGO_SKILLA/czujka_klient.py" start --bez-folderu --jezyk JEZYK` (dodaj `--tryb-wtyczki` w trybie wtyczki katalogowej).
   Silnik zwraca tryb `rozmowa_5_pytan` i gotowe pole `tekst` z pięcioma pytaniami diagnostycznymi (branża i wielkość, narzędzia, kto co robi, co boli najbardziej, gdzie są dokumenty). Pokazujesz pole `tekst` bez zmian.
3. Gdy właściciel odpowie w jednej wiadomości (każde pytanie może pominąć), uruchom (bez pokazywania komendy):
   `python3 "KATALOG_TEGO_SKILLA/czujka_klient.py" mapa --bez-folderu --jezyk JEZYK --branza "ODP1" --narzedzia "ODP2" --kto-co-robi "ODP3" --co-boli "ODP4" --dokumenty "ODP5" --krotko`.
4. Silnik buduje mapę w pamięci wyłącznie na bazie 5 odpowiedzi i listy 102 procesów w 8 obszarach (`przejrzane_pliki: 0`, zero otwartych i zero wysłanych plików firmy). Pokazujesz pole `tekst` bez zmian.
5. Odpowiedzi z rozmowy są śladem procesu, nigdy pełnym opisem (pokrycie udokumentowane zaczyna od 0%). Mapa pokazuje wykryte ślady, główny obszar ograniczenia z pytania 4, pierwsze braki oraz opcjonalną informację, że skan lokalnego folderu tylko do odczytu jest możliwy później, jeśli właściciel uruchomi narzędzie lokalnie.

### Warstwa angielska R6 (`Process Scout` by `Gami Lab`)

1. Gdy użytkownik pisze po angielsku albo wywołuje narzędzie frazą angielską (`Process Scout`, `Gami Lab`, `Company Process Map`, `process map`, `map my company`, `company processes`, `business processes`, `operational gaps`), ustaw `--jezyk en` w komendach `start`, `wywiad` i `mapa`.
2. Wszystkie ekrany EN, 5 pytań, 8 obszarów, 102 procesy i angielskie słowa rozpoznawania pochodzą z pliku pakietu `katalog/czujka_i18n_en_v1.json`. Polski pozostaje jedynym kanonicznym wzorcem produktu.
3. Przy logowaniu w trybie angielskim (`Process Scout` by `Gami Lab`) wywołuj `czujka_dostep.py send-code --email EMAIL --brand gamilab --lang en` (po instalacji z parametrem `--brand gamilab --lang en` znacznik lokalny `~/.config/aibl/czujka-locale.json` ustawia ten sygnał również automatycznie), żeby jednorazowy kod logowania przyszedł po angielsku od `Gami Lab` (`support@gamilab.ai`).
4. Zachowujesz wszystkie granice prywatności: zero wysyłanych plików firmy, zero treści rozmów na serwerach AI Biznes Lab, brak własnych twierdzeń o usługach dostawcy AI i brak znaków obcych marek w nazwie produktu.

### Wyłączenie lokalnego self-updatera w trybie wtyczki katalogowej

1. Gdy narzędzie działa jako wtyczka z katalogu (flaga `--tryb-wtyczki` / `--plugin-mode`, zmienna środowiskowa `CZUJKA_PLUGIN_MODE=1`, `CLAUDE_PLUGIN_ROOT`, `OPENAI_PLUGIN_ROOT` albo obecność `plugin.json` / `.claude-plugin/plugin.json`), lokalny mechanizm samoaktualizacji (`czujka_secure_installer.py`) jest całkowicie wyłączony.
2. Komenda `start` nie uruchamia wtedy `check-version`, `check-skill` ani `apply-skill` i nigdy nie zapisuje kopii skilla w katalogu domowym. Aktualizacje wtyczki dostarcza wyłącznie katalog wtyczek przez numer wersji paczki.
3. Jeśli właściciel w trybie wtyczki zapyta o aktualizację, odpowiedz jednym zdaniem, że w trybie wtyczki aktualizacje przychodzą automatycznie przez katalog wtyczek i nic nie instalujesz lokalnie.
