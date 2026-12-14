<img src="app/pct/resources/app.png" alt="" width="72" align="left">

# Secure Coaching Session AI Transcription

Turn recordings of your coaching sessions into transcripts on your own Windows computer, privately and offline.

Created by Panos Malakoudis, Citium Solutions ([citiumsolutions.co.uk](https://www.citiumsolutions.co.uk)).

<br clear="left">

## Download

> **Test version.** The app is in alpha testing: it works, but it hasn't been tested widely yet. Keep your original recordings until you have checked each transcript, and please tell Panos Malakoudis about anything that goes wrong, without any client details.

**[Download from the Releases page](../../releases)**: `SecureCoachingTranscription-Setup-<version>.exe`, for 64-bit Windows 10 or 11. Test versions are marked *Pre-release*. Your browser may warn you that the file isn't commonly downloaded: [here's how to keep it](#getting-past-the-warnings).

Each release lists the installer's SHA-256 fingerprint. To check your download, open PowerShell in your Downloads folder and run `Get-FileHash .\SecureCoachingTranscription-Setup-<version>.exe`, then compare the result with the release notes.

## What it does

- Transcribes a recording of a session (Zoom, Teams, a voice memo, MP3, M4A, WAV, MP4 and more), labels each line Coach or Client and adds a timestamp at every change of speaker.
- Lets you check and correct the transcript while the recording plays, with the words highlighted as they are spoken.
- Works in about 100 languages, and makes a line-by-line English translation when ICF or a mentor coach needs one.
- Saves the files ICF asks for in a performance evaluation, or that a mentor coach needs: the recording as an MP3 and the word-for-word transcript as a Word document.
- Can make an anonymised copy for supervision or training. This is optional; ICF needs the word-for-word version.

## Privacy

- **Nothing about your sessions goes online.** Transcription and translation run on the computer's own processor. The transcriber blocks itself from the internet, and Setup can add a Windows Firewall rule that blocks it a second time.
- **Update check.** When the app starts, and when you choose **Help > Check for updates**, a small separate program asks GitHub whether a newer version is out. It sends nothing about you or your sessions, and it never installs anything: the app tells you, and you decide. You can turn off the check at start-up in Settings.
- **Everything is encrypted.** Recordings, transcripts and consent records are kept encrypted (AES-256-GCM) with a passphrase only you know, plus a recovery key.
- **The AI does not learn from your sessions.** The speech models are fixed files that run on the computer; nothing is sent to the people who made them.

Setup downloads the app's parts once: the Python runtime from python.org (checked for its signature), the libraries from pypi.org and the speech models from Hugging Face and GitHub. Every download is checked, by its signature or its SHA-256 fingerprint, before it is used. Nothing about you or your sessions is sent anywhere.

## Installing

### Getting past the warnings

The installer isn't code-signed yet, so Microsoft doesn't recognise it, and your browser and Windows warn you about it. The warnings mean that Microsoft hasn't seen the file often, not that anything is wrong with it. To be sure you have the real file, compare its fingerprint with the release notes, as described under [Download](#download).

**1. Keep the download.** In Microsoft Edge, the download stops with a warning that the file isn't commonly downloaded. Point at the download, click **…** (More actions), then **Keep**.

<img src="docs/images/install-1-edge-keep.png" alt="Edge's list of downloads: the Setup file's menu is open, with Keep outlined" width="440">

**2. Keep it anyway.** Edge asks you to make sure you trust the file. Click the small arrow next to **Delete**, then **Keep anyway**.

<img src="docs/images/install-2-edge-keep-anyway.png" alt="Edge's box asking you to make sure you trust the file: the arrow next to Delete and Keep anyway are outlined" width="330">

In Google Chrome, the warning appears in the list of downloads: choose to keep the file.

**3. Open the file.** Click **Open file**, or open it from your Downloads folder.

<img src="docs/images/install-3-edge-open-file.png" alt="Edge's list of downloads with Open file outlined" width="330">

**4. Run it.** If Windows says it protected your PC, click **More info**, then **Run anyway**.

**If Windows says Smart App Control blocked it:** newer Windows 11 computers can block apps that aren't signed yet, with no option to run them anyway. Please tell Panos Malakoudis. A signed version will fix this.

### Setup, updates and removing the app

1. Run the Setup file, as above. Setup needs no administrator rights.
2. Setup checks the computer, asks which languages you coach in, and ticks the speech models it recommends. It downloads about 1.9 GB, or up to 6.7 GB with every optional model.
3. To update, run the newer Setup and choose **Update**. Your sessions, settings and models are kept. An installation under the earlier name, Private Coaching Transcriber, is moved to the new name.
4. To uninstall, use Windows **Settings > Apps > Installed apps**, or run Setup again and choose **Uninstall**. You choose whether to keep your encrypted sessions or delete them.

The full guide is in [Guide.pdf](Guide.pdf).

## Needs

64-bit Windows 10 or 11, 8 GB of memory (4 GB with the Light model), and about 2.2 GB of free disk space (7.1 GB with every optional model).

## About ICF

The app is designed around the ICF Code of Ethics (2025), ICF's guidance on using AI in coaching practice, and ICF's credentialing requirements for recordings and transcripts. It is not made, endorsed or certified by the International Coaching Federation. You remain responsible for your ethical and legal obligations, including your clients' consent.

## Feedback and problems

If you're testing this version, please send your feedback to Panos Malakoudis directly. For a security problem, see [SECURITY.md](SECURITY.md). Never include real client recordings, transcripts or names.

## Building from source

See [BUILDING.txt](BUILDING.txt).

## Licence

Copyright © 2026 Citium Solutions Limited. All rights reserved.

The app is built on open-source software and models, each used under its own licence; they are listed in [app/THIRD-PARTY-NOTICES.txt](app/THIRD-PARTY-NOTICES.txt).
