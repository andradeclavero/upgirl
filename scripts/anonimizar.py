#!/usr/bin/env python3
"""Anonimiza las capas de UpGirl.

Uso: python scripts/anonimizar.py --origen RUTA_PRIVADA/layers [--sal ARCHIVO_SAL]

Lee los GeoJSON originales (que NO deben estar en el repositorio) y regenera:
  layers/Localizacin*.js   (solo id, rol, comuna, region; ubicacion generalizada)
  layers/ConcentracinUsuariasApp_1.png (mapa de densidad desde datos anonimos)
  layers/layers.js         (campos del popup)

Tecnicas: seudonimo HMAC con sal secreta, ubicacion generalizada a celdas con
k>=K personas (0.01 -> 0.05 -> 0.1 grados), jitter dentro de la celda,
supresion de lo que no alcance k, comuna agrupada si tiene < K personas.
"""
import argparse, hmac, hashlib, json, math, re, secrets
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image

K = 5
NIVELES = [0.01, 0.05, 0.1]
CAPAS = {"LocalizacinUsuarias_3": "U", "LocalizacinConductoras_2": "C"}
ROOT = Path(__file__).resolve().parent.parent
EXTENT = (-8000235.941419, -4001982.197359, -7827625.319683, -3851268.163836)


def leer(p):
    t = Path(p).read_text(encoding="utf8")
    return json.loads(t[t.index("=") + 1:].strip().rstrip(";"))


def h(sal, *partes):
    return hmac.new(sal, "|".join(map(str, partes)).encode(), hashlib.sha256).digest()


def u01(d, i):  # numero uniforme [0,1) a partir de bytes del hash
    return int.from_bytes(d[i:i + 4], "big") / 2**32


def celda(lon, lat, paso):
    return (math.floor(lon / paso), math.floor(lat / paso), paso)


def mercator(lon, lat):
    x = lon * 20037508.342789244 / 180
    y = math.log(math.tan((90 + lat) * math.pi / 360)) * 6378137
    return x, y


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

    res = {c: [] for c in CAPAS}; ids = set(); xy = []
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
        if p["pref"] == "U": xy.append(mercator(lon, lat))

    for capa, feats in res.items():
        feats.sort(key=lambda f: f["properties"]["id"])  # no conservar el orden original
        obj = {"type": "FeatureCollection", "name": capa,
               "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
               "features": feats}
        (ROOT / "layers" / f"{capa}.js").write_text(
            f"var json_{capa} = " + json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf8")

    # raster de densidad desde datos anonimos
    W, H = 1450, 1266
    g = np.zeros((H, W))
    for x, y in xy:
        c = int((x - EXTENT[0]) / (EXTENT[2] - EXTENT[0]) * W); r = int((EXTENT[3] - y) / (EXTENT[3] - EXTENT[1]) * H)
        if 0 <= c < W and 0 <= r < H: g[r, c] += 1
    s = 40; k = np.exp(-0.5 * (np.arange(-3 * s, 3 * s + 1) / s) ** 2)
    g = np.apply_along_axis(lambda v: np.convolve(v, k, "same"), 1, g)
    g = np.apply_along_axis(lambda v: np.convolve(v, k, "same"), 0, g)
    t = g / g.max()
    rgba = np.zeros((H, W, 4), np.uint8)
    rgba[..., 0] = 255; rgba[..., 1] = (230 * (1 - t)).astype(np.uint8); rgba[..., 2] = 60
    rgba[..., 3] = (np.clip(t * 1.6, 0, 1) ** 0.8 * 200).astype(np.uint8)
    rgba[t < 0.02, 3] = 0
    Image.fromarray(rgba).save(ROOT / "layers" / "ConcentracinUsuariasApp_1.png", optimize=True)

    # popup: solo campos anonimos
    lj = ROOT / "layers" / "layers.js"; t = lj.read_text(encoding="utf8")
    al = "{'id': 'ID anónimo', 'rol': 'Rol', 'comuna': 'Comuna', 'region': 'Región', }"
    im = "{'id': 'TextEdit', 'rol': 'TextEdit', 'comuna': 'TextEdit', 'region': 'TextEdit', }"
    lb = "{'id': 'inline label', 'rol': 'inline label', 'comuna': 'inline label', 'region': 'inline label', }"
    for L in ("LocalizacinConductoras_2", "LocalizacinUsuarias_3"):
        for nom, val in (("fieldAliases", al), ("fieldImages", im), ("fieldLabels", lb)):
            t = re.sub(rf"(lyr_{L}\.set\('{nom}', )\{{.*?\}}(\);)", lambda m: m.group(1) + val + m.group(2), t)
    lj.write_text(t, encoding="utf8")
    print(f"Publicados: {sum(map(len, res.values()))} de {len(pts)}; suprimidos por k<{K}: {suprimidos}")


if __name__ == "__main__":
    main()
