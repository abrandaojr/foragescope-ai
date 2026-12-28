/* Reads 1 km climate tiles from this site and 30 m archives from OpenGeoHub, scores the forages and paints map tiles. */
importScripts('rules.js');
const STEP30 = .00025;
let local, cogs, soils, empty, profiles, threshold, luts = {}, lutKey = '';
const cache = new Map(), LIMIT = 90;

function remember(key, make) {
  if (cache.has(key)) { const v = cache.get(key); cache.delete(key); cache.set(key, v); return v; }
  const v = make().catch(e => { cache.delete(key); throw e; });
  cache.set(key, v);
  while (cache.size > LIMIT) cache.delete(cache.keys().next().value);
  return v;
}

async function bytes(url, start, size) {
  for (let attempt = 0; ; attempt++) {
    try {
      const r = await fetch(url, start === undefined ? {} : {headers: {Range: `bytes=${start}-${start + size - 1}`}});
      if (!r.ok) throw new Error(r.status + ' ' + url);
      return await r.arrayBuffer();
    } catch (e) { if (attempt === 2) throw e; await new Promise(f => setTimeout(f, 400 * (attempt + 1))); }
  }
}

/* Tiles of 1 km hosted with this page, one set for climate and one for grassland and soil. */
function localTile(set, level, y, x) {
  const name = `${level}_${y}_${x}`, info = local[set];
  if (!info.names.has(name)) return Promise.resolve(null);
  return remember(set + name, async () => {
    const raw = await inflate(await bytes(`data/${set}/${name}.bin`), 'gzip'), n = 512 * 512, planes = {};
    info.planes.forEach((plane, k) => {
      const out = new Int16Array(n), low = 2 * k * n, high = low + n;
      for (let row = 0, i = 0; row < 512; row++) for (let col = 0, sum = 0; col < 512; col++, i++) out[i] = sum += raw[low + i] | raw[high + i] << 8;
      planes[plane] = out;
    });
    return planes;
  });
}

/* Position of one block of a remote archive. Long tables are read in pieces of 512 entries. */
async function entry(name, level, field, i) {
  const t = cogs[name].levels[level][field];
  if (Array.isArray(t)) return t[i];
  const part = Math.floor(i / 512), view = new DataView(await remember(`${name}${level}${field}${part}`, () => bytes(cogs[name].url, t.at + part * 512 * t.size, 512 * t.size)));
  const at = (i - part * 512) * t.size;
  if (at + t.size > view.byteLength) return 0;
  return t.size === 8 ? Number(view.getBigUint64(at, true)) : t.size === 4 ? view.getUint32(at, true) : view.getUint16(at, true);
}

function block(name, level, y, x) {
  const c = cogs[name], l = c.levels[level], across = Math.ceil(l.w / l.t), i = y * across + x;
  if (x < 0 || y < 0 || x >= across || y >= Math.ceil(l.h / l.t)) return Promise.resolve(null);
  return remember(`${name}/${level}/${i}`, async () => {
    const [at, size] = await Promise.all([entry(name, level, 'o', i), entry(name, level, 'n', i)]);
    if (!size) return null;
    const raw = await inflate(await bytes(c.url, at, size), 'deflate');
    const out = l.b === 8 ? raw : l.s === 2 ? new Int16Array(raw.buffer) : new Uint16Array(raw.buffer);
    if (l.p === 2) for (let row = 0; row < l.t; row++) for (let i = row * l.t + 1, end = (row + 1) * l.t; i < end; i++) out[i] += out[i - 1];
    return out;
  });
}

/* Values of one source for a square of points. Rows follow the latitudes of the web map. */
async function sample(source, west, lats, step) {
  const n = lats.length;
  const own = local[source], c = cogs[source], base = own ? own.step : c.step;
  const top = own ? own.north : c.y, left = own ? -180 : c.x, count = own ? own.levels : c.levels.length;
  const level = Math.max(own?.first ?? 0, Math.min(count - 1, Math.floor(Math.log2(step / base) + .3))), s = base * 2 ** level, size = own ? 512 : c.levels[level].t;
  const w = own ? Math.floor(43200 / 2 ** level) : c.levels[level].w, h = own ? Math.floor(15840 / 2 ** level) : c.levels[level].h;
  const cols = new Int32Array(n), rows = new Int32Array(n);
  for (let i = 0; i < n; i++) { cols[i] = Math.floor((west + (i + .5) * step - left) / s); rows[i] = Math.floor((top - lats[i]) / s); }
  const x0 = Math.floor(cols[0] / size), x1 = Math.floor(cols[n - 1] / size), y0 = Math.floor(rows[0] / size), y1 = Math.floor(rows[n - 1] / size), jobs = [];
  for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) jobs.push((own ? localTile(source, level, y, x) : block(source, level, y, x)).then(data => [y, x, data]));
  const tiles = Object.fromEntries((await Promise.all(jobs)).map(([y, x, d]) => [y + ',' + x, d]));
  return {cols, rows, size, w, h, tile: (r, c) => tiles[Math.floor(r / size) + ',' + Math.floor(c / size)]};
}
function pick(s, plane, i, j) {
  const r = s.rows[i], c = s.cols[j];
  if (r < 0 || c < 0 || r >= s.h || c >= s.w) return null;
  const t = s.tile(r, c), at = (r % s.size) * s.size + c % s.size;
  return t ? (plane ? t[plane][at] : t[at]) : null;
}

/* One table per factor and forage: position is the stored integer, value is the score. */
function prepare(change) {
  const key = JSON.stringify(change);
  if (key === lutKey) return luts;
  const table = (n, f) => Float32Array.from({length: n}, (_, i) => f(i));
  return lutKey = key, luts = Object.fromEntries(profiles.map(p => [p.id, {
    rain: table(3000, i => rangeScore(i * 5 * (1 + change.rain / 100), p.rain)), temp: table(700, i => rangeScore((i - 400) * .2 + change.temp, p.temp)),
    cold: table(300, i => p.cold === null || (i - 200) * .5 + change.temp >= p.cold ? 100 : 0), dry: table(13, i => p.dry === null || i <= p.dry ? 100 : 0),
    ph: table(141, i => rangeScore(Math.max(0, Math.min(14, i / 10 + change.ph)), p.ph)),
    soil: Float32Array.from(soils.scores, row => row[soils.forages.indexOf(p.id)])}]));
}
const clampTo = (v, n) => v < 0 ? 0 : v >= n ? n - 1 : v;

const inks = colors => colors.map(c => c && [parseInt(c.slice(1, 3), 16), parseInt(c.slice(3, 5), 16), parseInt(c.slice(5, 7), 16)]);

/* Above this step, in degrees, the tiles of this page are as fine as the screen. */
const COARSE = .006;

async function paint({z, x, y, n, view, fine}) {
  const span = 360 / 2 ** z, west = -180 + x * span, step = span / n;
  const lats = Float64Array.from({length: n}, (_, i) => Math.atan(Math.sinh(Math.PI * (1 - 2 * (y + (i + .5) / n) / 2 ** z))) * 180 / Math.PI);
  const image = new Uint8ClampedArray(n * n * 4), put = (k, c, a) => { if (c) { image[k] = c[0]; image[k + 1] = c[1]; image[k + 2] = c[2]; image[k + 3] = a; } };
  const colors = inks(view.colors);
  if (lats[0] <= -56 || lats[n - 1] >= 76) return image;
  if (view.kind === 'source' && view.source === 'gpw2024' && !fine) {
    // The 2024 classes are hosted here as shares, so this layer opens at once.
    const s = await sample('grass', west, lats, step);
    for (let i = 0, k = 0; i < n; i++) for (let j = 0; j < n; j++, k += 4) {
      const a = pick(s, 'cultivated', i, j), b = pick(s, 'natural', i, j), share = Math.max(0, a) + Math.max(0, b);
      if (share >= 10) put(k, colors[a > b ? 0 : 1], 60 + Math.min(195, share * .3));
    }
    return image;
  }
  if (view.kind === 'source') {
    const near = view.source === 'ph' && !fine, plane = near ? 'ph' : view.plane, s = await sample(near ? 'grass' : view.source, west, lats, step), nodata = plane ? -999 : cogs[view.source].nodata;
    for (let i = 0, k = 0; i < n; i++) for (let j = 0; j < n; j++, k += 4) {
      const v = pick(s, plane, i, j);
      if (v === null || v === nodata || v <= -999) continue;
      let c = 0;
      if (view.values) { c = view.values.indexOf(v); if (c < 0) continue; } else { const value = v * view.scale; if (value < view.min) continue; while (c < view.breaks.length && value >= view.breaks[c]) c++; }
      put(k, colors[c], 235);
    }
    return image;
  }
  const [ground, grass, land, soil] = await Promise.all([sample('ground', west, lats, step), sample(fine ? 'gpw2024' : 'grass', west, lats, step), sample('climate', west, lats, step), sample(fine ? 'ph' : 'grass', west, lats, step)]);
  const now = prepare(view.change), still = {rain: 0, temp: 0, ph: 0};
  const nowTables = profiles.map(p => now[p.id]); let before = null;
  if (view.kind === 'change') { before = prepare(still); before = profiles.map(p => before[p.id]); prepare(view.change); }
  const only = view.forage ? profiles.findIndex(p => p.id === view.forage) : -1;
  const wants = view.cover === 'both' ? v => v === 1 || v === 2 : view.cover === 'cultivated' ? v => v === 1 : v => v === 2;
  const total = (tables, r, t, c, d, h, g) => {
    let fits = 0;
    for (let p = only < 0 ? 0 : only; p < (only < 0 ? tables.length : only + 1); p++) {
      const L = tables[p];
      if (L.rain[r] >= threshold && L.temp[t] >= threshold && L.cold[c] >= threshold && L.dry[d] >= threshold && L.ph[h] >= threshold && L.soil[g] >= threshold) fits++;
    }
    return fits;
  };
  for (let i = 0, k = 0; i < n; i++) for (let j = 0; j < n; j++, k += 4) {
    let ink = 255;
    if (fine) { const g = pick(grass, null, i, j); if (g === null || !wants(g)) continue; }
    else {
      const a = view.cover === 'natural' ? 0 : pick(grass, 'cultivated', i, j), b = view.cover === 'cultivated' ? 0 : pick(grass, 'natural', i, j), share = Math.max(0, a) + Math.max(0, b);
      if (share < 10) continue;
      ink = 60 + Math.min(195, share * .3);
    }
    const kind = pick(ground, 'soil', i, j), rain = pick(land, 'rain', i, j), ph = pick(soil, fine ? null : 'ph', i, j);
    if (rain === null || rain === -999 || ph === null || ph === 255 || ph === -999 || kind === null || kind < 0 || kind === empty) { put(k, [125, 125, 134], ink); continue; }
    const left = view.change.dryYear ? pick(ground, 'share', i, j) : 100, r0 = clampTo(rain, 3000), r = left >= 0 && left < 100 ? Math.round(r0 * left / 100) : r0, t = clampTo(pick(land, 'temp', i, j) + 400, 700), c = clampTo(pick(land, 'cold', i, j) + 200, 300), d = clampTo(pick(land, 'dry', i, j), 13), h = clampTo(ph, 141);
    let cls;
    if (view.kind === 'change') { const diff = total(nowTables, r, t, c, d, h, kind) - total(before, r0, t, c, d, h, kind); cls = diff < 0 ? 0 : diff > 0 ? 2 : 1; }
    else if (only >= 0) { const L = nowTables[only], s = Math.min(L.rain[r], L.temp[t], L.cold[c], L.dry[d], L.ph[h], L.soil[kind]); cls = s === 0 ? 0 : s < 40 ? 1 : s < 60 ? 2 : s < 80 ? 3 : 4; }
    else { const f = total(nowTables, r, t, c, d, h, kind); cls = f === 0 ? 0 : f < 4 ? 1 : f < 7 ? 2 : f < 10 ? 3 : 4; }
    put(k, colors[cls], ink);
  }
  return image;
}

/* Values under one point, at the finest resolution of each source. */
async function probe({lat, lon, year, fine}) {
  const at = async (source, plane, step) => { const s = await sample(source, lon - step / 2, [lat], step); return plane ? plane.map(p => pick(s, p, 0, 0)) : pick(s, null, 0, 0); };
  if (!fine) {
    const [ground, cl, near] = await Promise.all([at('ground', local.ground.planes, STEP30), at('climate', local.climate.planes, STEP30), at('grass', local.grass.planes, STEP30)]);
    if (cl[0] === null || cl[0] === -999) return null;
    const v = Object.fromEntries(local.climate.planes.map((p, i) => [p, cl[i] * local.climate.scale[i]]));
    const known = ground[0] !== null && ground[0] >= 0 && ground[0] !== empty;
    return {...v, share: ground[1] >= 0 && ground[1] !== null ? ground[1] / 100 : 1, soil: known ? Object.fromEntries(soils.forages.map((id, i) => [id, soils.scores[ground[0]][i]])) : null, cattle: v.cattle < 0 ? null : v.cattle, ph: near[2] === null || near[2] === -999 ? null : near[2] / 10, grassland: Math.max(0, near[0]) / 10 + Math.max(0, near[1]) / 10};
  }
  const [grass, ph, height, gpp] = await Promise.all([at('gpw' + year, null, STEP30), at('ph', null, STEP30), at('height', null, STEP30), at('gpp', null, STEP30)]);
  return {ph: ph === null || ph === 255 ? null : ph / 10, grass, height: height === null || height < 0 ? null : height / 10, gpp: gpp === null || gpp >= 65000 ? null : gpp * .86};
}

let newest = 0;
onmessage = async ({data: m}) => {
  try {
    if (m.type === 'start') {
      const [climate, grass, ground, index, classes] = await Promise.all(['climate', 'grass', 'ground', 'cogs', 'soils'].map(u => fetch(`data/${u}.json`).then(r => r.json())));
      local = {climate, grass, ground}; cogs = index; soils = classes; empty = classes.scores.findIndex(row => row[0] < 0);
      for (const set of [climate, grass, ground]) set.names = new Set(set.tiles); ({profiles, threshold} = m);
      return postMessage({id: m.id, value: true});
    }
    if (m.type === 'round') { newest = m.round; return; }
    if (m.type === 'probe') return postMessage({id: m.id, value: await probe(m)});
    await new Promise(f => setTimeout(f));
    if (m.round < newest) return postMessage({id: m.id, stale: true});
    const step = 360 / 2 ** m.z / m.n, needs = step < COARSE && (m.view.kind !== 'source' || ['ph', 'gpw2024'].includes(m.view.source));
    const image = await paint({...m, fine: m.fine && needs});
    postMessage({id: m.id, value: image, more: needs && !m.fine, stale: m.round < newest}, [image.buffer]);
  } catch (e) { postMessage({id: m.id, error: String(e.message || e)}); }
};
