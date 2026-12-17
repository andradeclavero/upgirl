"""Falla si el repositorio contiene datos personales o ubicaciones sin generalizar.
Uso: python tests/test_privacidad.py [RUTA_RESPALDO_PRIVADO/layers]  (opcional: compara con originales)"""
import json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PERMITIDOS = {"id", "rol", "comuna", "region"}
K = 5
err = []
cel = Counter()
for n in ("LocalizacinUsuarias_3", "LocalizacinConductoras_2"):
    t = (ROOT / "layers" / f"{n}.js").read_text(encoding="utf8")
    for f in json.loads(t[t.index("=") + 1:])["features"]:
        if set(f["properties"]) != PERMITIDOS: err.append(f"{n}: campos {set(f['properties'])}")
        lon, lat = f["geometry"]["coordinates"]
        cel[(int(lon // 0.1), int(lat // 0.1))] += 1
if min(cel.values()) < K: err.append("hay celdas de 0.1 grados con menos de K puntos")
if len(sys.argv) > 1:  # no debe aparecer ningun valor original (coincidencia por token exacto)
    import re
    txt = "".join(p.read_text(encoding="utf8", errors="ignore") for p in ROOT.rglob("*")
                  if p.suffix in {".js", ".html"} and "resources" not in p.parts and ".git" not in p.parts)
    toks = set(re.findall(r"[\w\u00C0-\u017F.#-]+", txt))
    for n in ("LocalizacinUsuarias_3", "LocalizacinConductoras_2"):
        o = (Path(sys.argv[1]) / f"{n}.js").read_text(encoding="utf8")
        for f in json.loads(o[o.index("=") + 1:])["features"]:
            p = f["properties"]
            for v in (p["Nombre"], p["ApellidoPa"], p["ApellidoMa"], p["direccion"], *map(str, f["geometry"]["coordinates"][:2])):
                v = (v or "").strip()
                if len(v) > 5 and (v in toks or (" " in v and v in txt)): err.append(f"aparece dato original: {v[:20]}")
print("\n".join(sorted(set(err))) or "OK: sin datos personales")
sys.exit(1 if err else 0)
