# UpGirl · Visor de mapas

Visor de mapas con estadísticas de uso de la aplicación UpGirl (usuarias y conductoras).
Paulo Andrade Clavero · 2023

- **Visor:** `index.html` (MapLibre GL JS + OpenFreeMap). Vista de puntos con clusters o mapa de calor, filtros por rol, región y comuna, ranking de comunas, modo claro/oscuro y diseño responsivo.
- **Reporte:** `reporte/index.html` con insights de oferta y demanda por comuna.
- **Datos:** `data/puntos.geojson`, ya anonimizado.

## Privacidad
El repositorio **no contiene datos personales**: sin nombres, direcciones ni ubicaciones exactas.
`scripts/anonimizar.py` asigna seudónimos (HMAC con sal secreta), generaliza la ubicación a celdas con al menos 5 personas (1–10 km), agrupa las comunas con menos de 5 registros y suprime lo que no alcanza k=5.
Los datos originales y la sal deben guardarse **fuera** del repositorio.

## Regenerar
```
python scripts/anonimizar.py --origen RUTA_PRIVADA/layers --sal RUTA_PRIVADA/sal.secreta
python scripts/reporte.py
python tests/test_privacidad.py [RUTA_PRIVADA/layers]
```
Para ver el visor en local: `python -m http.server` y abrir http://localhost:8000.
