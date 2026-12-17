(() => {
  'use strict';
  const COL = { Usuaria: '#7c3aed', Conductora: '#0d9488' };
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const state = { view: 'puntos', u: true, c: true, reg: '', com: '' };
  let all = [], map, popup;

  const dark = () => document.documentElement.dataset.theme === 'dark';
  const saved = localStorage.getItem('theme');
  document.documentElement.dataset.theme = saved || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');

  const styleUrl = () => `https://tiles.openfreemap.org/styles/${dark() ? 'dark' : 'positron'}`;

  map = new maplibregl.Map({
    container: 'map', center: [-70.9, -33.3], zoom: 8.3, maxZoom: 13, minZoom: 6, attributionControl: false, style: styleUrl()
  });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
  map.addControl(new maplibregl.ScaleControl({ unit: 'metric' }), 'bottom-right');
  map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: 'Datos anonimizados · Mapa © <a href="https://openfreemap.org">OpenFreeMap</a>' }), 'bottom-right');

  const fc = f => ({ type: 'FeatureCollection', features: f });
  const filtered = () => all.filter(f => {
    const p = f.properties;
    return (p.rol === 'Usuaria' ? state.u : state.c) && (!state.reg || p.region === state.reg) && (!state.com || p.comuna === state.com);
  });

  function addLayers() {
    const roleColor = ['match', ['get', 'rol'], 'Usuaria', COL.Usuaria, COL.Conductora];
    map.addSource('pts', { type: 'geojson', data: fc([]), cluster: true, clusterRadius: 30, clusterMaxZoom: 9 });
    map.addSource('heat', { type: 'geojson', data: fc([]) });
    map.addLayer({ id: 'heat', type: 'heatmap', source: 'heat', layout: { visibility: 'none' }, paint: {
      'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 6, 10, 9, 22, 11, 40, 13, 70], 'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 6, .35, 11, 1], 'heatmap-opacity': .85,
      'heatmap-color': ['interpolate', ['linear'], ['heatmap-density'], 0, 'rgba(124,58,237,0)', .2, '#c4b5fd', .5, '#f0abfc', .8, '#fb7185', 1, '#f97316'] } });
    map.addLayer({ id: 'clusters', type: 'circle', source: 'pts', filter: ['has', 'point_count'], paint: {
      'circle-color': '#6d28d9', 'circle-opacity': .85, 'circle-stroke-color': '#fff', 'circle-stroke-width': 2,
      'circle-radius': ['step', ['get', 'point_count'], 15, 10, 20, 30, 26] } });
    map.addLayer({ id: 'cluster-n', type: 'symbol', source: 'pts', filter: ['has', 'point_count'],
      layout: { 'text-field': '{point_count_abbreviated}', 'text-size': 12, 'text-font': ['Noto Sans Regular'] }, paint: { 'text-color': '#fff' } });
    map.addLayer({ id: 'pts', type: 'circle', source: 'pts', filter: ['!', ['has', 'point_count']], paint: {
      'circle-color': roleColor, 'circle-radius': ['interpolate', ['linear'], ['zoom'], 7, 4, 13, 9], 'circle-opacity': .85,
      'circle-stroke-color': '#fff', 'circle-stroke-width': 1.5 } });

  }

  function bindEvents() {
    map.on('click', 'clusters', e => {
      const f = map.queryRenderedFeatures(e.point, { layers: ['clusters'] })[0];
      map.getSource('pts').getClusterExpansionZoom(f.properties.cluster_id).then(z => map.easeTo({ center: f.geometry.coordinates, zoom: z + .5 }));
    });
    map.on('click', 'pts', e => {
      const p = e.features[0].properties;
      popup && popup.remove();
      popup = new maplibregl.Popup({ offset: 12, closeButton: false }).setLngLat(e.features[0].geometry.coordinates)
        .setHTML(`<div class="pop"><b>${esc(p.comuna)}</b><span>${esc(p.region)}</span><br><span class="tag" style="background:${COL[p.rol]}">${esc(p.rol)}</span>
          <br><span>Ubicación aproximada, no exacta</span></div>`).addTo(map);
    });
    for (const l of ['clusters', 'pts']) {
      map.on('mouseenter', l, () => map.getCanvas().style.cursor = 'pointer');
      map.on('mouseleave', l, () => map.getCanvas().style.cursor = '');
    }
  }

  function render() {
    const f = filtered();
    map.getSource('pts').setData(fc(f));
    map.getSource('heat').setData(fc(f));
    const heat = state.view === 'calor';
    map.setLayoutProperty('heat', 'visibility', heat ? 'visible' : 'none');
    for (const l of ['clusters', 'cluster-n', 'pts']) map.setLayoutProperty(l, 'visibility', heat ? 'none' : 'visible');
    const u = f.filter(x => x.properties.rol === 'Usuaria').length, c = f.length - u;
    $('k-u').textContent = u; $('k-c').textContent = c;
    $('k-r').textContent = c ? (u / c).toFixed(1).replace('.', ',') : '–';
    $('empty').hidden = f.length > 0;
    chart();
  }

  function chart() {
    // ranking por comuna con los filtros de rol y región (no el de comuna, para poder cambiar de selección)
    const m = new Map();
    for (const { properties: p } of all) {
      if ((state.reg && p.region !== state.reg) || p.comuna.startsWith('Otras')) continue;
      const e = m.get(p.comuna) || { u: 0, c: 0 };
      p.rol === 'Usuaria' ? e.u++ : e.c++; m.set(p.comuna, e);
    }
    const rows = [...m].sort((a, b) => (b[1].u + b[1].c) - (a[1].u + a[1].c)).slice(0, 10);
    const mx = Math.max(1, ...rows.map(r => r[1].u + r[1].c));
    $('chart').innerHTML = rows.map(([n, e]) => `<li class="${n === state.com ? 'on' : ''}"><button data-c="${esc(n)}" aria-label="${esc(n)}: ${e.u} usuarias y ${e.c} conductoras">
      <span class="n" title="${esc(n)}">${esc(n)}</span><span class="bar" style="width:${(e.u + e.c) / mx * 100}%"><i style="flex:${e.u}"></i><i style="flex:${e.c}"></i></span><span class="t">${e.u + e.c}</span></button></li>`).join('');
  }

  function fit() {
    const f = filtered(); if (!f.length) return;
    const b = new maplibregl.LngLatBounds();
    f.forEach(x => b.extend(x.geometry.coordinates));
    map.fitBounds(b, { padding: { top: 60, bottom: 60, left: 60, right: 60 }, maxZoom: 12, duration: 700 });
  }

  function fillSelects() {
    const regs = [...new Set(all.map(f => f.properties.region))].sort();
    $('f-reg').innerHTML = '<option value="">Todas</option>' + regs.map(r => `<option>${esc(r)}</option>`).join('');
    fillComunas();
  }
  function fillComunas() {
    const cs = [...new Set(all.filter(f => !state.reg || f.properties.region === state.reg).map(f => f.properties.comuna))].sort((a, b) => a.localeCompare(b, 'es'));
    $('f-com').innerHTML = '<option value="">Todas</option>' + cs.map(c => `<option>${esc(c)}</option>`).join('');
    $('f-com').value = cs.includes(state.com) ? state.com : (state.com = '');
  }

  // eventos
  $('f-u').onchange = e => { state.u = e.target.checked; render(); };
  $('f-c').onchange = e => { state.c = e.target.checked; render(); };
  $('f-reg').onchange = e => { state.reg = e.target.value; state.com = ''; fillComunas(); render(); fit(); };
  $('f-com').onchange = e => { state.com = e.target.value; render(); fit(); };
  $('btn-reset').onclick = () => {
    Object.assign(state, { u: true, c: true, reg: '', com: '' });
    $('f-u').checked = $('f-c').checked = true; $('f-reg').value = ''; fillComunas(); render();
    map.flyTo({ center: [-70.9, -33.3], zoom: 8.3 });
  };
  document.querySelectorAll('[data-view]').forEach(b => b.onclick = () => {
    state.view = b.dataset.view;
    document.querySelectorAll('[data-view]').forEach(x => x.setAttribute('aria-pressed', x === b));
    render();
  });
  $('chart').onclick = e => {
    const b = e.target.closest('button'); if (!b) return;
    const c = b.dataset.c; state.com = state.com === c ? '' : c; $('f-com').value = state.com; render(); fit();
  };
  $('btn-theme').onclick = () => {
    document.documentElement.dataset.theme = dark() ? 'light' : 'dark';
    localStorage.setItem('theme', document.documentElement.dataset.theme); map.setStyle(styleUrl(), { diff: false });
  };
  $('btn-panel').onclick = () => {
    const o = $('panel').classList.toggle('open'); $('btn-panel').setAttribute('aria-expanded', o);
  };
  document.addEventListener('keydown', e => { if (e.key === 'Escape') { $('panel').classList.remove('open'); popup && popup.remove(); } });

  const dataP = fetch('data/puntos.geojson').then(r => r.json()).then(j => j.features);
  let bound = false;
  map.on('style.load', () => {
    addLayers();
    if (!bound) { bound = true; bindEvents(); }
    dataP.then(f => {
      const first = !all.length;
      all = f;
      if (first) { fillSelects(); fit(); }
      render();
    }).catch(() => { $('empty').hidden = false; $('empty').textContent = 'No se pudieron cargar los datos'; });
  });
})();
