"""Test postupů pro hub: python -I tests/test_hub_postupy.py

`hub/postupy.json` čte Brixyy/hub a kreslí z něj diagramy postupů (Brixyy/hub#380, čtení přidává
navazující PR hubu: `prectiPostupy` v `src/lib/diagramy.ts`). Hub neplatný soubor neukáže a neplatné
podrobnosti bloku tiše vynechá, proto tu hlídáme jeho tvar: JSON do 128 kB, každý postup má id,
název, výsledek, rozměry a neprázdné bloky; `hlida` jen {workflow}, {loop} nebo {nasazeni: true};
podrobnosti mají všech sedm textů; šipky, ručně vedené šipky, popisky kontejnerů, podrobnosti
a kroky vedou jen na existující bloky.
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
SOUBOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hub", "postupy.json")
DRUHY = {"", "box", "lead", "pill you", "side", "side rule"}
INFO = {"nazev", "co", "kdo", "kdy", "dostane", "vrati", "kazi"}

with open(SOUBOR, "rb") as f:
    surove = f.read()
assert len(surove) <= 128 * 1024, "hub/postupy.json je větší než 128 kB, hub ho nevezme"
postupy = json.loads(surove.decode("utf-8"))["postupy"]
assert postupy, "žádný postup"
ids = [p["id"] for p in postupy]
assert len(set(ids)) == len(ids), f"opakované id postupu: {ids}"

for p in postupy:
    jm = p["id"]
    for k in ("nazev", "vysledek", "uvod"):
        assert isinstance(p.get(k), str) and p[k], f"{jm}: chybí {k}"
    assert p["sirka"] > 0 and p["vyska"] > 0, f"{jm}: rozměry"
    assert p.get("bloky"), f"{jm}: žádné bloky"
    bloky = {}
    for b in p["bloky"]:
        assert isinstance(b.get("id"), str) and b["id"] not in bloky, f"{jm}: blok {b.get('id')}"
        assert all(isinstance(b.get(k), (int, float)) for k in "xywh"), f"{jm}: poloha {b['id']}"
        assert b.get("druh", "") in DRUHY, f"{jm}: druh {b['id']}"
        for h in b.get("hlida", []):
            ok = (len(h) == 1 and (isinstance(h.get("workflow"), str) and h["workflow"]
                  or isinstance(h.get("loop"), str) and h["loop"] or h.get("nasazeni") is True))
            assert ok, f"{jm}: hlida u {b['id']}: {h}"
        bloky[b["id"]] = b
    for s in p.get("sipky", []):
        assert s[0] in bloky and s[1] in bloky, f"{jm}: šipka {s[0]} → {s[1]}"
        assert (s[2] if len(s) > 2 else "") in ("", "d", "w"), f"{jm}: druh šipky {s}"
    for k in p.get("boxy", {}):
        assert bloky.get(k, {}).get("druh") == "box", f"{jm}: popisek {k} není u kontejneru"
    for k, i in p.get("info", {}).items():
        assert k in bloky, f"{jm}: podrobnosti {k} nemají blok"
        assert set(i) == INFO and all(isinstance(v, str) for v in i.values()), \
            f"{jm}: podrobnosti {k} musí mít texty {sorted(INFO)}"
    for k in p.get("zvlastni", {}):
        z, do = k.split(">")
        assert z in bloky and do in bloky, f"{jm}: ručně vedená šipka {k}"
    for krok, cil in p.get("blokKroku", {}).items():
        for c in cil if isinstance(cil, list) else [cil]:
            assert c in bloky, f"{jm}: krok {krok} vede k neznámému bloku {c}"

print(f"OK: {len(postupy)} postupů v hub/postupy.json")
