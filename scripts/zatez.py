"""Semafor zátěže počítače: zelená / žlutá / červená podle CPU, volné RAM a počtu živých sessions agentů.

Použití:
  python -I scripts/zatez.py            jeden řádek pro člověka („🔴 červená: …“ a naměřené hodnoty)
  python -I scripts/zatez.py --json     JSON pro skripty (rutina Brixyy/asistent „Hlídání – zátěž počítače“)
  python -I scripts/zatez.py --vzorek 1 délka měření CPU v sekundách (výchozí 2)

Výstup --json (stabilní; nové klíče se jen přidávají, „verze“ se zvýší při změně významu):
  {"verze": 1,
   "stav": "zelena" | "zluta" | "cervena",
   "duvody": ["CPU 91 % (červená od 85 %)", …],     prázdné u zelené
   "cpu_procent": 73.4,                               průměr za „mereni_s“ sekund, null když nejde změřit
   "ram_volna_gb": 20.3, "ram_celkem_gb": 63.7,       null když nejde změřit
   "sessions": 11,                                    živé sessions agentů (claude CLI, codex CLI), null když nejde
   "prahy": {"cervena": {"cpu_procent": 85, "ram_volna_gb": 8, "sessions": 10},
             "zluta":   {"cpu_procent": 70, "ram_volna_gb": 16, "sessions": 7}},
   "mereni_s": 2.0}
Návratový kód je vždy 0 (stav je ve výstupu); hodnota, kterou nejde změřit, stav nezhorší.

Prahy jsou jen v PRAHY (jediné místo). Červenou dává naměřená zátěž: CPU nebo RAM přes červený práh, nebo
sessions přes červený práh spolu s CPU či RAM přes žlutý. Počet sessions sám dá nejvýš žlutou (nečinná session
skoro nic nežere). Žlutá: kterákoli hodnota přes žlutý práh.
Sessions: claude.exe mimo aplikaci Claude (AnthropicClaude, WindowsApps), jejichž rodič není claude.exe,
a codex.exe mimo aplikaci Codex (WindowsApps). Měření jde přímo přes Windows API (GetSystemTimes,
GlobalMemoryStatusEx, Toolhelp32), bez PowerShellu a WMI: celé trvá vzorek + ~0,1 s, proto ho smí volat hook
(hooks/semafor.py, Brixyy/agent-kit#368). Na Linuxu čte /proc (cloud, CI).
Test: python -I tests/test_zatez.py
"""
import argparse
import json
import os
import sys
import time

PRAHY = {
    "cervena": {"cpu_procent": 85, "ram_volna_gb": 8, "sessions": 10},
    "zluta": {"cpu_procent": 70, "ram_volna_gb": 16, "sessions": 7},
}
NAZVY = {"zelena": "zelená", "zluta": "žlutá", "cervena": "červená"}
ZNAKY = {"zelena": "🟢", "zluta": "🟡", "cervena": "🔴"}
APLIKACE = ("\\anthropicclaude\\", "\\windowsapps\\")  # claude.exe / codex.exe desktopových aplikací
GB = 1024 ** 3


def vyhodnot(cpu, ram_volna_gb, sessions, prahy=PRAHY):
    """(stav, důvody) z naměřených hodnot; None = nezměřeno, stav nezhorší."""
    def zatez(stav):
        p, duvody = prahy[stav], []
        if cpu is not None and cpu >= p["cpu_procent"]:
            duvody.append(f"CPU {cpu:.0f} % ({NAZVY[stav]} od {p['cpu_procent']} %)")
        if ram_volna_gb is not None and ram_volna_gb < p["ram_volna_gb"]:
            duvody.append(f"volná RAM {ram_volna_gb:.1f} GB ({NAZVY[stav]} pod {p['ram_volna_gb']} GB)")
        return duvody

    def pocet(stav):
        p = prahy[stav]["sessions"]
        return [f"{sessions} sessions agentů ({NAZVY[stav]} od {p})"] if sessions is not None and sessions >= p else []

    # Nečinná session skoro nic nežere: počet sessions sám dá nejvýš žlutou, červenou jen se zátěží
    # aspoň na žluté úrovni (CPU nebo RAM).
    if duvody := zatez("cervena"):
        return "cervena", duvody + pocet("cervena")
    if (zluta := zatez("zluta")) and pocet("cervena"):
        return "cervena", zluta + pocet("cervena")
    if duvody := zluta + pocet("zluta"):
        return "zluta", duvody
    return "zelena", []


def je_session(jmeno, program, jmeno_rodice):
    """Živá session agenta: CLI Claude Code nebo Codexu, ne desktopová aplikace ani pod-proces session."""
    jmeno, program = (jmeno or "").lower(), (program or "").lower().replace("/", "\\")
    if jmeno not in ("claude.exe", "codex.exe", "claude", "codex") or any(a in program for a in APLIKACE):
        return False
    return (jmeno_rodice or "").lower() != jmeno


# --- Windows ---------------------------------------------------------------------------
def _k32():
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    return k32


def _cpu_casy_win():
    import ctypes
    from ctypes import wintypes
    casy = [wintypes.FILETIME() for _ in range(3)]
    if not _k32().GetSystemTimes(*[ctypes.byref(c) for c in casy]):
        return None
    necinny, jadro, uzivatel = [(c.dwHighDateTime << 32) | c.dwLowDateTime for c in casy]
    return necinny, jadro + uzivatel  # čas jádra zahrnuje i nečinnost


def _ram_win():
    import ctypes
    from ctypes import wintypes

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    stav = MEMORYSTATUSEX()
    stav.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if not _k32().GlobalMemoryStatusEx(ctypes.byref(stav)):
        return None, None
    return stav.ullAvailPhys / GB, stav.ullTotalPhys / GB


def _program_win(k32, pid):
    import ctypes
    from ctypes import wintypes
    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf, delka = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        return buf.value if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(delka)) else ""
    finally:
        k32.CloseHandle(h)


def _sessions_win():
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
    k32 = _k32()
    snimek = k32.CreateToolhelp32Snapshot(0x2, 0)
    if not snimek or snimek == wintypes.HANDLE(-1).value:
        return None
    zaznam, tabulka = PROCESSENTRY32W(), {}
    zaznam.dwSize = ctypes.sizeof(PROCESSENTRY32W)
    try:
        ok = k32.Process32FirstW(snimek, ctypes.byref(zaznam))
        while ok:
            tabulka[zaznam.th32ProcessID] = (zaznam.th32ParentProcessID, zaznam.szExeFile.lower())
            ok = k32.Process32NextW(snimek, ctypes.byref(zaznam))
    finally:
        k32.CloseHandle(snimek)
    pocet = 0
    for pid, (ppid, jmeno) in tabulka.items():
        if jmeno in ("claude.exe", "codex.exe"):
            pocet += je_session(jmeno, _program_win(k32, pid), tabulka.get(ppid, (0, ""))[1])
    return pocet


# --- Linux (/proc) ---------------------------------------------------------------------
def _cpu_casy_linux():
    try:
        with open("/proc/stat") as f:
            cisla = [int(x) for x in f.readline().split()[1:]]
    except (OSError, ValueError):
        return None
    return cisla[3] + (cisla[4] if len(cisla) > 4 else 0), sum(cisla[:8])  # idle + iowait, celkem


def _ram_linux():
    try:
        with open("/proc/meminfo") as f:
            hodnoty = {r.split(":")[0]: int(r.split()[1]) * 1024 for r in f if ":" in r}
    except (OSError, ValueError, IndexError):
        return None, None
    return hodnoty.get("MemAvailable", 0) / GB, hodnoty.get("MemTotal", 0) / GB


def _sessions_linux():
    try:
        pidy = [d for d in os.listdir("/proc") if d.isdigit()]
    except OSError:
        return None
    jmena = {}
    for pid in pidy:
        try:
            with open(f"/proc/{pid}/stat") as f:
                s = f.read()
            jmena[pid] = (s[s.index("(") + 1:s.rindex(")")], s[s.rindex(")") + 2:].split()[1])
        except (OSError, ValueError, IndexError):
            continue
    return sum(je_session(j, "", jmena.get(pp, ("", ""))[0]) for j, pp in jmena.values())


def zmer(vzorek=2.0):
    """Naměřené hodnoty a stav jako slovník (tvar viz hlavička)."""
    win = os.name == "nt"
    cpu_casy, ram, sessions = ((_cpu_casy_win, _ram_win, _sessions_win) if win
                               else (_cpu_casy_linux, _ram_linux, _sessions_linux))
    zacatek = cpu_casy()
    try:
        pocet = sessions()
    except OSError:
        pocet = None
    time.sleep(max(0.0, vzorek) if zacatek else 0)
    konec = cpu_casy() if zacatek else None
    cpu = None
    if zacatek and konec and konec[1] > zacatek[1]:
        cpu = round(max(0.0, min(100.0, 100 * (1 - (konec[0] - zacatek[0]) / (konec[1] - zacatek[1])))), 1)
    volna, celkem = ram()
    volna = round(volna, 1) if volna is not None else None
    celkem = round(celkem, 1) if celkem is not None else None
    stav, duvody = vyhodnot(cpu, volna, pocet)
    return {"verze": 1, "stav": stav, "duvody": duvody, "cpu_procent": cpu, "ram_volna_gb": volna,
            "ram_celkem_gb": celkem, "sessions": pocet, "prahy": PRAHY, "mereni_s": vzorek}


def radek(v):
    """Jeden řádek pro člověka a pro hlášku hooku."""
    def h(klic, tvar="{}"):
        return "?" if v[klic] is None else tvar.format(v[klic])
    hodnoty = f"CPU {h('cpu_procent', '{:.0f}')} %, volná RAM {h('ram_volna_gb')} GB, sessions {h('sessions')}"
    duvod = "; ".join(v["duvody"]) if v["duvody"] else "v normě"
    return f"{ZNAKY[v['stav']]} {NAZVY[v['stav']]}: {duvod} ({hodnoty})"


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true", help="výstup JSON pro skripty")
    ap.add_argument("--vzorek", type=float, default=2.0, help="délka měření CPU v sekundách")
    a = ap.parse_args(argv)
    v = zmer(a.vzorek)
    print(json.dumps(v, ensure_ascii=False) if a.json else radek(v))
    return 0


if __name__ == "__main__":
    sys.exit(main())
