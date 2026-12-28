/* Published ranges of each forage turned into scores from 0 to 100. Used by the page and by the map worker. */

/* Rounded, so that a value that scores exactly 60 is a fit in the map, the list and the click alike. */
function rangeScore(value, limits) {
  return Math.round(rawScore(value, limits) * 1e6) / 1e6;
}
function rawScore(value, [low, from, to, high]) {
  if (low !== null && value < low || high !== null && value > high) return 0;
  if (value < from) return low === from ? 100 : 100 * (value - low) / (from - low);
  if (value > to) return high === null || high === to ? 100 : 100 * (high - value) / (high - to);
  return 100;
}

/* Scores of the six factors, always in this order. The lowest one is the result. e.soil lists the soil score of each forage. */
const FACTORS = ['rain', 'temp', 'cold', 'dry', 'ph', 'soil'];
function factorScores(p, e) {
  return [rangeScore(e.rain, p.rain), rangeScore(e.temp, p.temp),
    p.cold === null || e.cold >= p.cold ? 100 : 0, p.dry === null || e.dry <= p.dry ? 100 : 0, rangeScore(e.ph, p.ph), e.soil[p.id]];
}
const scoreOf = (p, e) => Math.min(...factorScores(p, e));

function applyChange(e, s) {
  return {...e, rain: e.rain * (s.dryYear ? e.share : 1) * (1 + s.rain / 100), temp: e.temp + s.temp, cold: e.cold + s.temp, dry: e.dry, ph: Math.max(0, Math.min(14, e.ph + s.ph))};
}

async function inflate(buffer, kind) {
  return new Uint8Array(await new Response(new Blob([buffer]).stream().pipeThrough(new DecompressionStream(kind))).arrayBuffer());
}

/* Area tables: grassland hectares of a country in classes of rainfall, temperature, coldest month, dry months, pH and soil. */
function readTable(bytes, base, step) {
  const n = bytes.length / 15, half = step === 2 ? .5 : 0, col = i => bytes.subarray(i * n, (i + 1) * n);
  const area = bytes.slice(7 * n), [r, t, c, d, h, low, high] = [0, 1, 2, 3, 4, 5, 6].map(col), g = Uint16Array.from(low, (v, i) => v | high[i] << 8);
  return {n, r, t, c, d, h, g, cultivated: new Float32Array(area.buffer, 0, n), natural: new Float32Array(area.buffer, 4 * n, n),
    rain: i => 20 * base ** (i + half), temp: i => (i - 100 + half) / 2, cold: i => i - 8 + .5, ph: i => (i + half) / 10};
}

/* Hectares that reach the threshold for each forage, and the hectares where each factor alone is enough to rule it out. */
function summarize(table, profiles, change, cover, threshold, soils) {
  const {n, r, t, c, d, h, g} = table, area = new Float32Array(n);
  let total = 0, none = 0;
  for (let i = 0; i < n; i++) total += area[i] = (cover !== 'natural' ? table.cultivated[i] : 0) + (cover !== 'cultivated' ? table.natural[i] : 0);
  const any = new Uint8Array(n), out = {};
  for (const p of profiles) {
    const at = (f, make) => Float32Array.from({length: 256}, (_, i) => rangeScore(make(i), p[f]));
    const R = at('rain', i => table.rain(i) * (1 + change.rain / 100)), T = at('temp', i => table.temp(i) + change.temp), H = at('ph', i => Math.max(0, Math.min(14, table.ph(i) + change.ph)));
    const C = Float32Array.from({length: 256}, (_, i) => p.cold === null || table.cold(i) + change.temp >= p.cold ? 100 : 0);
    const D = Float32Array.from({length: 256}, (_, i) => p.dry === null || i <= p.dry ? 100 : 0);
    const k = soils.forages.indexOf(p.id), G = Float32Array.from(soils.scores, row => row[k]);
    let fit = 0; const limits = [0, 0, 0, 0, 0, 0];
    for (let i = 0; i < n; i++) {
      const s = [R[r[i]], T[t[i]], C[c[i]], D[d[i]], H[h[i]], G[g[i]]], low = Math.min(s[0], s[1], s[2], s[3], s[4], s[5]);
      if (low >= threshold) { fit += area[i]; any[i] = 1; } else for (let f = 0; f < 6; f++) if (s[f] < threshold) limits[f] += area[i];
    }
    out[p.id] = {fit, limits};
  }
  for (let i = 0; i < n; i++) if (!any[i]) none += area[i];
  return {total, none, forages: out};
}
