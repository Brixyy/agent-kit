"""Karta shrnutí na konci odpovědi (styl „Pro tebe“): python -I scripts/karta.py < data.json

Uživatel 5. 12. 2026 (Brixyy/agent-kit#224): místo tabulky karta – stav jedním slovem, výsledek, co je ověřené (✓),
co čeká na uživatele, štítky ostatních stavů a pruh postupu. Agent kartu nekreslí sám, aby vypadala pokaždé stejně:
pošle data jako JSON na stdin a skript zapíše HTML do složky vlákna ($ROOM_THREAD_STORAGE/karty/) a vypíše řádek
`::inline-vis{…}`, který agent vloží jako poslední řádek odpovědi. Bez Cloudroomu (bez ROOM_THREAD_STORAGE)
vypíše náhradní Markdown tabulku se stejným obsahem.
Vnější prvek má pozadí, levý pruh a odsazení schválně, i když návod `inline-vis` doporučuje bez rámečku: kartu uživatel
vybral ze vzorů. JSON posílej z Bashe (heredoc); roura z Windows PowerShell 5.1 pošle diakritiku jako „?“.

Data (povinné `vysledek` a `archivace`, ostatní nepovinná):
  stav         "na-tobe" | "bezi" | "hotovo" | "chyba"   (štítek nahoře; bez něj se odvodí: Na tobě → Čeká na tebe,
               archivace „ano“ → Hotovo, jinak Běží)
  vysledek     hlavní věta: co se stalo z pohledu uživatele a kde to uvidí
  body         až 3 krátké doplňující body
  overeno      co agent opravdu vyzkoušel („37 testů“, „desktop“, „mobil“)
  na_tobe      co čeká na uživatele (prázdné = nic)
  dela_dal     konkrétní běžící věc a na co se čeká (prázdné = nic)
  prilezitost  rychlejší nebo levnější cesta s doporučením (prázdné = nic)
  archivace    „ano: …“ nebo „ne: …“
  postup       etapy práce: "ok" hotová, "bezi" aktuální, "" zbývá (pruh dole; prázdné = bez pruhu)
Test: python -I tests/test_karta.py
"""
import datetime
import html
import json
import os
import secrets
import sys

STAVY = {
    "na-tobe": ("Čeká na tebe", "background:var(--surface-attention);color:var(--attention)"),
    "bezi": ("Běží", "background:color-mix(in srgb,var(--chart-2) 20%,transparent);color:var(--chart-2)"),
    "hotovo": ("Hotovo", "background:color-mix(in srgb,var(--primary) 20%,transparent);color:var(--foreground)"),
    "chyba": ("Nepovedlo se", "background:var(--surface-destructive);color:var(--destructive-text)"),
}
CSS = """<style>
.k{background:var(--surface-raised);border-radius:var(--radius);padding:14px 16px;border-left:3px solid var(--primary)}
.k-st{display:inline-block;font-size:11px;font-weight:600;padding:3px 10px;border-radius:12px;margin-bottom:8px}
.k-v{font-size:14px;line-height:1.45}
.k-b{margin:6px 0 0;padding-left:18px;font-size:13px;color:var(--muted-foreground)}
.k-o{display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:10px;font-size:12px;color:var(--muted-foreground)}
.k-o span:before{content:"✓ ";color:var(--primary);font-weight:700}
.k-t{margin-top:12px;padding:10px 12px;border-radius:8px;background:var(--surface-attention);color:var(--attention);font-size:13px;font-weight:600}
.k-p{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}
.k-p span{font-size:11px;padding:3px 9px;border-radius:12px;background:var(--surface-recessed);color:var(--muted-foreground)}
.k-p .bezi{background:color-mix(in srgb,var(--chart-2) 18%,transparent);color:var(--foreground)}
.k-p .ano{background:color-mix(in srgb,var(--primary) 20%,transparent);color:var(--foreground)}
.k-r{display:flex;gap:3px;margin-top:12px}.k-r i{flex:1;height:4px;border-radius:2px;background:var(--surface-recessed)}
.k-r .ok{background:var(--primary)}.k-r .bezi{background:var(--chart-2)}
</style>"""


def text(hodnota):
    return str(hodnota or "").strip()


def odvod_stav(d):
    if text(d.get("stav")) in STAVY:
        return text(d["stav"])
    if text(d.get("na_tobe")):
        return "na-tobe"
    return "hotovo" if archivace_ano(d) else "bezi"


def archivace_ano(d):
    return text(d.get("archivace")).lower().startswith("ano")


def seznam(d, klic):
    return [text(x) for x in d.get(klic) or [] if text(x)]


def karta_html(d):
    e = html.escape
    nazev, styl = STAVY[odvod_stav(d)]
    casti = [CSS, '<div class="k">', f'<span class="k-st" style="{styl}">{e(nazev)}</span>',
             f'<div class="k-v">{e(text(d.get("vysledek")))}</div>']
    body = seznam(d, "body")[:3]
    if body:
        casti.append('<ul class="k-b">' + "".join(f"<li>{e(b)}</li>" for b in body) + "</ul>")
    overeno = seznam(d, "overeno")
    if overeno:
        casti.append('<div class="k-o">' + "".join(f"<span>{e(o)}</span>" for o in overeno) + "</div>")
    if text(d.get("na_tobe")):
        casti.append(f'<div class="k-t">Na tobě: {e(text(d["na_tobe"]))}</div>')
    stitky = []
    if text(d.get("dela_dal")):
        stitky.append(f'<span class="bezi">Dělám dál: {e(text(d["dela_dal"]))}</span>')
    if text(d.get("prilezitost")):
        stitky.append(f'<span>Příležitost: {e(text(d["prilezitost"]))}</span>')
    stitky.append(f'<span class="{"ano" if archivace_ano(d) else ""}">Archivace: {e(text(d.get("archivace")))}</span>')
    casti.append('<div class="k-p">' + "".join(stitky) + "</div>")
    postup = d.get("postup") or []
    if postup:
        casti.append('<div class="k-r">' + "".join(f'<i class="{p if p in ("ok", "bezi") else ""}"></i>' for p in map(text, postup)) + "</div>")
    casti.append("</div>")
    return "\n".join(casti) + "\n"


def tabulka(d):
    """Náhrada bez Cloudroomu: Markdown tabulka se stejným obsahem."""
    def bunka(t):
        return (t or "nic").replace("|", "\\|").replace("\r", "").replace("\n", "<br>")
    vysledek = text(d.get("vysledek"))
    body = seznam(d, "body")[:3]
    overeno = seznam(d, "overeno")
    if body:
        vysledek += "<br>" + "<br>".join("• " + b for b in body)
    if overeno:
        vysledek += "<br>✓ " + ", ".join(overeno)
    radky = [("✅ **Výsledek**", vysledek), ("👉 **Na tobě**", text(d.get("na_tobe"))),
             ("💡 **Příležitost**", text(d.get("prilezitost"))), ("⏳ **Dělám dál**", text(d.get("dela_dal"))),
             ("📦 **Archivace**", text(d.get("archivace")))]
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
    for klic in ("body", "overeno", "postup"):
        if klic in d and not isinstance(d[klic], list):
            return f"Pole „{klic}“ musí být seznam [ … ]."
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
    nazev = f"karty/karta-{datetime.datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}.html"
    cesta = os.path.join(slozka, *nazev.split("/"))
    os.makedirs(os.path.dirname(cesta), exist_ok=True)
    with open(cesta, "w", encoding="utf-8", newline="\n") as f:
        f.write(karta_html(d))
    print(f'::inline-vis{{source="thread-storage" file="{nazev}"}}')
    return 0


if __name__ == "__main__":
    sys.exit(main())
