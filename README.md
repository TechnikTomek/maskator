# Maskator

Darmowa, open-source'owa aplikacja na Windows do **anonimizacji dokumentów przed wysłaniem ich do AI**
(ChatGPT, Claude itp.) i **przywracania oryginalnych danych** w odpowiedzi, którą AI odeśle.
Działa w 100% offline – dokumenty nigdy nie opuszczają komputera.

> Nazwa robocza. Licencja: **AGPL-3.0-only**.

## Jak to działa

1. Upuszczasz plik: DOCX, PPTX, XLSX, PDF (także skany – tekst rozpoznaje wbudowany OCR), CSV, TXT lub MD.
2. Maskator podświetla dane wrażliwe (PESEL, NIP, REGON, IBAN, dowód, paszport, telefon, e-mail, adresy,
   karty, IP, URL, daty urodzenia, osoby, firmy i organizacje). Możesz zaznaczać tekst ręcznie (przeciągnij
   lewym przyciskiem myszy i wybierz kategorię) i odznaczać fałszywe trafienia.
3. Dla każdej encji lub całej kategorii wybierasz tryb:
   - **Formułka** – `Jan Nowak` → `[OSOBA_1]` (odwracalne),
   - **Zaczernienie** – `█████` (nieodwracalne; oryginał nie trafia nawet do sejfu),
   - **Fałszywe dane** – realistyczne, poprawne formalnie podmiany po polsku (odwracalne).
4. Eksport w tym samym formacie, z zachowanym formatowaniem i formułami, plus gotowa instrukcja dla AI.
5. Zakładka **Przywróć**: wrzucasz plik od AI albo wklejasz odpowiedź z czatu, a oryginały wracają na miejsce.

## Odporność przywracania

- **Sesja** ma ID z sumą kontrolną (`MSK-7F3K-92QD`) zapisane w metadanych (custom properties)
  i opcjonalnie w widocznej stopce. Literówki AI (O/0, I/1, spacje) są wykrywane i poprawiane.
- Gdy AI zgubi ID, sesja jest rozpoznawana po **odciskach HMAC fałszywek** i po **tokenach**, a w ostateczności
  wybierasz ją z listy.
- Tokeny są rozpoznawane w zmienionej postaci: `[Osoba_1]`, `OSOBA_1`, `[OSOBA 1]`, `Email-2`,
  a nawet odmienione `[OSOBY_1]`. W tym ostatnim przypadku wraca oryginał w dopełniaczu.
- **Odmiana fałszywek:** przy anonimizacji Maskator generuje pełną tabelę przypadków dla oryginału
  i fałszywki, więc „Piotra Zielińskiego” wraca jako „Jana Nowaka”, a „Agatą Sawicką” jako „Anną Wiśniewską”.
  Fałszywki są dobierane tak, żeby rozróżniały te same przypadki co oryginał. Nietypowe formy
  (np. zdrobnienia) są dopasowywane po rdzeniu i oznaczane w raporcie jako niepewne.
- Fałszywki są unikalne względem dokumentu **i całego sejfu**, więc przywracanie jest jednoznaczne.
- Tekst rozbity między runy formatowania jest składany w jedną całość przed wykrywaniem i podmianą.
- Raport po przywróceniu pokazuje liczbę podmian, miejsca niepewne, nieznane znaczniki i dane,
  których nie było w odpowiedzi. Każdą podmianę można poprawić ręcznie albo pominąć.

## Bezpieczeństwo i prywatność

- **Zero połączeń sieciowych.** Silnik komunikuje się z interfejsem wyłącznie przez stdin/stdout procesu
  i nie otwiera żadnych portów. CSP okna blokuje adresy zewnętrzne. Aplikacja nie ma telemetrii.
- **Sejf**: SQLite z mapami zaszyfrowanymi **AES-256-GCM**. Losowy klucz danych jest chroniony hasłem
  głównym (**Argon2id**). Opcjonalnie klucz trzyma **Menedżer poświadczeń Windows**, wtedy sejf odblokowuje się
  automatycznie. Jawnie w bazie są tylko ID sesji, daty i odciski HMAC.
- **Kontrola wycieków przy każdym eksporcie** przeszukuje wszystkie części pliku (XML, metadane, komentarze,
  wykresy, tabele przestawne) pod kątem oryginałów.
- Czyszczone są: autor, „ostatnio modyfikował”, firma, menedżer, ścieżka pliku na dysku autora,
  autorzy komentarzy i poprawek, szablon, **EXIF/XMP w obrazach** oraz **miniatura dokumentu**
  (pokazuje oryginalną treść).
- Anonimizowane są także miejsca, o których łatwo zapomnieć: **usunięty tekst w śledzonych zmianach**,
  kody pól i hiperłącza (`mailto:`), dane powiązanych kontrolek, **arkusz z danymi wykresu osadzony
  w DOCX/PPTX**, tekst alternatywny obrazów, układy i wzorce slajdów.
- Pliki **`.anonkey`** to zaszyfrowane hasłem kopie map, które pozwalają przywrócić dane na innym komputerze.

## Instalacja (Windows 10/11 x64)

Pobierz z zakładki **Releases** instalator `Maskator_x.y.z_x64-setup.exe` (NSIS) albo `.msi`.
Instalator tworzy skrót w menu Start i na pulpicie, deinstalator i skojarzenie plików `.anonkey`,
a w razie potrzeby doinstalowuje WebView2.

Instalator nie jest jeszcze podpisany certyfikatem, więc **SmartScreen** pokaże ostrzeżenie
„System Windows ochronił ten komputer”. Kliknij **Więcej informacji → Uruchom mimo to**. Darmowy podpis
dla projektów open source (np. SignPath.io) jest zaplanowany na etap 5.

## Dlaczego Tauri, a nie Electron

- Instalator jest kilkukrotnie mniejszy: Tauri korzysta z systemowego WebView2, a Electron dołącza własnego Chromium.
- Mniejsze zużycie pamięci, a Rust po stronie natywnej daje bezpieczny dostęp do Menedżera poświadczeń
  i kontrolę nad procesem silnika.
- Model uprawnień Tauri 2 pozwala oknu wyłącznie na wywołanie silnika i okna dialogowe plików.
- Najważniejsza część, czyli jakość redakcji PDF i zachowanie formatowania Office, i tak żyje w silniku
  w Pythonie (PyMuPDF, lxml), więc wybór powłoki nie wpływa na jakość wyniku.

## Architektura

```
apps/desktop/          Tauri 2 + React + TypeScript (UI, i18n PL/EN, tryb jasny/ciemny)
  src-tauri/           Rust: proces silnika (JSON-RPC po stdio), Menedżer poświadczeń, skojarzenia plików
engine/maskator_engine Python: cała logika (testowalna bez UI)
  core/                mapa sesji, tokeny, fałszywki, odmiana imion i nazwisk, kontrola wycieków
  detect/              walidatory z sumami kontrolnymi + wykrywanie
  formats/             TextUnit + adaptery: TXT/MD, CSV, XLSX, DOCX, PPTX (bezpośrednio XML w ZIP)
  restore/             rozpoznawanie sesji, dopasowanie odporne na AI, raport
  vault/               SQLite + AES-256-GCM + Argon2id, pliki .anonkey
samples/               fikcyjne pliki testowe (generuje scripts/make_samples.py)
scripts/               build silnika (PyInstaller), most deweloperski
.github/workflows/     testy + instalator Windows; publikacja w Releases przy tagu v*
```

Pliki OOXML są edytowane **bezpośrednio w XML wewnątrz ZIP**, a nie przez openpyxl przy zapisie,
bo openpyxl gubi wykresy, obrazy, tabele przestawne i część formatowania. Zmieniany jest wyłącznie tekst.
W formułach zmieniane są tylko literały w cudzysłowach. Po zmianie nazwy arkusza aktualizowane są odwołania
w formułach, nazwach zdefiniowanych i wykresach, a Excel przelicza skoroszyt przy otwarciu.

## Rozwój

Wymagania: Python 3.12, Node 20+, Rust stable, na Windows dodatkowo WebView2 i Build Tools for Visual Studio.

```bash
python -m venv engine/.venv
engine/.venv/bin/pip install -e "engine[dev]"     # Windows: engine\.venv\Scripts\pip
engine/.venv/bin/python -m pytest engine           # testy silnika
cd apps/desktop && npm install && npx tauri dev    # aplikacja (silnik z engine/.venv)
```

Budowa instalatora lokalnie (Windows):

```bash
python scripts/build_engine.py
cd apps/desktop && npx tauri build --config src-tauri/tauri.bundle.conf.json
```

Do pracy nad samym interfejsem w przeglądarce służy `scripts/dev_bridge.py`, uruchamiany razem z `npm run dev`.
To most HTTP na 127.0.0.1 **wyłącznie do developmentu**. Nie trafia do instalatora, a kod, który z niego
korzysta, jest usuwany z buildu.

## Testy

- walidatory PESEL/NIP/REGON/IBAN/Luhn/dowód/paszport, w tym generatory fałszywek,
- odmiana imion i nazwisk oraz odtwarzanie mianownika,
- spójność mapowania: ta sama wartość dostaje ten sam zamiennik, także w trybie batch dla wielu plików,
- **pełny cykl**: anonimizacja → symulowana odpowiedź AI (odmiana, wielkie litery, inny zapis tokenów,
  numery bez separatorów, zmieniona kolejność) → przywrócenie → porównanie z oryginałem,
- **zero wycieków**: eksportowany plik, łącznie z każdą częścią XML i metadanymi, nie zawiera żadnego oryginału,
- sejf: złe hasło, klucz z Menedżera poświadczeń, szyfrowanie na dysku, `.anonkey` między komputerami.

## Plan

1. ✅ Szkielet aplikacji, XLSX/CSV/TXT, 3 tryby, sejf, przywracanie, CI z instalatorem Windows
2. ✅ DOCX i PPTX: akapity i tabele, nagłówki/stopki, przypisy, komentarze, śledzone zmiany, kody pól,
   hiperłącza, notatki prelegenta, SmartArt, wykresy z osadzonym arkuszem danych, tekst alternatywny, EXIF w obrazach
3. ✅ PDF: prawdziwa redakcja (tekst usuwany z treści strony, zamiennik nakładany w tym samym miejscu),
   komentarze, pola formularzy, metadane, załączniki; wiele firm w jednym dokumencie (formy prawne polskie
   i zagraniczne, fundacje/stowarzyszenia, P.H.U., nazwy w cudzysłowie, samodzielne i odmienione wzmianki).
   ✅ Skany PDF: OCR (Tesseract wbudowany w MuPDF, polski model dołączony do programu), zamiany usuwają
   piksele obrazu pod spodem, wynik zostaje PDF-em; kontrola wycieków czyta też obraz wyniku.
   ✅ Kopia zapasowa całej historii do jednego pliku `.anonkey` (Ustawienia) z kontrolą siły hasła,
   weryfikacją zapisu i podglądem: szyfrogram w pliku obok historii, którą widać po podaniu hasła.
4. ✅ Lepsze wykrywanie: osoby przy tytułach („Panie Kowalski”, „pana Jerzego”, „mec. Nowak”, „dr Zielińska”)
   i inicjałach („J. Mazur”) – scalane z pełnym imieniem i nazwiskiem w jedną osobę; hasła, loginy i klucze
   (`hasło:`, `password=`, klucze API OpenAI/Anthropic/GitHub/AWS/Google/Stripe/Slack, JWT, klucze prywatne,
   hasła w adresach baz danych); numer KRS; adresy z „al.”, „ul. 3 Maja”.
5. NER (spaCy/ONNX), profile reguł, ulepszony batch
6. Podpis instalatora, MSI per-machine dla firm, ARM64

## Licencja

AGPL-3.0-only – zobacz `LICENSE` i `THIRD_PARTY_LICENSES.md`.
