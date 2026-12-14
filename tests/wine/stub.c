/* Stands in for runtime\python.exe when testing Setup.exe under Wine. */
#include <windows.h>
#include <commctrl.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <tlhelp32.h>
static void who(FILE *log) {
    DWORD me = GetCurrentProcessId(), parent = 0;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    PROCESSENTRY32 pe; pe.dwSize = sizeof(pe);
    if (Process32First(snap, &pe)) do { if (pe.th32ProcessID == me) parent = pe.th32ParentProcessID; } while (Process32Next(snap, &pe));
    pe.dwSize = sizeof(pe);
    if (Process32First(snap, &pe)) do { if (pe.th32ProcessID == parent) fprintf(log, "parent %lu = %s\n", parent, pe.szExeFile); } while (Process32Next(snap, &pe));
    CloseHandle(snap);
}

static const char *arg(int argc, char **argv, const char *name) {
    for (int i = 1; i < argc - 1; i++) if (!strcmp(argv[i], name)) return argv[i + 1];
    return NULL;
}

int main(int argc, char **argv) {
    FILE *log = fopen("C:\\stub-args.txt", "a");
    for (int i = 0; i < argc; i++) fprintf(log, "[%s] ", argv[i]);
    fprintf(log, "\n"); who(log); fclose(log);
    for (int i = 1; i < argc; i++) if (!strcmp(argv[i], "--wipe-data")) { printf("Your sessions were deleted.\n"); return 0; }
    const char *bar_s = arg(argc, argv, "--bar"), *status_s = arg(argc, argv, "--status"), *result = arg(argc, argv, "--result");
    const char *fail = getenv("STUB_FAIL");
    HWND bar = (HWND)(INT_PTR)_atoi64(bar_s ? bar_s : "0");
    HWND status = (HWND)(INT_PTR)_atoi64(status_s ? status_s : "0");
    printf("Libraries: all 27 are already installed, at the right versions.\n"); fflush(stdout);
    printf("Speech: Standard: downloading 1.6 GB from huggingface.co...\n"); fflush(stdout);
    if (bar) SendMessageW(bar, PBM_SETRANGE32, 0, 1000);
    const char *pid_s = arg(argc, argv, "--setup-pid");
    HANDLE setup = pid_s ? OpenProcess(SYNCHRONIZE, FALSE, (DWORD)atoi(pid_s)) : NULL;
    int steps = atoi(getenv("STUB_STEPS") ? getenv("STUB_STEPS") : "60");
    for (int i = 0; i <= steps; i++) {
        wchar_t text[200];
        swprintf(text, 200, L"Downloading Speech: Standard: %d of 1,620 MB (%d%%), 6.1 MB/s, about %d min left", i * 1620 / steps, i * 100 / steps, (steps - i) / 10 + 1);
        if (bar) SendMessageW(bar, 0x402, 50 + i * 950 / steps, 0);
        if (status) SendMessageTimeoutW(status, WM_SETTEXT, 0, (LPARAM)text, SMTO_ABORTIFHUNG, 2000, NULL);
        Sleep(100);
        if (setup && WaitForSingleObject(setup, 0) == WAIT_OBJECT_0) { FILE *l = fopen("C:\\stub-args.txt", "a"); fprintf(l, "setup closed: stub stopped\n"); fclose(l); return 3; }
    }
    printf("  Speech: Standard: downloaded and checked.\n");
    printf("Speed: A one-hour recording takes about 26 to 30 minutes with the Standard model on this computer (English is at the quicker end).\n");
    printf("Everything works.\n"); fflush(stdout);
    if (result) {
        FILE *f = _wfopen(L"x", L"r"); (void)f;
        HANDLE h = CreateFileA(result, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL);
        const wchar_t *body = fail ? L"\xFEFF[result]\r\nstatus=failed\r\nmessage=Could not download model.bin (test failure).\r\n"
                                   : L"\xFEFF[result]\r\nstatus=done\r\nmessage=\r\nspeed=A one-hour recording takes about 26 to 30 minutes with the Standard model on this computer (English is at the quicker end).\r\nmodels=Standard, English translation\r\nsize_kb=12345\r\n";
        DWORD n; WriteFile(h, body, (DWORD)(wcslen(body) * 2), &n, NULL); CloseHandle(h);
    }
    return fail ? 1 : 0;
}
