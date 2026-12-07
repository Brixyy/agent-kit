"""Výstup oponenta jako PNG: python -I obrazek.py <vyplněná kopie vystup.html> <výstup.png>

Headless Chrome s vlastním dočasným profilem, dva běhy: první zjistí výšku stránky (šablona ji zapíše
do <title>), druhý ji vyfotí v šířce 540 px a dvojnásobném rozlišení. Funguje stejně z Bashe i PowerShellu
(Python na Chrome počká, PowerShell u GUI programu ne). Chrome najde sám, jinak proměnná CHROME.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile


def chrome():
    for c in (os.environ.get("CHROME"), r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser")):
        if c and os.path.exists(c):
            return c
    sys.exit("chyba: nenašel jsem Chrome (nastav proměnnou CHROME)")


def vykresli(html, png):
    if not os.path.isfile(html):
        sys.exit("chyba: soubor %s neexistuje" % html)
    prohlizec = chrome()
    if os.path.exists(png):
        os.remove(png)  # starý obrázek nesmí projít jako nový, když Chrome selže
    profil = tempfile.mkdtemp(prefix="oponent-")
    url = pathlib.Path(html).resolve().as_uri()
    zaklad = [prohlizec, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--user-data-dir=" + profil]
    try:
        dom = subprocess.run(zaklad + ["--window-size=540,1600", "--dump-dom", url],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60).stdout
        vyska = re.search(r"<title>(\d+)", dom)
        if not vyska:
            sys.exit("chyba: výšku stránky se nepodařilo zjistit (chybí skript na konci šablony?)")
        foto = subprocess.run(zaklad + ["--force-device-scale-factor=2", "--window-size=540,%s" % vyska.group(1),
                                        "--screenshot=" + os.path.abspath(png), url], capture_output=True, timeout=60)
    finally:
        shutil.rmtree(profil, ignore_errors=True)
    if foto.returncode != 0 or not os.path.exists(png):
        sys.exit("chyba: obrázek se nepodařilo vykreslit")
    print(os.path.abspath(png))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    vykresli(sys.argv[1], sys.argv[2])
