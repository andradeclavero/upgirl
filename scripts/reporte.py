#!/usr/bin/env python3
"""Genera reporte/index.html e reporte/insights.json SOLO desde datos anonimizados (layers/*.js)."""
import json, math, html
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def cargar(n):
    t = (ROOT / "layers" / f"{n}.js").read_text(encoding="utf8")
    rows = []
    for f in json.loads(t[t.index("=") + 1:])["features"]:
        p = f["properties"]; lon, lat = f["geometry"]["coordinates"]
        rows.append({**p, "lon": lon, "lat": lat})
    return pd.DataFrame(rows)


df = pd.concat([cargar("LocalizacinUsuarias_3"), cargar("LocalizacinConductoras_2")], ignore_index=True)
U, C = df[df.rol == "Usuaria"], df[df.rol == "Conductora"]


def km(lat1, lon1, lat2, lon2):
    a = np.radians
    d = np.sin((a(lat2) - a(lat1)) / 2) ** 2 + np.cos(a(lat1)) * np.cos(a(lat2)) * np.sin((a(lon2) - a(lon1)) / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(d))


# --- indicadores
tot = {"usuarias": len(U), "conductoras": len(C), "razon": round(len(U) / len(C), 2)}
reg = df.pivot_table(index="region", columns="rol", values="id", aggfunc="count", fill_value=0)
reg["razon"] = (reg["Usuaria"] / reg["Conductora"]).round(2)
com = df.pivot_table(index="comuna", columns="rol", values="id", aggfunc="count", fill_value=0)
com["total"] = com.sum(axis=1)
com["razon"] = (com["Usuaria"] / com["Conductora"].replace(0, np.nan)).round(2)
com = com.sort_values("total", ascending=False)
nom = com.drop(index=[i for i in com.index if i.startswith("Otras")])
top5 = nom.head(5)
share_top5 = round(top5.total.sum() / len(df) * 100, 1)
sin_cond = nom[nom.Conductora == 0]
deficit = nom[(nom.Conductora > 0) & (nom.razon >= 2)].sort_values("razon", ascending=False)
exceso = nom[(nom.Usuaria > 0) & (nom.razon <= 0.8)].sort_values("razon")
share_rm = round((df.region == "Metropolitana de Santiago").mean() * 100, 1)

# distancia de cada usuaria a la conductora mas cercana (aproximada por la generalizacion)
dist = np.array([km(r.lat, r.lon, C.lat.values, C.lon.values).min() for r in U.itertuples()])
dstat = {"mediana_km": round(float(np.median(dist)), 1), "p90_km": round(float(np.percentile(dist, 90)), 1),
         "pct_2km": round(float((dist <= 2).mean() * 100), 1), "pct_5km": round(float((dist <= 5).mean() * 100), 1),
         "pct_mas_10km": round(float((dist > 10).mean() * 100), 1)}

# celdas ~2 km: demanda sin oferta cercana
paso = 0.02
U2 = U.assign(ci=(U.lon // paso).astype(int), cj=(U.lat // paso).astype(int))
cel = U2.groupby(["ci", "cj"]).size().reset_index(name="n").sort_values("n", ascending=False)
top_cel = cel.head(5)

ins = {"totales": tot, "por_region": reg.reset_index().to_dict("records"), "top5_comunas": top5.reset_index().to_dict("records"),
       "participacion_top5_pct": share_top5, "participacion_rm_pct": share_rm,
       "comunas_sin_conductora": sin_cond.index.tolist(), "comunas_deficit_oferta": deficit.reset_index().to_dict("records"),
       "comunas_exceso_oferta": exceso.reset_index().to_dict("records"), "distancia_usuaria_a_conductora": dstat,
       "nota": "Calculado sobre datos anonimizados y generalizados (k>=5); 15% de registros fue suprimido. Distancias aproximadas."}
(ROOT / "reporte" / "insights.json").write_text(json.dumps(ins, ensure_ascii=False, indent=1, default=int), encoding="utf8")

# --- graficos SVG
PAL = {"U": "#7c3aed", "C": "#0d9488"}


def barras(datos, titulo):
    W, rh, L = 640, 26, 190; H = rh * len(datos) + 40
    mx = max(max(u, c) for _, u, c in datos) or 1
    s = f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(titulo)}">'
    s += f'<text x="0" y="14" class="lg"><tspan fill="{PAL["U"]}">■</tspan> Usuarias  <tspan fill="{PAL["C"]}">■</tspan> Conductoras</text>'
    for i, (n, u, c) in enumerate(datos):
        y = 28 + i * rh
        s += f'<text x="{L-8}" y="{y+13}" text-anchor="end" class="ax">{html.escape(n)}</text>'
        for k, (v, col) in enumerate(((u, PAL["U"]), (c, PAL["C"]))):
            w = (W - L - 40) * v / mx
            s += f'<rect x="{L}" y="{y+k*10}" width="{w:.1f}" height="9" rx="2" fill="{col}"/><text x="{L+w+4:.1f}" y="{y+k*10+8}" class="vl">{v}</text>'
    return s + "</svg>"


def mapa():
    W, H = 640, 520
    lo0, lo1, la0, la1 = df.lon.min() - .05, df.lon.max() + .05, df.lat.min() - .05, df.lat.max() + .05
    sx = lambda x: (x - lo0) / (lo1 - lo0) * W
    sy = lambda y: (la1 - y) / (la1 - la0) * H
    s = f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Mapa esquematico de ubicaciones generalizadas"><rect width="{W}" height="{H}" fill="#f8fafc" rx="8"/>'
    for r in U.itertuples(): s += f'<circle cx="{sx(r.lon):.1f}" cy="{sy(r.lat):.1f}" r="4" fill="{PAL["U"]}" fill-opacity=".45"/>'
    for r in C.itertuples(): s += f'<circle cx="{sx(r.lon):.1f}" cy="{sy(r.lat):.1f}" r="4" fill="{PAL["C"]}" fill-opacity=".6"/>'
    return s + "</svg>"


def hist():
    b = [0, 1, 2, 3, 5, 10, 20, 1e9]; lab = ["<1", "1–2", "2–3", "3–5", "5–10", "10–20", ">20"]
    cnt = [int(((dist >= b[i]) & (dist < b[i + 1])).sum()) for i in range(len(lab))]
    W, H, mx = 640, 210, max(cnt)
    s = f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Distancia a la conductora mas cercana">'
    for i, (l, v) in enumerate(zip(lab, cnt)):
        x = 20 + i * 88; h = 140 * v / mx
        s += f'<rect x="{x}" y="{170-h:.1f}" width="70" height="{h:.1f}" rx="3" fill="{PAL["U"]}"/><text x="{x+35}" y="{165-h:.1f}" text-anchor="middle" class="vl">{v}</text><text x="{x+35}" y="190" text-anchor="middle" class="ax">{l} km</text>'
    return s + "</svg>"


def li(items): return "<ul>" + "".join(f"<li>{x}</li>" for x in items) + "</ul>"


h1 = [f"<b>{tot['usuarias']} usuarias y {tot['conductoras']} conductoras</b> visibles: {tot['razon']} usuarias por conductora en promedio.",
      f"<b>{share_rm}%</b> de los registros está en la Región Metropolitana; las 5 comunas con más registros ({', '.join(top5.index)}) concentran <b>{share_top5}%</b>.",
      f"La mitad de las usuarias tiene una conductora a <b>{dstat['mediana_km']} km</b> o menos; el 90% a menos de <b>{dstat['p90_km']} km</b>. "
      f"<b>{dstat['pct_5km']}%</b> tiene una a ≤5 km y <b>{dstat['pct_mas_10km']}%</b> a más de 10 km."]
if len(sin_cond): h1.append(f"Comunas con usuarias pero <b>sin conductoras</b>: {', '.join(sin_cond.index)}.")
if len(deficit): h1.append("Mayor presión de demanda (≥2 usuarias por conductora): " + ", ".join(f"{i} ({r.razon})" for i, r in deficit.head(6).iterrows()) + ".")
if len(exceso): h1.append("Mayor oferta relativa (≤0,8 usuarias por conductora): " + ", ".join(f"{i} ({r.razon})" for i, r in exceso.head(6).iterrows()) + ".")
rec = ["Priorizar captación de conductoras en las comunas con razón ≥2 y en las sin cobertura.",
       "Reforzar la difusión hacia usuarias en comunas con exceso de oferta para equilibrar el uso.",
       "Registrar fecha de alta y de uso para medir crecimiento, retención y viajes reales (hoy no hay datos temporales).",
       "Publicar solo agregados: el visor no debe exponer datos individuales."]
rows = "".join(f"<tr><td>{html.escape(i)}</td><td>{r.Usuaria}</td><td>{r.Conductora}</td><td>{'—' if pd.isna(r.razon) else r.razon}</td></tr>" for i, r in com.iterrows())
doc = f"""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>UpGirl · Reporte de insights</title><style>
:root{{--bg:#fff;--fg:#0f172a;--mu:#64748b;--ln:#e2e8f0;--ac:#7c3aed}}
@media(prefers-color-scheme:dark){{:root{{--bg:#0f172a;--fg:#f1f5f9;--mu:#94a3b8;--ln:#334155}}}}
body{{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,sans-serif}}
main{{max-width:920px;margin:auto;padding:32px 20px 64px}}h1{{font-size:2rem;margin:0}}h2{{margin-top:2.4rem;border-bottom:1px solid var(--ln);padding-bottom:.3rem}}
.sub{{color:var(--mu)}}.k{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:24px 0}}
.k div{{border:1px solid var(--ln);border-radius:12px;padding:14px}}.k b{{display:block;font-size:1.9rem;color:var(--ac)}}
svg{{width:100%;height:auto}}.ax{{font-size:12px;fill:var(--fg)}}.vl{{font-size:11px;fill:var(--mu)}}.lg{{font-size:12px;fill:var(--fg)}}
table{{border-collapse:collapse;width:100%}}td,th{{padding:6px 8px;border-bottom:1px solid var(--ln);text-align:right}}td:first-child,th:first-child{{text-align:left}}
.nota{{background:color-mix(in srgb,var(--ac) 10%,transparent);border-radius:10px;padding:10px 14px;font-size:.9rem}}</style><main>
<h1>UpGirl · Reporte de insights</h1><p class="sub">Basado en datos anonimizados y generalizados · {len(df)} registros publicados</p>
<div class="k"><div><b>{tot['usuarias']}</b>usuarias</div><div><b>{tot['conductoras']}</b>conductoras</div><div><b>{tot['razon']}</b>usuarias por conductora</div><div><b>{dstat['mediana_km']} km</b>distancia mediana a conductora</div></div>
<h2>Hallazgos</h2>{li(h1)}
<h2>Oferta y demanda por comuna</h2>{barras([(i, int(r.Usuaria), int(r.Conductora)) for i, r in com.head(12).iterrows()], "Usuarias y conductoras por comuna")}
<h2>Distancia a la conductora más cercana</h2>{hist()}
<h2>Distribución espacial (esquemática)</h2>{mapa()}
<h2>Recomendaciones</h2>{li(rec)}
<h2>Detalle por comuna</h2><table><tr><th>Comuna</th><th>Usuarias</th><th>Conductoras</th><th>Razón U/C</th></tr>{rows}</table>
<h2>Metodología y límites</h2><p class="nota">Los datos se anonimizaron con seudónimos, ubicaciones generalizadas a celdas de ≥5 personas (1–10 km) y agrupación de comunas con menos de 5 registros. Se suprimió el 15% de los registros, lo que subestima zonas de baja densidad. Las distancias son aproximadas (±1–5 km) y miden cercanía geográfica, no tiempos de viaje. No hay fechas ni viajes, por lo que no se analiza uso ni evolución temporal.</p></main></html>"""
(ROOT / "reporte" / "index.html").write_text(doc, encoding="utf8")
print(json.dumps(ins, ensure_ascii=False, default=int)[:2500])
