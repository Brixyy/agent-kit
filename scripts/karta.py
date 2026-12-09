"""Karta shrnutí na konci odpovědi (styl „Pro tebe“): python -I scripts/karta.py < data.json

Uživatel 5. 12. 2026 (Brixyy/agent-kit#224, #226): místo tabulky karta – štítek stavu jedním slovem, výsledek,
kroky práce jako zaškrtávací seznam (fajfky přibývají) a vždy čtyři barevné pruhy Na tobě, Dělám dál, Příležitost,
Archivace. Agent kartu nekreslí sám, aby vypadala pokaždé stejně: pošle data jako JSON na stdin a skript zapíše HTML
do složky vlákna ($ROOM_THREAD_STORAGE/karty/) a vypíše řádek `::inline-vis{…}` (případně nad ním odkazy na vlákna),
který agent vloží na konec odpovědi; řádek karty je poslední. Bez Cloudroomu (bez ROOM_THREAD_STORAGE) vypíše
náhradní Markdown tabulku se stejným obsahem.
Vnější prvek má pozadí, tenký obrys a odsazení schválně, i když návod `inline-vis` doporučuje bez rámečku: kartu
uživatel vybral ze vzorů. JSON posílej z Bashe (heredoc); roura z Windows PowerShell 5.1 pošle diakritiku jako „?“.

Barvy (jen proměnné motivu Cloudroomu; název stavu a jemný podklad mají barvu, text je vždy stejný, šedá = „nic“):
  Na tobě fialová (namíchaná z modré a červené), Dělám dál modrá, Příležitost žlutá, Archivace zelená „ano“ / červená „ne“.
  Obrys a štítek nahoře: Čeká na tebe fialová, Běží modrá, Hotovo zelená, Nepovedlo se červená.

Data (povinné `vysledek` a `archivace`, ostatní nepovinná):
  stav         "na-tobe" | "bezi" | "hotovo" | "chyba"   (bez něj se odvodí: Na tobě → Čeká na tebe,
               archivace „ano“ → Hotovo, jinak Běží)
  vysledek     hlavní věta: co se stalo z pohledu uživatele a kde to uvidí
  body         až 3 krátké doplňující body
  postup       kroky práce ve vlákně: [{"nazev": "Testy a kontrola", "stav": "ok" | "bezi" | ""}, …]
               (ok = hotový s fajfkou, bezi = aktuální, "" = zbývá; prázdné = bez seznamu)
  na_tobe      co čeká na uživatele (prázdné = nic)
  dela_dal     konkrétní běžící věc a na co se čeká (prázdné = nic)
  prilezitost  rychlejší nebo levnější cesta s doporučením (prázdné = nic)
  archivace    „ano: …“ nebo „ne: …“
Odkaz na vlákno `@thread:thr_…` v kterémkoli poli karta ukáže jako jeho název z Cloudroomu (uživatel 9. 12. 2026: číslo
vlákna nic neřekne) a skript vypíše nad řádek karty klikací `↗ @thread:thr_…`; uvnitř karty odkaz na vlákno nejde
(odkazy z vizuálu se otevřou v prohlížeči). Agent vloží celý výstup skriptu.
Test: python -I tests/test_karta.py
"""
import datetime
import html
import json
import os
import re
import secrets
import shutil
import subprocess
import sys

FIALOVA = "color-mix(in oklch,var(--chart-2) 45%,var(--destructive))"
STAVY = {  # štítek nahoře a barva obrysu
    "na-tobe": ("Čeká na tebe", FIALOVA),
    "bezi": ("Běží", "var(--chart-2)"),
    "hotovo": ("Hotovo", "var(--primary)"),
    "chyba": ("Nepovedlo se", "var(--destructive)"),
}
CSS = """<style>
.k{background:var(--surface-raised);border-radius:var(--radius);padding:14px 16px;border:1px solid color-mix(in srgb,var(--c) 35%,transparent)}
.k-st{display:inline-block;font-size:11px;font-weight:600;padding:3px 10px;border-radius:12px;margin-bottom:8px;background:color-mix(in srgb,var(--c) 20%,transparent);color:var(--foreground)}
.k-v{font-size:14px;line-height:1.45}
.k-b{margin:6px 0 0;padding-left:18px;font-size:13px;color:var(--muted-foreground)}
.k-c{display:flex;flex-direction:column;gap:5px;margin-top:12px;font-size:12px}
.k-c div{display:flex;align-items:center;gap:8px;color:var(--muted-foreground)}
.k-c i{width:16px;height:16px;border-radius:4px;border:2px solid var(--border);box-sizing:border-box;display:flex;align-items:center;justify-content:center;font-style:normal;font-size:10px;font-weight:700;flex:none}
.k-c .ok{color:var(--foreground)}.k-c .ok i{background:var(--primary);border-color:var(--primary);color:var(--primary-foreground)}
.k-c .bezi{color:var(--chart-2)}.k-c .bezi i{border-color:var(--chart-2)}
.k-p{display:flex;flex-direction:column;gap:6px;margin-top:12px}
.k-p div{border-radius:8px;padding:8px 10px;font-size:12px;line-height:1.35;color:var(--foreground);background:color-mix(in srgb,var(--b) 14%,transparent)}
.k-p b{color:var(--b)}
.k-p .nic{background:var(--surface-recessed);color:var(--muted-foreground)}.k-p .nic b{color:var(--muted-foreground)}
</style>"""


VLAKNO = re.compile(r"@thread:(thr_[A-Za-z0-9_-]+)")


def nazev_vlakna(id_vlakna):
    """Název vlákna z Cloudroomu (`room-cli thread show --json`); None, když ho nejde zjistit."""
    prikaz = shutil.which("room-cli") or os.environ.get("ROOM_CLI_CMD") or os.environ.get("ROOM_CLI")
    if not prikaz:
        return None
    try:
        p = subprocess.run([prikaz, "thread", "show", id_vlakna, "--json"], capture_output=True, text=True,
                           encoding="utf-8", timeout=15)
        if p.returncode:
            return None
        return text(json.loads(p.stdout)["thread"].get("title")) or None
    except Exception:
        return None


def pojmenuj_vlakna(d):
    """Nahradí `@thread:thr_…` v textech karty názvem vlákna; vrátí upravená data a seznam ID v pořadí výskytu."""
    ids = []
    for hodnota in [d.get(k) for k in ("vysledek", "na_tobe", "dela_dal", "prilezitost", "archivace")] + \
            seznam(d, "body")[:3] + [k.get("nazev") for k in d.get("postup") or [] if isinstance(k, dict)]:
        for i in VLAKNO.findall(str(hodnota or "")):
            if i not in ids:
                ids.append(i)
    nazvy = {i: nazev_vlakna(i) for i in ids}

    def nahrad(hodnota):
        if not isinstance(hodnota, str):
            return hodnota
        return VLAKNO.sub(lambda m: f"„{nazvy[m.group(1)]}“" if nazvy.get(m.group(1)) else m.group(0), hodnota)

    d = dict(d)
    for k in ("vysledek", "na_tobe", "dela_dal", "prilezitost", "archivace"):
        d[k] = nahrad(d.get(k))
    d["body"] = [nahrad(b) for b in d.get("body") or []]
    d["postup"] = [dict(k, nazev=nahrad(k.get("nazev"))) for k in d.get("postup") or []]
    return d, ids


def text(hodnota):
    return str(hodnota or "").strip()


def archivace_ano(d):
    return text(d.get("archivace")).lower().startswith("ano")


def seznam(d, klic):
    return [text(x) for x in d.get(klic) or [] if text(x)]


def odvod_stav(d):
    if text(d.get("stav")) in STAVY:
        return text(d["stav"])
    if text(d.get("na_tobe")):
        return "na-tobe"
    return "hotovo" if archivace_ano(d) else "bezi"


def pruhy(d):
    """Čtyři stavy vždy: (název, text, barva); prázdný text = „nic“ (šedě)."""
    return [("Na tobě", text(d.get("na_tobe")), FIALOVA),
            ("Dělám dál", text(d.get("dela_dal")), "var(--chart-2)"),
            ("Příležitost", text(d.get("prilezitost")), "var(--warning)"),
            ("Archivace", text(d.get("archivace")), "var(--primary)" if archivace_ano(d) else "var(--destructive)")]


def karta_html(d):
    e = html.escape
    nazev, barva = STAVY[odvod_stav(d)]
    casti = [CSS, f'<div class="k" style="--c:{barva}">', f'<span class="k-st">{e(nazev)}</span>',
             f'<div class="k-v">{e(text(d.get("vysledek")))}</div>']
    body = seznam(d, "body")[:3]
    if body:
        casti.append('<ul class="k-b">' + "".join(f"<li>{e(b)}</li>" for b in body) + "</ul>")
    kroky = [(text(k.get("nazev")), text(k.get("stav"))) for k in d.get("postup") or [] if text(k.get("nazev"))]
    if kroky:
        casti.append('<div class="k-c">' + "".join(
            f'<div class="{s if s in ("ok", "bezi") else ""}"><i>{"✓" if s == "ok" else ""}</i>{e(n)}</div>'
            for n, s in kroky) + "</div>")
    casti.append('<div class="k-p">' + "".join(
        f'<div class="{"" if t else "nic"}" style="--b:{b}"><b>{e(n)}</b> · {e(t or "nic")}</div>'
        for n, t, b in pruhy(d)) + "</div>")
    casti.append("</div>")
    return "\n".join(casti) + "\n"


def tabulka(d):
    """Náhrada bez Cloudroomu: Markdown tabulka se stejným obsahem."""
    def bunka(t):
        return (t or "nic").replace("|", "\\|").replace("\r", "").replace("\n", "<br>")
    vysledek = text(d.get("vysledek"))
    body = seznam(d, "body")[:3]
    if body:
        vysledek += "<br>" + "<br>".join("• " + b for b in body)
    kroky = [("✓ " if text(k.get("stav")) == "ok" else "☐ ") + text(k.get("nazev"))
             for k in d.get("postup") or [] if text(k.get("nazev"))]
    if kroky:
        vysledek += "<br>" + " · ".join(kroky)
    znaky = ("👉 **Na tobě**", "⏳ **Dělám dál**", "💡 **Příležitost**", "📦 **Archivace**")
    radky = [("✅ **Výsledek**", vysledek)] + [(z, t) for z, (_, t, _) in zip(znaky, pruhy(d))]
    return "| | |\n|---|---|\n" + "\n".join(f"| {k} | {bunka(v)} |" for k, v in radky)


def kontrola(vstup):
    """Vrátí data, nebo českou hlášku chyby (agent pole doplní, žádné tiché náhradní hodnoty)."""
    try:
        d = json.loads(vstup)
    except ValueError as chyba:
        return f"Vstup není platný JSON: {chyba}"
    if not isinstance(d, dict):
        return "Vstup musí být JSON objekt { … }."
    for klic in ("vysledek", "archivace"):
        if not text(d.get(klic)):
            return f"Chybí pole „{klic}“."
    for klic in ("body", "postup"):
        if klic in d and not isinstance(d[klic], list):
            return f"Pole „{klic}“ musí být seznam [ … ]."
    if any(not isinstance(k, dict) for k in d.get("postup") or []):
        return "Krok v poli „postup“ musí být objekt {\"nazev\": …, \"stav\": \"ok\" | \"bezi\" | \"\"}."
    return d


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    d = kontrola(sys.stdin.read())
    if isinstance(d, str):
        print(d, file=sys.stderr)
        return 1
    slozka = os.environ.get("ROOM_THREAD_STORAGE")
    if not slozka:
        print(tabulka(d))
        return 0
    d, vlakna = pojmenuj_vlakna(d)
    nazev = f"karty/karta-{datetime.datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}.html"
    cesta = os.path.join(slozka, *nazev.split("/"))
    os.makedirs(os.path.dirname(cesta), exist_ok=True)
    with open(cesta, "w", encoding="utf-8", newline="\n") as f:
        f.write(karta_html(d))
    for id_vlakna in vlakna:  # klikací odkaz nad kartou; v kartě samotné je název
        print(f"↗ @thread:{id_vlakna}")
    print(f'::inline-vis{{source="thread-storage" file="{nazev}"}}')
    return 0


if __name__ == "__main__":
    sys.exit(main())
