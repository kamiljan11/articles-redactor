# articles-redactor

**Pomocnik do pisania poradników, w których każdą liczbę i cytat da się pokazać palcem w źródle.** Dla dziennikarzy i marketerów piszących po polsku, którzy pracują z [Claude Code](https://claude.com/claude-code). Nie musisz programować: wystarczy wkleić kilka poleceń do terminala.

Mówisz Claude'owi, o czym ma być artykuł. Dostajesz tekst, podgląd strony (makietę) i tabelę, w której przy każdym fakcie stoi dosłowny cytat ze źródła:

| Twierdzenie w tekście | Cytat ze źródła (dosłownie) | Źródło | Status |
|---|---|---|---|
| (przykład) Straty wyniosły 3 252 247 zł | „straty w wysokości 3 252 247 zł” | (1) Sprawozdanie instytucji, s. 7 | VERIFIED |

Niczego nie publikuje: powstaje szkic, a publikuje człowiek z redakcji.

**Najkrótsza instalacja** (gdy masz już Pythona, gita i Claude Code):

```bash
git clone https://github.com/kamiljan11/articles-redactor.git
cd articles-redactor
./setup.sh
```

Po minucie masz umiejętność w Claude Code i możesz obejrzeć tabelę i makietę przykładowego artykułu ([pierwsze uruchomienie](#pierwsze-uruchomienie)).

## Co dostajesz

| Część | Co robi |
|---|---|
| `skill/SKILL.md` | Proces dla Claude Code: wybór tematu, źródła z pierwszej ręki, forma, styl, zdjęcia, kontrola, szkic. |
| `tools/fact_table.py` | Tabela weryfikacji faktów: twierdzenie w tekście, dosłowny cytat ze źródła, źródło, miejsce, status. Z `--fetch` sprawdza, czy cytat naprawdę jest na stronie źródła. |
| `tools/build_mockup.py` | Makieta artykułu w jednym pliku HTML (zdjęcia osadzone, czytelna też bez internetu) i czysty tekst do kontroli. Wyszukiwanie zdjęć w Pexels. |
| `tools/humanizer_check.py` | Wyłapuje typowe ślady tekstu pisanego przez AI (długie myślniki, wytarte frazy, „nie X, tylko Y”) i mierzy rytm zdań. |
| `tools/lt_check.py` | Gramatyka i ortografia lokalnym LanguageTool. Tekst nie opuszcza Twojego komputera. |
| `tools/editorial_check.py` | Kontrola redakcyjna przed wysłaniem szkicu: temat wrażliwy, dane osobowe (PESEL, telefon, e-mail), powtórki w serii (tytuł, śródtytuł, „Lekcja:”, miejsce na zdjęciu), tytuł oskarżający, brak źródła urzędowego. Reguły w `config.json` › `editorial`. Pomysł za [wirtualny-dziennikarz](https://github.com/arkadieus/wirtualny-dziennikarz) Arkadiusza Dworaka (MIT). |
| `checklist/cold-reader.md` | Lista kontrolna dla „czytelnika na zimno”, czyli osobnego agenta, który czyta gotowy tekst bez wiedzy o pisaniu. |
| `config.example.json` | Wzór konfiguracji: portal, autor, czytelnik, zakazane źródła, limity tytułu i leadu. |

## Dlaczego tabela faktów jest najważniejsza

Każda liczba, data, kwota, nazwa i cytat w tekście dostaje wiersz w tabeli:

| # | Twierdzenie w tekście | Cytat ze źródła (dosłownie) | Źródło | Miejsce | Status | Kontrola |
|---|---|---|---|---|---|---|
| 1 | (przykład) Straty wyniosły 3 252 247 zł | „straty w wysokości 3 252 247 zł” | (1) Sprawozdanie instytucji | s. 7 | VERIFIED | quote found |

Cytat kopiujesz ze źródła słowo w słowo. Jeśli takiego zdania w źródle nie ma, zdanie w tekście wypada albo trzeba je przepisać. Skrypt kończy się błędem, gdy:

- przypis w tekście nie ma cytatu w tabeli,
- cytat jest pusty albo nie da się go znaleźć na stronie źródła,
- źródło jest na Twojej liście zakazanych domen (np. konkurencyjny portal zamiast oryginału).

Stron, które blokują automatyczne czytanie (403, Cloudflare), skrypt nie obchodzi. Fakt z takiego źródła (albo z PDF) jest błędem, dopóki nie otworzysz źródła sam i nie dopiszesz do faktu `"manual_check": "kto, kiedy, strona"`, albo nie zmienisz statusu na UNVERIFIED.

## Zanim zaczniesz

| Potrzebujesz | Uwagi |
|---|---|
| Linux albo macOS; na Windowsie [WSL](https://learn.microsoft.com/windows/wsl/install) | Sprawdzone tylko na Linuksie (Ubuntu 24.04). macOS i WSL nie były sprawdzane. |
| Python 3.9 lub nowszy i git | polecenia niżej |
| [Claude Code](https://code.claude.com/docs/en/quickstart) z płatnym kontem (subskrypcja Claude albo Claude Console) | bez niego działają same skrypty, ale artykułu nie napiszesz |
| Java 17+, curl, unzip (opcjonalnie) | tylko do kontroli gramatyki |
| Pillow (opcjonalnie) | tylko do zmniejszania zdjęć |

Terminal to okno, w które wpisujesz polecenia (macOS: program „Terminal”; Windows: „Ubuntu” po instalacji WSL). Wklejaj po jednej linii i naciskaj Enter. Pythona i gita zainstalujesz tak:

```bash
# Ubuntu i WSL (poprosi o Twoje hasło do komputera)
sudo apt update
sudo apt install python3 git

# macOS (otworzy okno instalatora)
xcode-select --install
```

## Instalacja (ok. 5 minut)

```bash
git clone https://github.com/kamiljan11/articles-redactor.git
cd articles-redactor
./setup.sh
```

`setup.sh` sprawdza Pythona, tworzy `config.json` z wzoru (jeśli go nie ma) i podpina umiejętność do `~/.claude/skills/articles-redactor`. Nie prosi o klucze, nie wymaga `sudo` i niczego nie wysyła. Na końcu zobaczysz `Done.` oraz uwagę, że kontrola gramatyki została pominięta: to normalne.

## Pierwsze uruchomienie

Przykładowy artykuł jest w repo (`examples/article.example.json`), o nikim nie mówi i niczego nie musisz uzupełniać. W folderze `articles-redactor` wklej:

<!-- test:first-run -->
```bash
python3 tools/fact_table.py examples/article.example.json fakty.md --html fakty.html
python3 tools/build_mockup.py build examples/article.example.json makieta.html
python3 tools/humanizer_check.py makieta.txt --article
python3 tools/editorial_check.py examples/article.example.json --no-series
```

Co powinno wyjść:

1. `"status": "OK"` i plik `fakty.html` z tabelą faktów.
2. `"status": "OK"` i plik `makieta.html`: otwórz go dwuklikiem.
3. `"verdict": "FIX"`: kontrola stylu celowo znajduje w przykładzie coś do poprawienia.
4. Dwie linie `uwaga:` (brak źródła urzędowego, pominięte powtórki). To nie błąd.

## Twój pierwszy artykuł

1. Otwórz `config.json` w prostym edytorze: `nano config.json` (zapis: Ctrl+O i Enter, wyjście: Ctrl+X), na macOS możesz też `open -e config.json`. Wpisz portal, swoje dane, czytelnika i zakazane źródła. Zmieniaj tylko to, co stoi w cudzysłowach po dwukropku. W `approved_experience` wpisz zdania o sobie, które wolno cytować; umiejętność nie dopisze nic spoza tej listy.
2. Załóż folder na artykuły: `mkdir -p ~/artykuly`.
3. Uruchom `claude` i napisz na przykład: „Zaproponuj 5 tematów do serii AI od podstaw” albo „Napisz artykuł o ... według articles-redactor”.
4. Dostaniesz `article.json`, `makieta.html`, `fakty.md` i raport z kontroli. Przeczytaj tabelę faktów, zanim cokolwiek wyślesz redakcji.

### Dodatki (opcjonalne)

Kontrola gramatyki na Twoim komputerze (pobiera LanguageTool ze strony languagetool.org, ok. 250 MB). Na Ubuntu i WSL:

```bash
sudo apt install default-jre curl unzip
./setup.sh --languagetool
python3 tools/lt_check.py makieta.txt
```

Na macOS zainstaluj najpierw Javę 17 lub nowszą.

Zdjęcia: załóż darmowy klucz w [Pexels API](https://www.pexels.com/api/) i ustaw go jako zmienną środowiskową `PEXELS_API_KEY`. Nie wpisuj go do plików.

Testy narzędzi (bez internetu): `python3 -m unittest discover -s tests -v`, na końcu `OK`.

## Gdy coś nie działa

| Widzisz | Co zrobić |
|---|---|
| `command not found: git` albo `python3` | zainstaluj je poleceniami z „Zanim zaczniesz” |
| `STOP: Nie ma folderu serii` | `mkdir -p ~/artykuly`, a dla tekstu spoza serii dodaj `--no-series` |
| `LanguageTool not found` | najpierw `./setup.sh --languagetool` (patrz „Dodatki”) |
| `java missing`, `curl missing`, `unzip missing` | `sudo apt install default-jre curl unzip`, potem jeszcze raz |
| `source 1 not read (HTTP Error ...)` przy `--fetch` | otwórz źródło sam, potwierdź cytat i dopisz `manual_check` (patrz wyżej) |
| `pip: command not found` | na Ubuntu nie potrzebujesz pip: `sudo apt install python3-pil` |

## Aktualizacja i usunięcie

Aktualizacja: w folderze `articles-redactor` wpisz `git pull`. Twój `config.json` zostaje.

Usunięcie: `rm ~/.claude/skills/articles-redactor` (to tylko skrót), potem skasuj folder `articles-redactor`. Najpierw zabierz z niego swoje pliki. Artykuły w `~/artykuly` zostają.

## Gdzie są pliki, co wychodzi do internetu, jakie ma uprawnienia

- Pliki: folder repo (`config.json`, `vendor/`), skrót w `~/.claude/skills`, Twoje artykuły w `~/artykuly` (zmienisz w `config.json` › `paths`).
- Claude Code wysyła to, nad czym pracujesz (temat, tekst, przeczytane źródła), do usługi Anthropic. Nie dawaj mu materiałów, których nie wolno tam wysłać, np. danych informatora.
- Same skrypty łączą się z internetem tylko wtedy, gdy: `fact_table.py --fetch` otwiera strony źródeł, `build_mockup.py` pobiera zdjęcie podane jako adres albo szuka w Pexels, `setup.sh --languagetool` pobiera program.
- Otwarta w przeglądarce makieta pobiera czcionki z Google Fonts. Bez internetu użyje czcionek z komputera.
- Skrypty działają z Twoimi uprawnieniami i nie używają `sudo`.

## Słowniczek

| pojęcie | znaczenie |
|---|---|
| tabela faktów | lista `facts` w `article.json`: twierdzenie z tekstu, dosłowny cytat ze źródła, numer źródła, miejsce, status |
| VERIFIED | cytat jest w źródle (sprawdzone przez `--fetch` albo ręcznie z `manual_check`) |
| UNVERIFIED | źródło nie potwierdza albo nie dało się go otworzyć; zdanie trzeba przepisać albo usunąć |
| REMOVED | fakt wypadł z tekstu, wiersz zostaje jako ślad |
| `manual_check` | zapis, kto i kiedy sprawdził cytat ręcznie (PDF, strona za blokadą) |
| makieta | plik HTML z podglądem artykułu w układzie portalu, zdjęcia osadzone |
| zimny czytelnik | czytanie tekstu jak ktoś, kto nic nie wie o temacie (`checklist/cold-reader.md`) |
| `approved_experience` | doświadczenia autora z `config.json`, które wolno wpisać do tekstu; innych się nie wymyśla |

Kod wyjścia 2 w każdym narzędziu = jest błąd do poprawienia; komunikat mówi, który wiersz albo pole. W `editorial_check.py` 2 = STOP: szkic nie idzie do redakcji, dopóki człowiek nie zdecyduje (zgoda na temat wrażliwy: pole `"sensitive_approved": true` w `article.json` tego artykułu, nie w `config.json`; publiczny kontakt instytucji: dokładny ciąg w liście `"editorial_allow"` w `article.json`). 1 = uwagi do raportu.

## Ograniczenia i założenia

- Narzędzia są pisane pod teksty po polsku: lista wytartych fraz w `humanizer_check.py`, domyślny język LanguageTool (`--lang pl-PL`), polskie cudzysłowy. Dla innego języka trzeba podmienić listę fraz i podać `--lang`.
- `--fetch` czyta tylko strony HTML przez http(s). PDF-y, skany i strony za logowaniem sprawdzasz ręcznie (`manual_check`).
- Porównanie cytatu ignoruje wielkość liter, podwójne spacje i rodzaj cudzysłowu. Nie wyłapie cytatu rozbitego na dwa akapity ani przepisanego innymi słowami, i dobrze: wtedy to już nie jest cytat.
- Makieta to podgląd, nie kopia strony portalu. Obrazy bierze z https albo z folderu artykułu, linki przepuszcza tylko http(s).
- `editorial_check.py` szuka słów i wzorców, nie rozumie tekstu. Temat wrażliwy opisany innymi słowami przejdzie, a słowo z listy w niewinnym zdaniu zatrzyma szkic: listy w `config.json` dopasuj do swojej serii. Powtórki porównuje z plikami `*.json` z tytułem i treścią w folderze serii (domyślnie `paths.workdir`). Brak tego folderu = STOP, bo kontrola, która się nie wykonała, wyglądałaby jak czysty wynik; artykuł spoza serii: `--no-series`.
- Makieta ma polskie daty i napisy.
- LanguageTool działa lokalnie i zostaje w tle po pierwszym użyciu (zatrzymasz go: `pkill -f org.languagetool.server.HTTPServer`).

## Bezpieczeństwo

- W repo nie ma i nie powinno być kluczy, haseł ani dostępów do CMS. `config.json`, `.env` i `vendor/` są w `.gitignore`.
- Klucze trzymasz w zmiennych środowiskowych albo w menedżerze haseł.
- Wgrywanie do CMS jest opisane jako krok ręczny, bo każdy portal ma inny system. Jeśli automatyzujesz je u siebie, daj narzędziu tylko szkice i własne teksty: bez publikowania, bez cudzych artykułów, bez danych użytkowników.
- CI sprawdza przy każdym pushu lint, testy (także instalację i pierwsze uruchomienie z tego pliku) i brak wzorców typowych tokenów.

## Rozwój

- Nowa uwaga redakcji albo czytelnika idzie jako kolejny punkt do `checklist/cold-reader.md`.
- Zmiana zasad pisania idzie do `skill/SKILL.md`, a zmiana limitów do `config.json`.
- Decyzje projektowe są w `docs/adr/`.

## Pomoc i licencja

Coś nie działa albo czegoś brakuje: [zgłoś na GitHubie](https://github.com/kamiljan11/articles-redactor/issues) albo napisz na hello@kamiljan.com. Dołącz polecenie i to, co wypisało, bez haseł i bez treści, których nie chcesz pokazywać.

Licencja: [MIT](LICENSE).

## In English

A Claude Code skill and a few Python tools for writing how-to articles **in Polish** with every fact checked against a quoted source. For journalists and marketers. It publishes nothing. The text checks and the instructions are Polish; to use it for another language you would have to replace them.
