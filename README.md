# articles-redactor

Skill dla [Claude Code](https://claude.com/claude-code) i zestaw małych skryptów do pisania artykułów poradnikowych dla portalu: od tematu, przez sprawdzenie każdego faktu u źródła, po makietę i szkic dla redakcji.

Powstał przy pisaniu stałego bloku o AI i automatyzacji w lokalnym portalu informacyjnym. Ta wersja jest ogólna: portal, autora i czytelnika ustawiasz w jednym pliku `config.json`.

Narzędzie niczego nie publikuje. Na końcu powstaje szkic, a publikuje człowiek z redakcji.

## Co dostajesz

| Część | Co robi |
|---|---|
| `skill/SKILL.md` | Proces dla Claude Code: wybór tematu, źródła z pierwszej ręki, forma, styl, zdjęcia, kontrola, szkic. |
| `tools/fact_table.py` | Tabela weryfikacji faktów: twierdzenie w tekście, dosłowny cytat ze źródła, źródło, miejsce, status. Z `--fetch` sprawdza, czy cytat naprawdę jest na stronie źródła. |
| `tools/build_mockup.py` | Makieta artykułu w jednym pliku HTML (zdjęcia osadzone, działa bez internetu) i czysty tekst do kontroli. Wyszukiwanie zdjęć w Pexels. |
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

## Instalacja (ok. 5 minut)

Potrzebujesz: Linuksa albo macOS (na Windowsie przez WSL), Pythona 3.9+ i Claude Code. Opcjonalnie: Java 17+ do LanguageTool, Pillow do zmniejszania zdjęć.

```bash
git clone https://github.com/kamiljan11/articles-redactor.git
cd articles-redactor
./setup.sh
```

`setup.sh`:

1. sprawdza Pythona,
2. tworzy `config.json` z wzoru (jeśli go nie ma),
3. podpina skill do `~/.claude/skills/articles-redactor`,
4. pomija LanguageTool, dopóki nie dodasz `--languagetool`.

Nie prosi o żadne klucze i niczego nigdzie nie wysyła.

Lokalna kontrola gramatyki (pobiera LanguageTool z oficjalnej strony languagetool.org, ok. 250 MB):

```bash
./setup.sh --languagetool
```

Sprawdź, czy wszystko działa (testy nie potrzebują internetu):

```bash
python3 -m unittest discover -s tests -v
```

## Pierwsze kroki

1. Uzupełnij `config.json`: nazwę i adres portalu, swoje dane autora, opis czytelnika, zakazane źródła. W polu `approved_experience` wpisz zdania o sobie, które wolno cytować. Skill nie dopisze nic spoza tej listy.
2. Jeśli chcesz szukać zdjęć, załóż darmowy klucz w [Pexels API](https://www.pexels.com/api/) i ustaw go jako zmienną środowiskową `PEXELS_API_KEY`. Nie wpisuj go do plików.
3. W Claude Code napisz na przykład: „Zaproponuj 5 tematów do serii AI od podstaw” albo „Napisz artykuł o ... według articles-redactor”.
4. Dostaniesz `article.json`, `makieta.html`, `fakty.md` i raport z kontroli. Przeczytaj tabelę faktów, zanim cokolwiek wyślesz redakcji.

Narzędzia działają też bez Claude Code:

```bash
python3 tools/fact_table.py examples/article.example.json fakty.md --html fakty.html
python3 tools/build_mockup.py build examples/article.example.json makieta.html
python3 tools/humanizer_check.py makieta.txt --article
python3 tools/lt_check.py makieta.txt
python3 tools/editorial_check.py examples/article.example.json --series ~/artykuly
```

Format pliku artykułu pokazuje `examples/article.example.json`.

## Słowniczek

| pojęcie | znaczenie |
|---|---|
| tabela faktów | lista `facts` w `article.json`: twierdzenie z tekstu, dosłowny cytat ze źródła, numer źródła, miejsce, status |
| VERIFIED | cytat jest w źródle (sprawdzone przez `--fetch` albo ręcznie z `manual_check`) |
| UNVERIFIED | źródło nie potwierdza albo nie dało się go otworzyć; zdanie trzeba przepisać albo usunąć |
| REMOVED | fakt wypadł z tekstu, wiersz zostaje jako ślad |
| `manual_check` | zapis, kto i kiedy sprawdził cytat ręcznie (PDF, strona za blokadą) |
| makieta | plik HTML z podglądem artykułu w układzie portalu, wszystko osadzone, działa offline |
| zimny czytelnik | czytanie tekstu jak ktoś, kto nic nie wie o temacie (`checklist/cold-reader.md`) |
| `approved_experience` | doświadczenia autora z `config.json`, które wolno wpisać do tekstu; innych się nie wymyśla |

Kod wyjścia 2 w każdym narzędziu = jest błąd do poprawienia; komunikat mówi, który wiersz albo pole. W `editorial_check.py` 2 = STOP: szkic nie idzie do redakcji, dopóki człowiek nie zdecyduje (zgoda na temat wrażliwy: pole `"sensitive_approved": true` w `article.json` tego artykułu, nie w `config.json`; publiczny kontakt instytucji: dokładny ciąg w liście `"editorial_allow"` w `article.json`). 1 = uwagi do raportu.

## Ograniczenia i założenia

- Narzędzia są pisane pod teksty po polsku: lista wytartych fraz w `humanizer_check.py`, domyślny język LanguageTool (`--lang pl-PL`), polskie cudzysłowy. Dla innego języka trzeba podmienić listę fraz i podać `--lang`.
- `--fetch` czyta tylko strony HTML przez http(s). PDF-y, skany i strony za logowaniem sprawdzasz ręcznie (`manual_check`).
- Porównanie cytatu ignoruje wielkość liter, podwójne spacje i rodzaj cudzysłowu. Nie wyłapie cytatu rozbitego na dwa akapity ani przepisanego innymi słowami, i dobrze: wtedy to już nie jest cytat.
- Makieta to podgląd, nie kopia strony portalu. Obrazy bierze z https albo z folderu artykułu, linki przepuszcza tylko http(s).
- `editorial_check.py` szuka słów i wzorców, nie rozumie tekstu. Temat wrażliwy opisany innymi słowami przejdzie, a słowo z listy w niewinnym zdaniu zatrzyma szkic: listy w `config.json` dopasuj do swojej serii. Powtórki porównuje z plikami `*.json` z tytułem i treścią w folderze serii (domyślnie `paths.workdir`). Brak tego folderu = STOP, bo kontrola, która się nie wykonała, wyglądałaby jak czysty wynik; artykuł spoza serii: `--no-series`.
- LanguageTool działa lokalnie i zostaje w tle po pierwszym użyciu (zatrzymasz go: `pkill -f org.languagetool.server.HTTPServer`).

## Bezpieczeństwo

- W repo nie ma i nie powinno być kluczy, haseł ani dostępów do CMS. `config.json`, `.env` i `vendor/` są w `.gitignore`.
- Klucze trzymasz w zmiennych środowiskowych albo w menedżerze haseł.
- Wgrywanie do CMS jest opisane jako krok ręczny, bo każdy portal ma inny system. Jeśli automatyzujesz je u siebie, daj narzędziu tylko szkice i własne teksty: bez publikowania, bez cudzych artykułów, bez danych użytkowników.
- CI sprawdza przy każdym pushu lint, testy i brak wzorców typowych tokenów.

## Rozwój

- Nowa uwaga redakcji albo czytelnika idzie jako kolejny punkt do `checklist/cold-reader.md`.
- Zmiana zasad pisania idzie do `skill/SKILL.md`, a zmiana limitów do `config.json`.
- Decyzje projektowe są w `docs/adr/`.

Licencja: MIT.
