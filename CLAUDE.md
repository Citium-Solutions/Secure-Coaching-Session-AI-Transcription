# Secure Coaching Session AI Transcription

An offline Windows app that turns recordings of coaching sessions into transcripts the way ICF asks (Coach and Client labels, timestamps, an English translation), keeping everything encrypted on the coach's own computer. Created by Panos Malakoudis, Citium Solutions. It was called Private Coaching Transcriber up to version 1.0.7.

Panos owns the project. He is an executive coach and ICF mentor coach, not a developer: explain things in plain English, keep him informed, and ask before anything that can't be undone or that other people will see (publishing a release, pushing to `main`).

## Ground rules

1. **Never touch real client data.** Panos's own computer has the installed app with real, encrypted sessions in `%LOCALAPPDATA%\SecureCoachingTranscription` (and `%LOCALAPPDATA%\PrivateCoachingTranscriber` for 1.0.7 and earlier). Never open, read, list, copy, move or delete anything there, and never run the app, a test or a tool without `PCT_DATA_DIR` pointing somewhere else.
   - Tests: every test imports `tests/_paths.py` first, which points the data folder, `LOCALAPPDATA` and `XDG_DATA_HOME` at a throwaway folder. Run them with `tests/run_all.py`.
   - Trying the app: `python tools/run_dev.py` uses `.dev-data/` in this folder.
   - Test audio is synthetic (`tests/data`, made with Piper TTS). Never commit recordings, transcripts, names or anything else about clients.
2. **Don't run Setup, the uninstaller or the installed app on Panos's own Windows account without asking.** That's his real installation. Test Setup in Windows Sandbox (see the checklist below), not in another account on his computer: every account shares the firewall rule, which Setup finds by name, so uninstalling a test copy would remove the rule that protects his real installation.
3. **The transcriber stays offline.** `app/pct/offline.py` switches off the app's own network access at start-up (loopback stays open). Only separate programs go online, and they all go through `app/pct/downloads.py`:
   - Setup (`installer/`)
   - the model manager (`app/model_manager.pyw`)
   - the update check (`app/check_updates.py`)

   The app never imports network code. It starts those programs and reads their answers. Keep it that way.
4. **`settings.json` and the logs are not encrypted.** Nothing about clients goes there: only preferences and languages. That includes file and folder names (a folder can be named after a client), so the export folder is not saved, and the log records an error's kind and place, never its message.
5. **Everything Setup downloads is pinned and checked by SHA-256**: Python packages in `installer/requirements-win.txt` (installed with `--require-hashes`), models in `app/models.json`. Never switch to "latest".
6. **Wording**: plain English for coaches, UK spelling (anonymised, licence), short sentences. The explanations in `app/pct/explain.py` appear in the app, the first-run screens and the guide. Change them there, then rebuild the guide. Claims about privacy must stay exactly true. For example, say "nothing about your sessions goes online", not "nothing goes online", because the update check goes online.
7. **Versions**: `x.y.z` for releases, `x.y.z-alpha.n` or `-beta.n` for test versions. A test version shows as "1.0.8 (alpha 1)" and is published as a GitHub pre-release.

## Where things are

| Path | What it is |
|---|---|
| `app/main.pyw` | The transcriber. Its code is in `app/pct/` (each module starts with a one-line description). |
| `app/pct/ui/` | Screens and dialogs (PySide6, Fusion style plus a style sheet in `theme.py`). |
| `app/model_manager.pyw` | Adds and removes speech models. A separate program, run with the runtime's `python.exe`. |
| `app/check_updates.py` | Asks GitHub for the published versions and prints one line of JSON. A separate program. |
| `app/models.json` | The pinned speech models: source, size, SHA-256, licence. |
| `installer/setup/setup.nsi` | Setup.exe (NSIS 3): its pages, the update-or-uninstall page and the uninstaller. |
| `installer/setup_backend.py` | Setup's downloading half: libraries, models, speed test, offline self-test. Drives Setup's progress bar. |
| `installer/install.py` | Steps shared with Setup, and a command-line installer. |
| `installer/requirements-win.txt` | The runtime's Python packages, pinned with hashes. |
| `tools/` | `make_guide.py` (Guide.pdf), `package.py` (builds Setup into `dist/`), `run_dev.py`, `make_setup_art.py` and `flatten_logo.py` (Setup's pictures, at five display scales, and the logo; these need cairo: on Windows, MSYS2's `mingw-w64-x86_64-cairo` and `-librsvg` plus `cairocffi` and `cairosvg` from pip, or use Linux). |
| `tests/` | `run_all.py`, `_paths.py` and test recordings in `data/`. |
| `docs/releases/` | The release notes as published. |
| `README.md`, `README.txt`, `Guide.pdf`, `CHANGELOG.md`, `SECURITY.md`, `BUILDING.txt` | The GitHub page, the read-me installed with the app, the user guide, what changed, the security policy, build notes. |

## Setting up to develop (Windows)

1. Python 3.12, 64-bit, from python.org (the app's runtime is Python 3.12).
2. In this folder:
   ```
   py -3.12 -m venv .venv
   .venv\Scripts\activate
   python -m pip install --require-hashes --only-binary=:all: --no-deps -r installer\requirements-win.txt
   python -m pip install -r requirements-dev.txt
   ```
   The first install matches how Setup installs the packages (`--no-deps`). `pip check` then reports huggingface-hub and onnxruntime as missing. That's expected: Setup leaves them out too.
3. NSIS 3 with 64-bit support, to build Setup. Setup is a 64-bit program, and the official download from nsis.sourceforge.io has only the 32-bit parts, so use MSYS2's NSIS:
   ```
   winget install MSYS2.MSYS2
   C:\msys64\usr\bin\bash.exe -lc "pacman -Syuu --noconfirm"
   C:\msys64\usr\bin\bash.exe -lc "pacman -S --needed --noconfirm mingw-w64-x86_64-nsis"
   ```
   Run the second line twice the first time. `tools/package.py` finds it in `C:\msys64`. On Linux, the distribution's `nsis` package works.
4. GitHub CLI (`gh`), signed in as Panos, for releases.
5. Speech models: the tests and `run_dev.py` use the installed app's models (`%LOCALAPPDATA%\Programs\SecureCoachingTranscription\models`) read-only, or `PCT_TEST_MODELS` / `PCT_MODELS_DIR` if set. Don't download into the installed app's models folder. To try the model manager, set `PCT_MODELS_DIR` to `.models`.

## Trying, testing, checking

- `python tools/run_dev.py` runs the app with its own data in `.dev-data/`. It's a separate vault, so use a test passphrase. `python tools/run_dev.py models` runs the model manager.
- `python tests/run_all.py` runs the everyday tests (a couple of minutes). Add:
  - `--models` for the end-to-end tests with real speech models (slow),
  - `--network` for the update-check lock test (it starts a local web server, so Windows Firewall may ask about it),
  - `--shots` for screenshots in `.shots/`. Look at them after changing the interface.
- `python -m ruff check .` is a quick check for mistakes (unused or undefined names). Keep it clean.
- The same two checks, `python -m ruff check .` and `python tests/run_all.py`, run on GitHub on a Windows machine for every pull request and every push to `main` (`.github/workflows/tests.yml`). That machine has no speech models, so the model tests skip there.
- New tests are scripts: `import _paths` on the first line, `... OK` printed at the end, and an entry in the lists in `run_all.py`.

## Building Setup

1. Set the version in `app/pct/__init__.py` (`__version__`), `installer/install.py` (`VERSION`), `Install.cmd` (the title line) and `README.txt` (the first lines). `setup.nsi` reads it itself.
2. Add an entry at the top of `CHANGELOG.md`.
3. If `explain.py` or the guide changed, run `python tools/make_guide.py`. It needs the Carlito font on Linux, or Calibri on Windows.
4. Run `python tools/package.py`. It writes `dist/SecureCoachingTranscription-Setup-<version>.exe` and `dist/SHA256SUMS-<version>.txt`, and scans the file with Windows Defender. Builds aren't byte-identical, so a checksum belongs to the exact file you upload. If Defender flags a build (its machine learning sometimes does, for unsigned installers: 1.0.8-alpha.4 had to be withdrawn), the script deletes it; build again and the next one is usually clean. Never publish a flagged build.
5. Test it on Windows with the checklist below.

## Releasing on GitHub

Repository: `Citium-Solutions/Secure-Coaching-Session-AI-Transcription`. It's public, with Issues off (testers send feedback to Panos directly), immutable releases on and private vulnerability reporting on.

1. Copy the latest file in `docs/releases/` to `docs/releases/<version>.md` and update the file name, the SHA-256, What's new (from `CHANGELOG.md`) and the notes on updating. Commit it.
2. With Panos's agreement, push the code to `main`.
3. Create a draft:
   ```
   gh release create v<version> --repo Citium-Solutions/Secure-Coaching-Session-AI-Transcription --target main --draft --prerelease --title "Secure Coaching Session AI Transcription <version as shown in the app>" --notes-file docs/releases/<version>.md dist/SecureCoachingTranscription-Setup-<version>.exe dist/SHA256SUMS-<version>.txt
   ```
   Leave out `--prerelease` for a full release.
4. Check the draft with `gh api repos/Citium-Solutions/Secure-Coaching-Session-AI-Transcription/releases`. Each file's `digest` must match the SHA-256 in the notes.
5. Ask Panos, then publish with `gh release edit v<version> --repo Citium-Solutions/Secure-Coaching-Session-AI-Transcription --draft=false`. Once published, the files and the tag can't be changed.
6. The tag must be exactly `v<version>`: the update check (`app/pct/versions.py`) reads tag names. Someone on a test version is offered newer test versions and releases. Someone on a release is offered releases only.

## Testing on Windows before a release

Use Windows Sandbox, never Panos's own account or another account on his computer (see ground rule 2). Test with the recordings in `tests/data`, never real ones.

- Install: Setup's pages, the computer check, downloads, the speed test, the Finish page. Unsigned builds show "Windows protected your PC": choose More info, then Run anyway.
- Update over the previous release: Setup shows "Already installed" with Update. Sessions, settings and models are kept.
- Update while the app is open: an idle app closes by itself when Setup reaches the Closing page (which is then not shown). During a transcription, or with a window such as the consent record open, Setup's Closing page waits and carries on when that is finished.
- Uninstall from Settings > Apps and from Setup: once keeping sessions, once deleting them.
- The firewall rule: Windows asks for permission, and Tools > Privacy check shows the rule.
- A session from start to finish: add a recording, transcribe, check and correct, translate, Files for ICF, other formats, an anonymised copy.
- Help > Check for updates (needs internet). The notice at start-up only appears when a newer release exists.

## How it works, briefly

- **Vault** (`pct/vault.py`): AES-256-GCM. The key is wrapped with scrypt from the passphrase, and there's a recovery key. Sessions are in `pct/store.py`, the consent record first.
- **Speech**:
  - faster-whisper (CTranslate2, int8) for transcription: Standard is large-v3 turbo, Highest accuracy is large-v3, Light is small.
  - Silero VAD for finding speech, and pyannote segmentation plus NeMo TitaNet (sherpa-onnx) for telling speakers apart.
  - M2M100 1.2B for English translation from 85 languages, with Whisper's own translation for the other 14.
- **Jobs** (`pct/jobs.py`): one at a time, off the screen thread, at below-normal priority, keeping the computer awake (`pct/power.py`).
- **Small screens**: `pct/ui/screen_fit.py` shrinks every window to the space above the taskbar as it opens (installed at start-up in `pct/app.py` and `model_manager.pyw`). Where a window can still be too short, its contents scroll and its buttons stay in view: `scrolling_body()` and `scroll_area()` in `pct/ui/common.py`. Build new dialogs with `scrolling_body()` and add them to the list in `tests/test_screen_fit.py`, which checks every window at 1214 x 603 (Windows Sandbox) and 1280 x 672 (a 1920 x 1080 laptop at 150%). `tests/shot_small_screen.py` (with `--shots`) shows the tallest ones at the smaller size.- **Setup**:
  - It installs per user, with no administrator rights, and registers in Settings > Apps.
  - It gets the Python embeddable runtime with `get-runtime.ps1`, which checks its Authenticode signature, then installs pip from `installer/wheels` and the pinned packages and models.
  - It finishes with a speed test and an offline self-test.
  - Before it replaces the app's files, Setup asks the app to close with a registered Windows message (`pct/setup_link.py` answers 1 for closing, 2 for busy, 3 for a window open in the app; `AskAppToClose` in `setup.nsi`). Setup never ends the app by force.
  - An optional firewall rule blocks the runtime's `pythonw.exe`. The model manager and the update check use `python.exe`, so the rule doesn't block them.
- **Moving from the old name** (1.0.8): Setup renames the install folder and the firewall rule. The app moves the sessions folder the first time it starts (`pct/paths.py`, `_find_data_dir`).
- **Update check**: `pct/ui/updates.py` starts `check_updates.py` with QProcess at start-up (if switched on) and from Help > Check for updates. It shows a notice and only ever opens this repository's releases page. It never downloads or installs anything.

## Decisions so far

- Retention: the coach decides and is responsible. "Help me choose" gives general information, not legal advice.
- Anonymised copies are optional, and the app says they aren't an ICF requirement.
- The app never updates itself. The check at start-up is on by default and can be turned off in Settings or on the first-run screen.
- No GitHub Issues. Feedback goes to Panos.
- Not code-signed yet, so SmartScreen warns. One option is Azure Artifact Signing as Citium Solutions Limited.
- The copyright belongs to Citium Solutions Limited, not Panos personally: in `README.md` and Setup's file details (`COPYRIGHT` in `setup.nsi`). Citium Solutions Limited is also the publisher in Settings > Apps and Setup's file details (`PUBLISHER` in `setup.nsi` and `installer/install.py`). The credits still say "Created by Panos Malakoudis".
- Removed in 1.0.8:
  - "Questions the coach asked", which counted question marks and was unreliable.
  - The "Languages your sessions are in" setting. The language list now follows recent use, and Speech models recommends models from Setup's answer and the languages used.
