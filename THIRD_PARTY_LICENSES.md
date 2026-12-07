# Zależności i licencje

Maskator jest wydany na licencji **AGPL-3.0-only** (plik `LICENSE`). Wszystkie poniższe licencje są z nią zgodne.

## Silnik (Python, dołączany do instalatora)

| Biblioteka | Licencja | Do czego |
|---|---|---|
| lxml | BSD-3-Clause | edycja XML w plikach OOXML |
| openpyxl | MIT | generowanie plików przykładowych i testy |
| Faker | MIT | realistyczne fałszywe dane (pl_PL) |
| cryptography | Apache-2.0 / BSD-3-Clause | AES-256-GCM |
| argon2-cffi | MIT | Argon2id (klucz z hasła głównego) |
| cffi | MIT | zależność argon2-cffi |
| PyMuPDF (MuPDF) | AGPL-3.0 | odczyt i prawdziwa redakcja PDF – to ona wymusza AGPL dla całości |
| Tesseract OCR (wbudowany w MuPDF) + model `pol.traineddata` z tessdata_fast | Apache-2.0 | rozpoznawanie tekstu na skanach PDF |
| Python (CPython) | PSF-2.0 | interpreter dołączany przez PyInstaller |
| PyInstaller (bootloader) | GPL-2.0 z wyjątkiem dla bootloadera | pakowanie silnika |

Planowane w kolejnych etapach: python-docx / python-pptx (MIT), **spaCy** (MIT) + model `pl_core_news_*` (GPL-3.0).

## Aplikacja desktopowa

| Biblioteka | Licencja |
|---|---|
| Tauri 2 (+ tauri-plugin-dialog) | MIT / Apache-2.0 |
| keyring (Rust) | MIT / Apache-2.0 |
| serde, serde_json, tokio | MIT / Apache-2.0 |
| React, React DOM | MIT |
| Vite, TypeScript (tylko build) | MIT / Apache-2.0 |
| Microsoft Edge WebView2 (instalowany przez bootstrapper) | licencja Microsoft – komponent systemowy |
