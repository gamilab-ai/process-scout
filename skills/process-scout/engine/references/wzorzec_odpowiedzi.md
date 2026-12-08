# Wzorzec odpowiedzi Czujki: blok wyboru

Złoty standard bloku wyboru z 12.10.2026: tak ma wyglądać każde menu i każda lista opcji po mapie.

## Wzorzec

Jedno menu wszędzie: przy każdym powrocie i na końcu każdej odpowiedzi po wykonanej opcji, także po pierwszej mapie.

```
Co robimy?
1. Szukaj dalej: przejrzę folder jeszcze raz i odświeżę mapę.
2. Pokaż mapę: procent pokrycia i co jest w czujka/mapa.html.
3. Następny krok: jedno pytanie, które podniesie procent.
4. Opinia dla nas: napisz AI Biznes Lab, co poprawić w Czujce.

Wystarczy numer.
```

Przy powrocie po co najmniej tygodniu od ostatniej wizyty nad menu stoi jedna linia przypomnienia, a menu zostaje bez zmian (od 0.1.34, po pomiarze powrotów z 13.11.2026):

```
Minęło 9 dni od ostatniej wizyty, a mapa ma 52,7%. Jeden ruch na dziś: wybierz 1, a przejrzę folder i pokażę, co się zmieniło na mapie.

Co robimy?
1. Szukaj dalej: przejrzę folder jeszcze raz i odświeżę mapę.
2. Pokaż mapę: procent pokrycia i co jest w czujka/mapa.html.
3. Następny krok: jedno pytanie, które podniesie procent.
4. Opinia dla nas: napisz AI Biznes Lab, co poprawić w Czujce.

Wystarczy numer.
```

Drugi poziom, tylko po wyborze 3 „Następny krok”, w tym samym stylu:

```
Gdzie szukamy dalej?
1. Gmail: zajrzę do tematów maili.
2. Jedno pytanie do Ciebie.
3. Dwa pytania dla osoby z zespołu: Ania.
4. Coś innego: powiedz, gdzie szukać.

Wystarczy numer.
```

Po wyborze opcji z wiadomością do osoby z zespołu (drugi poziom opcji 3) Czujka daje gotową wiadomość do skopiowania i, najwyżej raz, jedno zdanie o wersji dla zespołu na końcu odpowiedzi (moment zespołowy, od 0.1.35):

```
Ania wie, jak u Was wygląda fakturowanie klientów. Żeby to opisać, brakuje mi dwóch rzeczy.

Cześć. Opisuję, jak w firmie wygląda fakturowanie klientów. Dwa krótkie pytania:
1. Od czego zaczynasz i skąd to przychodzi?
2. Po czym poznajesz, że sprawa jest załatwiona?
Wystarczy kilka zdań. Dzięki.

Wyślij tę wiadomość do: Ania, na przykład mailem albo na komunikatorze. Gdy odpowie, wklej odpowiedź tutaj.

Ten proces zna ktoś z Twojego zespołu. W wersji dla zespołu ta osoba dokłada swoją mapę do Twojej. Chcesz rozwiązanie dla całej firmy? Napisz na kontakt@aibizneslab.pl
Nie chcesz takich podpowiedzi? Napisz „wyłącz podpowiedzi o zespole”.
```

Po przejrzeniu całego folderu, gdy mapa ma braki, pierwsza pozycja menu prowadzi przez braki po kolei (decyzja z 20.10.2026: prosta linia do 100%), a reszta menu zostaje bez zmian. Przy jednym braku pozycja brzmi „1. Do 100% brakuje 1 procesu: przejdźmy go teraz.”, a gdy zostały tylko procesy przekazane osobom z zespołu, „1. Do 100% brakuje N procesów: czekam na odpowiedzi zespołu.”:

```
Co robimy?
1. Do 100% brakuje 38 procesów: przejdźmy je po kolei.
2. Pokaż mapę: procent pokrycia i co jest w czujka/mapa.html.
3. Następny krok: jedno pytanie, które podniesie procent.
4. Opinia dla nas: napisz AI Biznes Lab, co poprawić w Czujce.

Wystarczy numer.
```

Przed pierwszym pytaniem serii Czujka szuka brakujących procesów w plikach, każdego osobno (zgłoszenie z 20.10.2026: seria zapytała „Jak u Was wygląda wykonywanie usługi albo produktu dla klienta?”, choć opis był w plikach, a robią to asystenci firmy). Opis, który pliki nazywają po swojemu, pokazuje jedną listą do potwierdzenia, każdy proces jedną linią zwykłymi słowami, i pyta raz. Bez „tak” taki opis nie liczy się do procentu:

```
W plikach znalazłem opis 3 procesów. Sprawdź, czy dobrze rozumiem:

1. Realizacja usługi albo wytwarzanie: Właściciel prowadzi warsztaty z grupą, po warsztacie asystent poprawia materiały; gotowe, gdy uczestnicy mają poprawione materiały.
2. Baza klientów i kontaktów: System sam zapisuje klientów z zakupów i zapisów, biurko scala duplikaty; gotowe, gdy klient ma jeden rekord.
3. Kontakt po wysłanej ofercie: Asystent sprzedaży, tego samego dnia pisze do każdego, kto kliknął i nie kupił.

Po „tak” mapa wzrośnie z 74,8% do 78,9%.
Zgadza się? Napisz „tak” albo numery, które mam poprawić.
```

Ekran serii pyta już tylko o procesy bez opisu w plikach: jedno zdanie, gdzie Czujka szukała, jedno pytanie o jeden proces zwykłymi słowami, jedno zdanie po co i pięć odpowiedzi. Proces wskazany numerem do poprawy wraca pierwszy, z tym, co Czujka znalazła („W plikach znalazłem: „…”. Napisz, jak jest naprawdę.”). Po każdej odpowiedzi jedna linia postępu, na przykład `74,3% → 75,6%, zostało 37.`, i od razu następne pytanie, bez pełnej mapy:

```
Szukałem w instrukcjach asystentów, opisach ról i procedurach. Nie znalazłem opisu.
Jak u Was wygląda obserwowanie konkurencji?
Dzięki niemu wiesz, czym się wyróżniasz i kiedy konkurencja zmienia ceny albo ofertę.

1. Robimy tak: jednym zdaniem kto, jak i po czym widać, że gotowe.
2. Nie prowadzimy tego.
3. Robi to ktoś inny: dam Ci dwa pytania do przekazania.
4. Pomiń na razie.
5. Nie mamy tego, ale chcemy zrobić.

Wystarczy numer albo jedno zdanie.
```

Mapa mówi wprost, czym jest lista Czujki i skąd biorą się nowe procesy (decyzja z 20.10.2026, po zdaniach „40 ponad te 73, tylko w Twojej firmie” i „40 Waszych procesów spoza typowej listy”, których nikt nie rozumiał). Procent dotyczy tylko listy Czujki, więc mapa nie ocenia po nim całej firmy, a obok procentu stoją opisane procesy łącznie. Przykład nowego procesu pochodzi zawsze z mapy tej firmy:

```
Mapa firmy: 91,4% listy Czujki, opisanych procesów łącznie: 74
Finanse i księgowość: 100%
Sprzedaż: 88,9%

Czujka ma listę 70 rzeczy, które robi prawie każda firma, na przykład faktury, ZUS czy odpowiadanie klientom. Listę ułożyło AI Biznes Lab i co tydzień ją rozwija. U Was opisane do końca: 62 procesy. Częściowo opisane: 4. Same ślady: 4. U Was znalazła jeszcze 12 innych rzeczy, których na jej liście w ogóle nie było, bo ich nie znała, na przykład degustacje herbaty w sklepie.
```

Kafelki na karcie mapy: „z listy Czujki opisane do końca”, „z listy Czujki opisane częściowo”, „z listy Czujki jeszcze bez opisu” i „nowych procesów, których Czujka wcześniej nie znała”. Bez słów „typowa lista”, „spoza katalogu” i „ponad te N”.

Po odpowiedzi „3. Robi to ktoś inny” ekran mówi, do kogo wysłać wiadomość i którędy (zgłoszenie z 20.10.2026: „ale jakiej osobie to wysłać?”). Kanał bierze się z plików firmy, gdy instrukcje asystenta albo opis zespołu mówią, którędy pisać do tej osoby. Bez imienia Czujka najpierw pyta jednym zdaniem „Kto u Was zajmuje się tym: fakturowanie klientów? Podaj imię tej osoby, a dam Ci wiadomość do niej.” i niczego nie zapisuje:

```
74,3% → 75,6%, zostało 37.

Wyślij tę wiadomość do: Magda, na przykład przez @biuro albo na WhatsAppie. Gdy odpowie, wklej odpowiedź tutaj.

> Cześć. Opisuję, jak w firmie wygląda fakturowanie klientów. Dwa krótkie pytania:
> 1. Od czego zaczynasz i skąd to przychodzi?
> 2. Po czym poznajesz, że sprawa jest załatwiona?
> Wystarczy kilka zdań. Dzięki.
```

Gdy odpowiedź mówi, że ta sytuacja zdarza się rzadko albo dawno jej nie było, także z imieniem innej osoby (zgłoszenie z 20.10.2026: „To pytanie od Magdy, ja nie pracuje z kontraktorami, ale tez super malo ich nowych zatrudniamy.”, potem „czy musimy o to pytać Magdę teraz skoro nie mamy takich sytuacji”), Czujka zapisuje proces jako rzadki słowami właściciela, bez wiadomości do tej osoby, i od razu pyta o następny proces:

```
74,3% → 75,0%, zostało 36. Zapisałem wdrażanie nowej osoby w zespole jako sytuację rzadką, Twoimi słowami, więc nie liczę tego do procentu i więcej o to nie pytam.

Przejrzałem folder firmy i nie znalazłem pełnego opisu tej pracy.
Jak u Was wygląda planowanie marketingu i jego budżetu?
```

Gdy zdanie może mówić o rzadkich błędach, a nie o rzadkiej sytuacji („Robi to Ania, rzadko się myli”), Czujka niczego nie zapisuje i najpierw pyta:

```
Twoja odpowiedź: „Robi to Ania, rzadko się myli”. Czy dobrze rozumiem, że wdrażanie nowej osoby w zespole zdarza się u Was rzadko? Napisz „tak”, a zapiszę tę odpowiedź jako sytuację rzadką i nie będę o to pytać. Napisz „nie”, a zapiszę ją jak każdą inną odpowiedź.
```

Odpowiedź, w której inna osoba to robi („robi to Ania”, „Magda to robi”), dalej daje wiadomość do tej osoby jak wyżej.

Gdy firma tego jeszcze nie ma, ale chce to zrobić (zgłoszenie z 07.11.2026: przy czterech odpowiedziach właściciel wybierał „Pomiń na razie”, a to samo pytanie wracało w kółko), odpowiedź 5 zapisuje proces jako plan. Procent się nie zmienia, bo plan nie jest opisem, proces stoi na mapie w części „Procesy, które dopiero planujecie”, a seria i następny krok już o niego nie pytają. „Pomiń na razie” dalej wraca na koniec kolejki:

```
74,3% → 74,3%, zostało 37. Zapisałem obserwowanie konkurencji jako plan: jeszcze tego nie macie, ale chcecie to zrobić. Procent się nie zmienia, bo plan nie jest opisem, i w serii już o to nie pytam.
```

Odpowiedź „nie prowadzimy” da się cofnąć (uwaga użytkownika z 22.10.2026: wpis zdejmował proces z mapy na stałe, także gdy później opisał go w plikach). Ekran po „2” mówi, że sam opis w plikach procesu nie przywróci, a mapa wypisuje takie procesy w części „Procesy, których u Was nie ma”. Po „przywróć proces” Czujka odpowiada jednym zdaniem i po odświeżeniu mapy pyta o ten proces. Plan wraca bez odświeżania mapy, a pod zdaniem od razu stoi pytanie o ten proces:

```
74,3% → 74,5%, zostało 36. Zdjąłem ten proces z mapy. Sam opis w plikach firmy go nie przywróci. Gdy zaczniecie to robić, napisz „przywróć proces” i jego nazwę.
```

```
Przywróciłem na mapę: obserwowanie konkurencji, zapisane wcześniej jako „nie prowadzimy”. Za chwilę odświeżę mapę, a jeśli w opisie czegoś brakuje, zapytam o to.
```

```
Przywróciłem do pytań serii: obserwowanie konkurencji, zapisane wcześniej jako plan.

Do 100% brakuje 37 procesów. Pytam o jeden proces naraz, najpierw o te, które najbardziej podniosą procent. Możesz przerwać w każdej chwili, zapamiętam miejsce.

Szukałem w instrukcjach asystentów, opisach ról i procedurach. Nie znalazłem opisu.
Jak u Was wygląda obserwowanie konkurencji?
Dzięki niemu wiesz, czym się wyróżniasz i kiedy konkurencja zmienia ceny albo ofertę.

1. Robimy tak: jednym zdaniem kto, jak i po czym widać, że gotowe.
2. Nie prowadzimy tego.
3. Robi to ktoś inny: dam Ci dwa pytania do przekazania.
4. Pomiń na razie.
5. Nie mamy tego, ale chcemy zrobić.

Wystarczy numer albo jedno zdanie.
```

## Zasady każdego bloku wyboru

1. Najwyżej 4 opcje.
2. Każda opcja to jedna linia, najwyżej około 70 znaków, bez drugiego zdania.
3. Menu „Co robimy?” jest jedno i zawsze to samo, z Opinią jako 4; zmienia się tylko pierwsza pozycja po przejrzeniu całego folderu. Punkt 4 mówi wprost, że to opinia dla AI Biznes Lab, nie funkcja Czujki (13.10.2026, użytkownik ze Skool: „10 minut mi zajęło, żeby ogarnąć, że punkt nr 4 to feedback do Was, myślałem, że to funkcja Czujki »opisz mi, czego brakuje«… warto napisać »feedback do nas«”). Opcje „gdzie szukać” nie kończą odpowiedzi po mapie: pojawiają się dopiero po wyborze 3.
4. Blok stoi na końcu odpowiedzi, ma krótki nagłówek („Co robimy?”, a na drugim poziomie „Gdzie szukamy dalej?”), a ostatnia linia to „Wystarczy numer.”, oddzielona od opcji pustą linią (bez niej Markdown dokleja ją do ostatniej opcji i aplikacja pokazuje ją z wcięciem). Pod nią nic.
5. Co dokładnie zrobi opcja (na przykład tylko odczyt, bez treści maili) Czujka mówi jednym zdaniem dopiero po wyborze tej opcji.
6. Menu i każdy tekst dla człowieka daje silnik w jednym polu, a asystent pokazuje go bez zmian.
7. Lista do potwierdzenia po doborze braków nie jest blokiem wyboru: ma tyle pozycji, ile procesów Czujka znalazła, numery wskazują procesy do poprawy, a odpowiedź to „tak” albo numery.
8. Ekran serii do 100% nie jest blokiem wyboru: to pięć odpowiedzi na jedno pytanie o jeden proces, a ostatnia linia to „Wystarczy numer albo jedno zdanie.”.

## Dlaczego działa

Krótko: człowiek widzi wybór w sekundę. Cztery wybory: nie trzeba czytać listy. Jedno menu: człowiek zawsze wie, gdzie jest, i Opinia jest zawsze pod ręką. Szczegóły dopiero po wyborze: na głównym ekranie nie ma ściany tekstu, a człowiek dostaje wyjaśnienie wtedy, gdy go potrzebuje.
