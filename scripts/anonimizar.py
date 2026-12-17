#!/usr/bin/env python3
"""Anonimiza las capas de UpGirl.

Uso: python scripts/anonimizar.py --origen RUTA_PRIVADA/layers [--sal ARCHIVO_SAL]

Lee los GeoJSON originales (que NO deben estar en el repositorio) y regenera:
  data/puntos.geojson  (solo id, rol, comuna, region; ubicacion generalizada)

Tecnicas: seudonimo HMAC con sal secreta, ubicacion generalizada a celdas con
k>=K personas (0.01 -> 0.05 -> 0.1 grados), jitter dentro de la celda,
supresion de lo que no alcance k, comuna agrupada si tiene < K personas.
"""
import argparse, hmac, hashlib, json, math, re, secrets
from collections import Counter
from pathlib import Path

K = 5
NIVELES = [0.01, 0.05, 0.1]
CAPAS = {"LocalizacinUsuarias_3": "U", "LocalizacinConductoras_2": "C"}
ROOT = Path(__file__).resolve().parent.parent


def leer(p):
    t = Path(p).read_text(encoding="utf8")
    return json.loads(t[t.index("=") + 1:].strip().rstrip(";"))


def h(sal, *partes):
    return hmac.new(sal, "|".join(map(str, partes)).encode(), hashlib.sha256).digest()


def u01(d, i):  # numero uniforme [0,1) a partir de bytes del hash
    return int.from_bytes(d[i:i + 4], "big") / 2**32


def celda(lon, lat, paso):
    return (math.floor(lon / paso), math.floor(lat / paso), paso)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--origen", required=True)
    ap.add_argument("--sal", help="archivo con la sal secreta (se crea si no existe)")
    a = ap.parse_args()
    salf = Path(a.sal) if a.sal else Path(a.origen).parent / "sal.secreta"
    if not salf.exists():
        salf.write_text(secrets.token_hex(32))
    sal = salf.read_text().strip().encode()

    pts = []
    for capa, pref in CAPAS.items():
        for f in leer(Path(a.origen) / f"{capa}.js")["features"]:
            p = f["properties"]; lon, lat = f["geometry"]["coordinates"][:2]
            pts.append(dict(capa=capa, rol=p["Descripcio"].strip().title(),
                            comuna=re.sub(r"\s+", " ", p["comuna"].replace("\xa0", " ")).strip(),
                            region=p["region_1"].strip(), lon=lon, lat=lat,
                            clave=f'{p["Nombre"]}{p["ApellidoPa"]}{lon}{lat}', pref=pref))

    # comuna: se conserva solo si agrupa >= K personas (ambos roles)
    cc = Counter((p["region"], p["comuna"]) for p in pts)
    for p in pts:
        if cc[(p["region"], p["comuna"])] < K:
            p["comuna"] = f'Otras comunas ({p["region"].title().replace(" De "," de ")})'

    # generalizacion espacial jerarquica con k-anonimato
    pend = list(pts); salida = []
    for paso in NIVELES:
        cnt = Counter(celda(p["lon"], p["lat"], paso) for p in pend)
        sig = []
        for p in pend:
            c = celda(p["lon"], p["lat"], paso)
            (salida if cnt[c] >= K else sig).append((p, c))
        pend = [p for p, _ in sig]
        salida = [x for x in salida]
        if not pend: break
    suprimidos = len(pend)

    res = {c: [] for c in CAPAS}; ids = set()
    for p, (i, j, paso) in salida:
        n = 0
        while True:  # registros repetidos o colisiones: se desambigua con un contador
            d = h(sal, p["clave"], n)
            pid = p["pref"] + "-" + d[:3].hex().upper()
            if pid not in ids: break
            n += 1
        ids.add(pid)
        lon = round((i + u01(d, 4)) * paso, 5); lat = round((j + u01(d, 8)) * paso, 5)
        res[p["capa"]].append({"type": "Feature", "properties": {
            "id": pid, "rol": p["rol"], "comuna": p["comuna"], "region": p["region"].title().replace(" De "," de ")},
            "geometry": {"type": "Point", "coordinates": [lon, lat]}})

    feats = sorted((f for fs in res.values() for f in fs), key=lambda f: f["properties"]["id"])  # sin orden original
    out = ROOT / "data"; out.mkdir(exist_ok=True)
    (out / "puntos.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats},
        ensure_ascii=False, separators=(",", ":")), encoding="utf8")
    print(f"Publicados: {len(feats)} de {len(pts)}; suprimidos por k<{K}: {suprimidos}")


if __name__ == "__main__":
    main()
