# Setup under Wine (Linux only)

Clicks through Setup.exe under Wine, with small stand-ins for the runtime's `python.exe` and `pythonw.exe`,
so Setup's pages, progress bar, cancel, failure message, update, move from the old name and uninstaller can be
tested on Linux. On Windows, test Setup itself instead (see the checklist in CLAUDE.md).

Needs Wine, Xvfb, xdotool, ImageMagick (`import`) and mingw-w64:

    x86_64-w64-mingw32-gcc -O2 -o /tmp/stub/python.exe stub.c -lcomctl32
    x86_64-w64-mingw32-gcc -O2 -mwindows -o /tmp/stub/pythonw.exe gui.c
    Xvfb :99 -screen 0 1024x768x24 &
    python3 wine_setup_test.py dist/SecureCoachingTranscription-Setup-<version>.exe /tmp/shots install

Modes: install, install-old, cancel, fail, maintain-update, maintain-uninstall, migrate, uninstall-keep,
uninstall-delete. WINEPREFIX and STUB_DIR change where the Wine prefix and the stand-ins are.
