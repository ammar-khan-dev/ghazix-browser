# Windows x64 build

Use a clean checkout on Windows with CPython 3.11.9 x64, the runtime versions in requirements.txt, and Inno Setup 6.7.3 from https://jrsoftware.org/inno-setup/downloads. The compiler is free for this noncommercial university project. Keep the compiler outside the payload. Use the notices under packaging/licenses and the release guide templates in release-final/.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -q
.\packaging\build_windows.ps1 -Compiler 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
.\.venv\Scripts\python packaging/measure.py dist-final/GhaziX/GhaziX.exe acceptance full
```

Run at the project root in PowerShell. Use an absolute compiler path for the chosen installation. Build tools install into .build-tools. Start from an empty build-tool directory to change versions. Builds replace dist-final/GhaziX and named outputs in release-final. Archive previous candidates separately. The program uses a GUI bootloader and an inspectable one-directory runtime. Retain _internal. The ZIP uses DEFLATE and Setup uses LZMA2. UPX is disabled.

Run measurements sequentially with a fresh output name each time. The full check uses temporary user storage, local test HTTP responses, local Ollama discovery and synthetic Qt window captures. The shorter check omits the full argument. Both store reports in a new GX-check-* directory in Windows TEMP. The measurement script copies the results to docs/day9b. Avoid concurrent runs. Never change the diagnostic switches to regular startup for destructive tests.

Inspect the file manifest and review all screenshots before recompiling the academic archive with .venv\Scripts\python packaging/bundle.py source. Verify SHA256SUMS.txt again after changes. No signing certificate, installer compiler or external model is part of the source archive.
