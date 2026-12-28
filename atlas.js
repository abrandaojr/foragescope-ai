/* ForageScope AI, interface. The scores are in rules.js and the map painting in worker.js. */
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const el = (tag, attrs = {}, ...kids) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(attrs)) k in e && k !== 'list' ? e[k] = v : e.setAttribute(k, v); e.append(...kids); return e; };
const json = u => fetch(u).then(r => { if (!r.ok) throw new Error(u); return r.json(); });
const state = {country: null, forage: null, cover: 'both', layer: 'fit', year: 2024, change: {rain: 0, temp: 0, ph: 0, dryYear: false}};
let data, table, usual, dryTable, borders, map, grass, outline, results, baseline;

const GREENS = ['#d8b48c', '#dfe6b0', '#a9c97c', '#5f9c52', '#1f5a3e'], OCHRES = ['#f3e7c3', '#e3c274', '#c78f3a', '#8f5a1e', '#4f2f10'], BLUES = ['#e2ecef', '#adcdda', '#6da3bd', '#33708f', '#123f58'];
const gpw = {name: 'Parente et al. (2024), Global Pasture Watch', url: 'https://doi.org/10.1038/s41597-024-04139-6'};
const LAYERS = {
  fit: {group: 'Forages', label: 'Forages that fit', title: 'Number of forages that fit, of 16', keys: ['None', '1 to 3', '4 to 6', '7 to 9', '10 or more'], colors: GREENS},
  change: {group: 'Forages', label: 'What changes', title: 'Change in the number of forages that fit', keys: ['Fewer', 'Same', 'More'], colors: ['#b55436', '#d9d8cc', '#2b6f9b']},
  class: {group: 'Grassland', label: 'Grassland, 2000 to 2024', title: 'Grassland class at 30 m', source: 'gpw', year: true, values: [1, 2, 3], keys: ['Cultivated', 'Natural or semi-natural', 'Open shrubland'], colors: ['#c78f3a', '#5f9c52', '#d5cfb4'], cite: gpw},
  cultivated: {group: 'Grassland', label: 'Probability, cultivated', title: 'Probability of cultivated grassland, 2024', source: 'cultivated', scale: 1, min: 5, breaks: [20, 40, 60, 80], keys: ['5 to 19%', '20 to 39%', '40 to 59%', '60 to 79%', '80% or more'], colors: OCHRES, cite: gpw},
  natural: {group: 'Grassland', label: 'Probability, natural', title: 'Probability of natural or semi-natural grassland, 2024', source: 'natural', scale: 1, min: 5, breaks: [20, 40, 60, 80], keys: ['5 to 19%', '20 to 39%', '40 to 59%', '60 to 79%', '80% or more'], colors: GREENS.with(0, '#f0f1dc'), cite: gpw},
  changes: {group: 'Grassland', label: 'Class changes since 2000', title: 'Times the grassland class changed, 2000 to 2024', source: 'changes', scale: 1, min: 1, breaks: [2, 3, 4], keys: ['1', '2', '3', '4 or more'], colors: OCHRES.slice(1), cite: gpw},
  height: {group: 'Grassland', label: 'Vegetation height, 2024', title: 'Median height of short vegetation, 2024', source: 'height', scale: .1, min: .1, breaks: [.5, 1, 2, 3], keys: ['Under 0.5 m', '0.5 to 1 m', '1 to 2 m', '2 to 3 m', '3 m or more'], colors: GREENS.with(0, '#f0f1dc'), cite: {name: 'Global Pasture Watch, vegetation height', url: 'https://doi.org/10.5281/zenodo.15198658'}},
  gpp: {group: 'Grassland', label: 'Plant growth, 2022', title: 'Carbon fixed by grassland in 2022, grams per square meter', source: 'gpp', scale: .86, min: 1, breaks: [250, 500, 1000, 1500], keys: ['Under 250', '250 to 499', '500 to 999', '1,000 to 1,499', '1,500 or more'], colors: GREENS.with(0, '#f0f1dc'), cite: {name: 'Global Pasture Watch, gross primary productivity', url: 'https://doi.org/10.5281/zenodo.15675358'}},
  cattle: {group: 'Grassland', label: 'Cattle, 2022', title: 'Cattle per square kilometer, 2022', source: 'climate', plane: 'cattle', scale: 1, min: 1, breaks: [10, 25, 50, 100], keys: ['1 to 9', '10 to 24', '25 to 49', '50 to 99', '100 or more'], colors: OCHRES, cite: {name: 'Global Pasture Watch, cattle density', url: 'https://doi.org/10.5281/zenodo.17486471'}},
  glc: {group: 'Other pasture maps', label: 'Grassland, GLC_FCS30D', title: 'Grassland in the GLC_FCS30D land cover map, 2022', source: 'glc', values: [130], keys: ['Grassland'], colors: ['#5f9c52'], cite: {name: 'Zhang et al. (2024), GLC_FCS30D', url: 'https://doi.org/10.5194/essd-16-1353-2024'}},
  hyde: {group: 'Other pasture maps', label: 'Pasture, HYDE 3.2', title: 'Share of each 10 km cell in pasture, HYDE 3.2, 2016', source: 'hyde', scale: 1, min: 1, breaks: [20, 40, 60, 80], keys: ['1 to 19%', '20 to 39%', '40 to 59%', '60 to 79%', '80% or more'], colors: OCHRES, cite: {name: 'Klein Goldewijk et al. (2017), HYDE 3.2', url: 'https://doi.org/10.5194/essd-9-927-2017'}},
  rain: {group: 'Climate and soil', label: 'Rainfall', title: 'Yearly rainfall in mm, mean of 1981 to 2010', source: 'climate', plane: 'rain', scale: 5, min: 0, breaks: [500, 1000, 1500, 2500], keys: ['Under 500', '500 to 999', '1,000 to 1,499', '1,500 to 2,499', '2,500 or more'], colors: BLUES},
  dry: {group: 'Climate and soil', label: 'Dry months', title: 'Months with less rain in mm than twice the temperature in °C, 1981 to 2010', source: 'climate', plane: 'dry', scale: 1, min: 0, breaks: [3, 5, 7, 10], keys: ['0 to 2', '3 to 4', '5 to 6', '7 to 9', '10 to 12'], colors: OCHRES},
  temp: {group: 'Climate and soil', label: 'Temperature', title: 'Mean temperature of the growing months, 1981 to 2010', source: 'climate', plane: 'temp', scale: .2, min: -90, breaks: [10, 16, 22, 26], keys: ['Under 10 °C', '10 to 15 °C', '16 to 21 °C', '22 to 25 °C', '26 °C or more'], colors: OCHRES},
  share: {group: 'Climate and soil', label: 'Rain in a dry year', title: 'Rain of the driest year in five, share of the mean, 1991 to 2020', source: 'ground', plane: 'share', scale: 1, min: 0, breaks: [60, 70, 80, 90], keys: ['Under 60%', '60 to 69%', '70 to 79%', '80 to 89%', '90% or more'], colors: ['#8f5a1e', '#c78f3a', '#e3c274', '#adcdda', '#33708f'], cite: {name: 'CHIRPS 3.0, Climate Hazards Center', url: 'https://doi.org/10.15780/G2JQ0P'}},
  ph: {group: 'Climate and soil', label: 'Soil pH', title: 'Soil pH in water, 0 to 30 cm, 2020 to 2022', source: 'ph', scale: .1, min: 0, breaks: [5, 5.5, 6.5, 7.5], keys: ['Under 5', '5 to 5.4', '5.5 to 6.4', '6.5 to 7.4', '7.5 or more'], colors: ['#a5472b', '#dd9a63', '#efe3b5', '#8db7b5', '#2f6484']}
};
const SOURCES = [
  ['Grassland, yearly from 2000 to 2024, 30 m', gpw.name, gpw.url], ['Vegetation height, 30 m', LAYERS.height.cite.name, LAYERS.height.cite.url], ['Plant growth, 30 m', LAYERS.gpp.cite.name, LAYERS.gpp.cite.url],
  ['Cattle density, 1 km', LAYERS.cattle.cite.name, LAYERS.cattle.cite.url], ['Land cover, 30 m', LAYERS.glc.cite.name, LAYERS.glc.cite.url], ['Pasture share, 10 km', LAYERS.hyde.cite.name, LAYERS.hyde.cite.url],
  ['Rainfall and temperature, 1 km, 1981 to 2010', 'Karger et al. (2017), CHELSA 2.1', 'https://doi.org/10.1038/sdata.2017.122'], ['Soil pH, 30 m', 'OpenLandMap soil database, OpenGeoHub', 'https://doi.org/10.5281/zenodo.15470431'],
  ['Soil drainage, aluminum, salinity and clay, 1 km. Changed into scores and shared under CC BY-NC-SA 3.0 IGO, for noncommercial use', 'FAO and IIASA (2023), Harmonized World Soil Database 2.0', 'https://doi.org/10.4060/cc3823en'], ['Rain of dry years, 5 km, 1991 to 2020', LAYERS.share.cite.name, LAYERS.share.cite.url],
  ['Invasive plants, by country', 'Pagad et al. (2022), GRIIS', 'https://doi.org/10.5281/zenodo.6348164'], ['Records of the forages', 'GBIF.org', 'https://www.gbif.org/'], ['Background map', 'OpenStreetMap contributors', 'https://www.openstreetmap.org/copyright'], ['Country outlines', 'Natural Earth 5.1.1', 'https://www.naturalearthdata.com/']];

/* Worker */
const worker = new Worker('worker.js'), waiting = new Map(); let ticket = 0, round = 0;
worker.onmessage = ({data: m}) => { const w = waiting.get(m.id); waiting.delete(m.id); m.error ? w.reject(new Error(m.error)) : w.resolve(m); };
const ask = m => new Promise((resolve, reject) => { const id = ++ticket; waiting.set(id, {resolve, reject}); worker.postMessage({...m, id}); });

/* Text */
const number = (v, d = 0) => v.toLocaleString('en-US', {maximumFractionDigits: d, minimumFractionDigits: 0});
const percent = v => v > 0 && v < .01 ? 'under 1%' : `${number(v * 100)}%`;
const hectares = v => v >= 1e9 ? `${number(v / 1e9, 2)} billion hectares` : v >= 1e6 ? `${number(v / 1e6, v < 1e7 ? 1 : 0)} million hectares` : v >= 1000 ? `${number(Math.round(v / 1000) * 1000)} hectares` : `${number(v)} hectares`;
const WITH_THE = new Set(['United States of America', 'United Kingdom', 'Netherlands', 'Philippines', 'Democratic Republic of the Congo', 'Republic of the Congo', 'Central African Republic', 'Dominican Republic', 'United Arab Emirates', 'Solomon Islands', 'Gambia', 'Bahamas', 'Maldives', 'Marshall Islands', 'Falkland Islands', 'Comoros', 'Seychelles']);
const place = () => state.country === 'WORLD' ? 'the world' : (n => WITH_THE.has(n) ? 'the ' + n : n)(nameOf(state.country));
const nameOf = c => c === 'WORLD' ? 'The world' : data.places.countries.find(p => p.code === c)?.name ?? c;
const changed = () => Object.values(state.change).some(Boolean);
const signed = (v, d = 0) => (v > 0 ? '+' : v < 0 ? '−' : '') + number(Math.abs(v), d);
function changeText() {
  const {rain, temp, ph, dryYear} = state.change, parts = [];
  if (dryYear) parts.push('the rain of the driest year in five');
  if (rain) parts.push(`${Math.abs(rain)}% ${rain < 0 ? 'less' : 'more'} rain`);
  if (temp) parts.push(`${number(Math.abs(temp), 1)} °C ${temp < 0 ? 'less' : 'more'} heat`);
  if (ph) parts.push(`soil pH ${number(Math.abs(ph), 1)} ${ph < 0 ? 'lower' : 'higher'}`);
  return parts.length < 2 ? parts[0] : parts.slice(0, -1).join(', ') + ' and ' + parts.at(-1);
}
/* Common name inside a sentence. Names of places and peoples keep the capital. */
const inText = p => /^(Rhodes|Guinea|Napier|Bahia|Kikuyu|African)/.test(p.common) ? p.common : p.common.toLowerCase();
const profile = id => data.forages.profiles.find(p => p.id === id);
const share = (r, id) => r.total ? r.forages[id].fit / r.total : 0;

/* Results */
function compute() {
  const p = data.forages.profiles, t = data.forages.fit_threshold;
  table = state.change.dryYear ? dryTable : usual;
  baseline = summarize(usual, p, {rain: 0, temp: 0, ph: 0}, state.cover, t, data.soils);
  results = changed() ? summarize(table, p, state.change, state.cover, t, data.soils) : baseline;
}
const ranking = r => [...data.forages.profiles].sort((a, b) => share(r, b.id) - share(r, a.id));

/* The interval of the test against field records includes chance. */
const weak = id => data.forages.validation?.forages[id].auc_95[0] <= .5;
/* Listed as invasive here in the Global Register of Introduced and Invasive Species. */
const invasive = id => data.forages.invasive[id].invasive.includes(state.country);

/* Results of the current country and conditions as a table for other programs. */
function download() {
  const rows = [['country', 'forage', 'scientific_name', 'grassland', 'driest_year_in_five', 'rain_change_percent', 'temperature_change_c', 'ph_change', 'hectares_with_data', 'hectares_fit', 'share_fit', 'share_fit_unchanged', 'invasive_in_griis']];
  for (const p of ranking(results)) rows.push([state.country, p.common, p.name, state.cover, state.change.dryYear ? 'yes' : 'no', state.change.rain, state.change.temp, state.change.ph, Math.round(results.total), Math.round(results.forages[p.id].fit), share(results, p.id).toFixed(4), share(baseline, p.id).toFixed(4), state.country === 'WORLD' ? '' : invasive(p.id) ? 'yes' : 'not listed']);
  const a = el('a', {href: URL.createObjectURL(new Blob([rows.map(r => r.join(',')).join('\n') + '\n'], {type: 'text/csv'})), download: `foragescope_${state.country}.csv`}); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function render() {
  compute();
  const order = ranking(results), lead = state.forage ? profile(state.forage) : order[0], now = share(results, lead.id), was = share(baseline, lead.id);
  const kind = state.cover === 'both' ? 'grassland' : `${state.cover} grassland`;
  let headline;
  if (!results.total) headline = `No ${kind} with climate and soil data in ${place()}`;
  else if (!now && !was) headline = state.forage ? `${lead.common} does not fit the ${kind} of ${place()}` : `None of the 16 forages fits the ${kind} of ${place()}`;
  else if (changed()) { const same = percent(now) === percent(was); headline = `With ${changeText()}, ${inText(lead)} fits ${percent(now)} of the ${kind} of ${place()}, ${same ? 'as it does now' : `${now > was ? 'up' : 'down'} from ${percent(was)}`}`; }
  else headline = `${lead.common} fits ${percent(now)} of the ${kind} of ${place()}`;
  $('#headline').textContent = headline;
  $('#summary').textContent = results.total ? `${hectares(results.total)} of ${kind} mapped by Global Pasture Watch in 2024, compared with the ${changed() ? 'changed' : '1981 to 2010'} climate and the mapped soil.${invasive(lead.id) ? ` ${lead.common} is listed as invasive here.` : ''}${weak(lead.id) ? ` Field records do not confirm the published range of ${inText(lead)}.` : ''}` : '';
  const img = $('#plate'), src = `specimen/${lead.id}.webp`;
  if (img.getAttribute('src') !== src) { img.classList.remove('grow'); img.src = src; img.alt = `Pressed specimen of ${lead.name}`; img.onload = () => { void img.offsetWidth; img.classList.add('grow'); }; }
  $('#plate-credit').replaceChildren(el('b', {textContent: lead.common}), document.createElement('br'), el('i', {textContent: lead.name}), document.createElement('br'), `${[lead.specimen.country, lead.specimen.year].filter(Boolean).join(', ')}`);
  $('#list-hint').textContent = changed() ? 'The red mark shows the share before the change. Choose a forage to see it on the map.' : 'Choose a forage to see it on the map.';
  $('#forages').replaceChildren(...order.map(p => {
    const v = share(results, p.id), track = el('span', {className: 'track'}, el('span', {style: `width:${v * 100}%`}));
    if (changed()) track.append(el('u', {style: `left:${share(baseline, p.id) * 100}%`}));
    const b = el('button', {type: 'button'}, el('img', {src: `specimen/${p.id}_s.webp`, alt: '', loading: 'lazy'}), el('span', {}, el('b', {textContent: p.common}), el('i', {textContent: p.name}), ...(invasive(p.id) ? [el('em', {textContent: 'Listed as invasive here'})] : [])), track, el('span', {className: 'share'}, el('b', {textContent: percent(v)}), el('small', {textContent: hectares(results.forages[p.id].fit)})));
    b.setAttribute('aria-pressed', String(state.forage === p.id)); b.dataset.forage = p.id;
    b.onclick = () => choose(state.forage === p.id ? null : p.id);
    return el('li', {}, b, ...(state.forage === p.id && results.total ? [detail(p)] : []));
  }));
  $('#none-note').textContent = results.total ? `${percent(results.none / results.total)} of this grassland fits none of the 16 forages.` : '';
  controls(); legend();
}

const FACTOR_VIEW = {rain: ['Yearly rainfall', 0, 4000, 'mm', 'rain', 't'], temp: ['Temperature of the growing months', -5, 45, '°C', 'temp', 't'], ph: ['Soil pH', 3, 10, '', 'ph', 't']};
const LIMIT_NAMES = {rain: 'rainfall', temp: 'temperature in the growing months', cold: 'cold in the coldest month', dry: 'the length of the dry season', ph: 'soil pH', soil: 'drainage, aluminum, salt or clay'};

function rangeChart(p, key) {
  const [label, min, max, unit] = FACTOR_VIEW[key], W = innerWidth < 900 ? Math.min(560, innerWidth - 56) : 540, H = 104, wide = W / 56, x = v => (Math.max(min, Math.min(max, v)) - min) / (max - min) * W, bins = new Float64Array(56), idx = {rain: 'r', temp: 't', ph: 'h'}[key];
  const move = v => key === 'rain' ? v * (1 + state.change.rain / 100) : v + state.change[key];
  for (let i = 0; i < table.n; i++) { const a = (state.cover !== 'natural' ? table.cultivated[i] : 0) + (state.cover !== 'cultivated' ? table.natural[i] : 0); bins[Math.min(55, Math.floor(x(move(table[key](table[idx][i]))) / wide))] += a; }
  // Rainfall classes widen with rainfall, so neighbors are averaged to avoid false gaps.
  const smooth = [...bins].map((_, i) => ((bins[i - 1] ?? bins[i]) + 2 * bins[i] + (bins[i + 1] ?? bins[i])) / 4), top = Math.max(...smooth) || 1;
  const curve = smooth.map((v, i) => `L${(i + .5) * wide},${58 - 52 * v / top}`).join('');
  const [low, from, to, high] = p[key], end = high ?? max, text = (v, y, s, bold) => `<text x="${Math.min(W - 2, Math.max(2, x(v)))}" y="${y}" text-anchor="${x(v) < 24 ? 'start' : x(v) > W - 24 ? 'end' : 'middle'}" font-size="13" fill="#252a2d" ${bold ? 'font-weight="700"' : ''}>${s}</text>`;
  const marks = []; let last = -99;
  for (const [v, b] of [[low, 0], [from, 1], [to, 1], [high, 0]]) if (v !== null && x(v) - last > 32) { marks.push(text(v, 96, number(v, 1), b)); last = x(v); }
  const source = {t: 'Tropical Forages', e: 'EcoCrop', m: 'field studies'}, used = [...new Set([...p[key + '_source']].filter(c => source[c]).map(c => source[c]))].join(' and ');
  const box = el('div', {className: 'factor'}, el('h3', {}, label + (unit ? `, ${unit}` : ''), el('span', {textContent: used})));
  box.insertAdjacentHTML('beforeend', `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${label}. Main range ${from} to ${to}, outer limits ${low} to ${high ?? 'not published'} ${unit}."><path d="M${wide / 2},58${curve}L${W - wide / 2},58Z" fill="#c9cdbd"/><rect x="${x(low)}" y="62" width="${x(end) - x(low)}" height="14" fill="#a9c97c"/><rect x="${x(from)}" y="62" width="${Math.max(2, x(to) - x(from))}" height="14" fill="#1f5a3e"/>${marks.join('')}</svg>`);
  return box;
}

function detail(p) {
  const box = el('section', {className: 'detail', id: 'detail'});
  const r = results.forages[p.id], out = results.total - r.fit, keys = Object.keys(LIMIT_NAMES), worst = r.limits.indexOf(Math.max(...r.limits));
  const full = out < results.total * .005, title = el('h3', {className: 'finding', textContent: full ? `${p.common} meets every published range` : `${LIMIT_NAMES[keys[worst]].replace(/^./, c => c.toUpperCase())} limits ${inText(p)} the most`});
  const text = full ? '' : `It is enough to rule the forage out on ${percent(r.limits[worst] / results.total)} of the grassland. `;
  const extra = [p.cold === null ? 'No frost limit is published.' : `The coldest month must stay above ${number(p.cold, 1)} °C at night.`, p.dry === null ? 'No longest dry season is published.' : `The longest dry season published is ${p.dry} months.`].join(' ');
  box.append(title, el('button', {type: 'button', className: 'to-map', textContent: 'See it on the map', onclick: () => $('.map-side').scrollIntoView({behavior: 'smooth'})}), el('p', {textContent: text + p.note}), el('p', {className: 'hint', textContent: `Gray shape, where the grassland of ${place()} lies. Dark green bar, main published range. Light green bar, outer limits.`}), ...['rain', 'temp', 'ph'].map(k => rangeChart(p, k)), el('p', {textContent: extra}), soilNote(p), risk(p), evidence(p), el('p', {}, el('a', {href: p.factsheet, target: '_blank', rel: 'noopener', textContent: `${p.common} in Tropical Forages`})));
  return box;
}

/* What the soil map rules out for this forage, in the words of its rule. */
function soilNote(p) {
  const at = results.forages[p.id].limits[5] / results.total;
  return el('div', {className: 'factor'}, el('h3', {textContent: 'Does the soil drain well enough?'}), el('p', {textContent: `${p.soil.why} Drainage, aluminum, salt or heavy clay rule it out on ${percent(at)} of the grassland.`}));
}

function risk(p) {
  const {invasive: list, alien} = data.forages.invasive[p.id], here = list.includes(state.country), known = alien.includes(state.country), where = place();
  const text = here ? `The GRIIS register lists ${inText(p)} as an invasive alien plant in ${where}. Check national rules before any planting.` : known ? `The GRIIS register lists ${inText(p)} as an alien plant in ${where}, with no record of it being invasive.` : state.country === 'WORLD' ? '' : `The GRIIS register does not list ${inText(p)} as alien in ${where}. That is not proof of safety.`;
  return el('div', {className: 'factor'}, el('h3', {textContent: 'Could it spread beyond the pasture?'}), el('p', {textContent: `${text} ${list.length ? `It is listed as invasive in ${list.length} ${list.length === 1 ? 'country or territory' : 'countries and territories'}.` : ''}`.trim()}));
}

/* How much the result depends on the choice of 60 as the threshold, and how the ranges did against field records. */
function evidence(p) {
  const at = t => { const r = summarize(table, [p], state.change, state.cover, t, data.soils); return percent(r.forages[p.id].fit / r.total); }, check = data.forages.validation?.forages[p.id];
  const kids = [el('h3', {textContent: 'How sure is this result?'}), el('p', {textContent: `The share is ${at(40)} with a score of 40 as the threshold and ${at(80)} with 80.`})];
  if (check) kids.push(el('p', {textContent: `GBIF records of ${inText(p)} fall in ${number(check.cells)} separate places, and ${percent(check.reach['60'])} of them score 60 or more. A place with a record outscores random grassland of the same country ${number(check.auc * 100)} times in 100${check.auc_95[0] <= .5 ? ', which is not clearly better than chance' : ''}. The 95% interval is ${number(check.auc_95[0] * 100)} to ${number(check.auc_95[1] * 100)}.`}));
  return el('div', {className: 'factor'}, ...kids);
}

function controls() {
  const {rain, temp, ph, dryYear} = state.change;
  $('#o-rain').textContent = rain ? `${signed(rain)}%` : 'As mapped'; $('#o-temp').textContent = temp ? `${signed(temp, 1)} °C` : 'As mapped'; $('#o-ph').textContent = ph ? signed(ph, 1) : 'As mapped';
  $('#s-rain').value = rain; $('#s-temp').value = temp; $('#s-ph').value = ph; $('#reset').disabled = !changed();
  $$('[data-cover]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.cover === state.cover)));
  $$('[data-preset]').forEach(b => b.setAttribute('aria-pressed', String(!dryYear && b.dataset.preset === [rain, temp, ph].join(','))));
  $('#dry-year').setAttribute('aria-pressed', String(dryYear));
  $('#layer').value = state.layer; $('#layer [value=change]').disabled = !changed(); $('#year-box').hidden = !LAYERS[state.layer].year; $('#year-value').textContent = state.year;
}

function legend() {
  const l = LAYERS[state.layer], p = state.forage && profile(state.forage); let {title, keys, colors} = l, foot = '';
  if (state.layer === 'fit' && p) { title = `Score of ${inText(p)}, 0 to 100`; keys = ['0', '1 to 39', '40 to 59', '60 to 79, fits', '80 or more, fits']; }
  if (state.layer === 'change') { if (p) { title = `Where ${inText(p)} gains or loses`; keys = ['No longer fits', 'Same', 'Now fits']; } }
  if (!l.source) { keys = [...keys, 'No soil data']; colors = [...colors, '#7d7d86']; foot = 'Only grassland is colored, stronger where there is more of it. Zoom in for 30 m.'; }
  else if (l.cite) foot = l.cite.name;
  if (l.year) title += `, ${state.year}`;
  $('#legend').replaceChildren(el('b', {textContent: title}), el('div', {className: 'keys'}, ...keys.map((k, i) => el('span', {}, el('i', {style: `background:${colors[i]}`}), k))), ...(foot ? [el('p', {textContent: foot})] : []));
}

/* Map */
function view() {
  const l = LAYERS[state.layer];
  if (!l.source) return {kind: state.layer, forage: state.forage, cover: state.cover, change: {...state.change}, year: 2024, colors: l.colors};
  return {kind: 'source', source: l.year ? 'gpw' + state.year : l.source, plane: l.plane, scale: l.scale, min: l.min, breaks: l.breaks, values: l.values, colors: l.colors};
}
let busy = 0, failed = 0;
function progress(d) { busy += d; const s = $('#status'); s.classList.toggle('error', !busy && failed > 0); s.textContent = busy ? LAYERS[state.layer].source && !['climate', 'ground', 'ph'].includes(LAYERS[state.layer].source) || map?.getZoom() >= 8 ? 'Reading the 30 m maps' : 'Drawing the map' : failed ? 'Part of the map did not load. Move the map to try again.' : ''; document.body.dataset.busy = busy ? 'yes' : 'no'; }
const Grass = L.GridLayer.extend({
  createTile(coords, done) {
    const n = devicePixelRatio > 1 ? 512 : 256, c = el('canvas', {width: n, height: n});
    this.draw(c, coords).catch(() => {}); setTimeout(() => done(null, c)); return c;
  },
  async draw(canvas, {x, y, z}) {
    const mine = round; progress(1);
    try {
      // First the tiles of this page, then the 30 m archives when the zoom shows them.
      const job = {type: 'tile', x, y, z, n: canvas.width, view: view(), round: mine}, show = m => !m.stale && mine === round && canvas.getContext('2d').putImageData(new ImageData(m.value, canvas.width), 0, 0);
      const first = await ask(job); show(first);
      if (first.more && !first.stale) { show(await ask({...job, fine: true})); }
    } catch (e) { failed++; throw e; } finally { progress(-1); }
  },
  /* Redraw in place, so the map never blinks while a slider moves. */
  repaint() { failed = 0; worker.postMessage({type: 'round', round: ++round}); for (const t of Object.values(this._tiles)) this.draw(t.el, t.coords).catch(() => {}); }
});
function startMap() {
  map = L.map('map', {minZoom: 2, maxZoom: 15, worldCopyJump: false, maxBounds: [[-60, -190], [80, 190]], maxBoundsViscosity: .8, zoomControl: false}).setView([10, 15], 2);
  L.control.zoom({position: 'topleft'}).addTo(map); map.attributionControl.setPrefix('');
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19, noWrap: true, className: 'base', attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);
  map.createPane('grass').style.zIndex = 250;
  grass = new Grass({pane: 'grass', noWrap: true, updateWhenIdle: true, keepBuffer: 1, bounds: [[-56, -180], [76, 180]]}).addTo(map);
  outline = L.polyline([], {color: '#173c34', weight: 2, interactive: false}).addTo(map);
  map.on('click', e => inspect(e.latlng));
  new ResizeObserver(() => map.invalidateSize()).observe($('#map'));
}
function lines(code) {
  const i = data.places.countries.findIndex(c => c.code === code);
  return borders.filter(b => b[0] === i).map(b => { let x = b[1], y = b[2]; const out = [[y / 100, x / 100]]; for (let k = 3; k < b.length; k += 2) { x += b[k]; y += b[k + 1]; out.push([y / 100, x / 100]); } return out; });
}
function countryAt({lat, lng}) {
  for (const c of data.places.countries) {
    let inside = false;
    for (const ring of lines(c.code)) for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) { const [a, b] = ring[i], [p, q] = ring[j]; if ((a > lat) !== (p > lat) && lng < (q - b) * (lat - a) / (p - a) + b) inside = !inside; }
    if (inside) return c;
  }
}
async function inspect(at) {
  const box = el('div', {}, 'Reading the values'), popup = L.popup({maxWidth: 300, minWidth: 230}).setLatLng(at).setContent(box).openOn(map);
  const point = {type: 'probe', lat: at.lat, lon: at.lng, year: 2024}, country = countryAt(at);
  function show(v, fine) {
    const env = applyChange(v, state.change), fits = v.ph === null || v.soil === null ? null : data.forages.profiles.map(p => [p, scoreOf(p, env)]).filter(f => f[1] >= data.forages.fit_threshold).sort((a, b) => b[1] - a[1]);
    const kind = fine ? `${{0: 'Not grassland', 1: 'Cultivated grassland', 2: 'Natural or semi-natural grassland', 3: 'Open shrubland'}[v.grass] ?? 'Not mapped'} in this 30 m pixel` : `${number(v.grassland)}% grassland within 2 km`;
    const rows = [['Rainfall', `${number(v.rain)} mm`], ['Driest year in five', `${number(v.rain * v.share)} mm`], ['Dry months', v.dry], ['Growing months', `${number(v.temp, 1)} °C`], ['Coldest month, night', `${number(v.cold, 1)} °C`], ['Soil pH', v.ph ?? 'No data'], ['Cattle', v.cattle === null ? 'No data' : `${number(v.cattle)} per km²`]];
    if (fine) rows.push(['Vegetation height', v.height === null ? 'No data' : `${number(v.height, 1)} m`], ['Plant growth, 2022', v.gpp === null ? 'No data' : `${number(v.gpp)} g C/m²`]);
    box.replaceChildren(el('b', {textContent: kind}), el('dl', {}, ...rows.flatMap(([a, b]) => [el('dt', {textContent: a}), el('dd', {textContent: b})])),
      el('p', {textContent: fits === null ? 'No soil data, so no forage was scored.' : fits.length ? `Best scores${changed() ? ' after the change' : ''}. ${fits.slice(0, 3).map(([p, s]) => `${inText(p)} ${Math.floor(s)}`).join(', ')}.` : `None of the 16 forages fits${changed() ? ' after the change' : ''}.`}), ...(fine === false ? [el('p', {className: 'hint', textContent: 'Reading the 30 m maps'})] : fine === null ? [el('p', {className: 'hint', textContent: 'The 30 m maps did not answer. These are 1 to 2 km values.'})] : []));
    if (country && country.code !== state.country) box.append(el('a', {className: 'button', href: '#' + country.code, textContent: `Open ${country.short}`, onclick: () => map.closePopup()}));
    popup.update();
  }
  let near;
  try { near = (await ask(point)).value; } catch { box.textContent = 'The values did not load. Check the connection and click again.'; return popup.update(); }
  if (!near) { box.textContent = 'No land data here.'; return popup.update(); }
  show(near, false);
  try { show({...near, ...(await ask({...point, fine: true})).value}, true); } catch { show(near, null); }
}

/* Actions */
function choose(id) {
  const keep = document.activeElement?.dataset?.forage;
  state.forage = id; if (LAYERS[state.layer].source) state.layer = 'fit'; render(); grass.repaint();
  // The list was drawn again, so focus returns to the same row.
  if (keep) $(`[data-forage=${keep}]`)?.focus({preventScroll: true});
}
let timer;
function setChange(key, v) { state.change[key] = v; if (!changed() && state.layer === 'change') state.layer = 'fit'; render(); clearTimeout(timer); if (!LAYERS[state.layer].source) timer = setTimeout(() => grass.repaint(), 120); }

async function go() {
  const code = decodeURIComponent(location.hash.slice(1)).toUpperCase();
  if (code !== 'WORLD' && !data.totals[code]) { document.body.dataset.view = 'opening'; return; }
  document.body.dataset.view = 'atlas'; state.country = code; $('#country').value = code;
  if (!map) startMap(); map.invalidateSize(); map.closePopup();
  const c = data.places.countries.find(p => p.code === code);
  if (c) map.fitBounds([[c.bounds[1], c.bounds[0]], [c.bounds[3], c.bounds[2]]], {animate: false}); else map.setView([12, 15], innerWidth < 900 ? 2 : 3, {animate: false});
  outline.setLatLngs(c ? lines(code) : []);
  document.title = `${nameOf(code)} | ForageScope AI`;
  const read = async name => readTable(await inflate(await (await fetch(`data/country/${name}.bin`)).arrayBuffer(), 'gzip'), data.base, data.totals[code][4]);
  const [t, dry] = await Promise.all([read(code), state.change.dryYear ? read(code + '_dry') : null]);
  if (state.country !== code) return;
  usual = t; dryTable = dry; render(); document.body.dataset.ready = code; scrollTo(0, 0); $('#story').scrollTop = 0;
}

/* The table of dry years is read only when someone asks for it. */
async function dryYear(on) {
  const code = state.country;
  if (on && !dryTable) {
    $('#dry-year').disabled = true;
    try { dryTable = readTable(await inflate(await (await fetch(`data/country/${code}_dry.bin`)).arrayBuffer(), 'gzip'), data.base, data.totals[code][4]); }
    catch { $('#status').textContent = 'The dry year did not load. Check the connection and try again.'; return; }
    finally { $('#dry-year').disabled = false; }
    if (state.country !== code) { dryTable = null; return; }
  }
  state.change = {rain: 0, temp: 0, ph: 0, dryYear: on}; setChange('rain', 0);
}

async function start() {
  const [forages, places, countries, b, soils] = await Promise.all(['data/forages.json', 'data/places.json', 'data/countries.json', 'data/borders.json', 'data/soils.json'].map(json));
  data = {forages, places, soils, totals: countries.totals, base: countries.rain_base}; borders = b;
  const option = (v, t) => el('option', {value: v, textContent: t}), list = places.countries.filter(c => data.totals[c.code] && data.totals[c.code][0] + data.totals[c.code][1] > 0);
  $('#country').append(option('WORLD', 'The world'), ...list.map(c => option(c.code, c.name)));
  $('#opening-country').append(option('', 'Choose a country'), ...list.map(c => option(c.code, c.name)));
  for (const g of new Set(Object.values(LAYERS).map(l => l.group))) $('#layer').append(el('optgroup', {label: g}, ...Object.entries(LAYERS).filter(([, l]) => l.group === g).map(([k, l]) => option(k, l.label))));
  $('#frieze').append(...['maximus', 'brizantha', 'gayana', 'purpureus', 'notatum', 'nlemfuensis', 'guianensis'].map((id, i) => { const p = profile(id); return el('a', {href: '#WORLD', onclick: () => { state.forage = id; }}, el('img', {src: `specimen/${id}.webp`, alt: '', style: `--i:${i}`}), el('span', {}, p.common, el('i', {textContent: p.name}))); }));
  $('#source-list').append(...SOURCES.map(([what, who, url]) => el('li', {}, `${what}. `, el('a', {href: url, textContent: who}))));
  $('#specimen-list').append(...forages.profiles.map(({common, specimen: s}) => el('li', {}, `${common}. ${[s.collector?.replace(/[;.]?$/, '') ?? 'Collector not recorded', s.year ?? 'no date', s.herbarium].join(', ')}. `, el('a', {href: s.page, textContent: 'Record'}), ', ', el('a', {href: s.license_url, textContent: s.license}))));
  const v = forages.validation;
  if (v) {
    const all = Object.entries(v.forages).sort((a, b) => a[1].auc - b[1].auc), weak = all.filter(([, f]) => f.auc_95[0] <= .5).map(([id]) => inText(profile(id)));
    $('#check-text').textContent = `The ranges were compared with ${number(v.cells)} places where GBIF records the forages, which played no part in setting them. On average, ${percent(v.mean_reach_60)} of the places score 60 or more, and a place with a record outscores random grassland of the same country ${number(v.mean_auc * 100)} times in 100. Chance alone would give 50. ${weak.length ? `The test does not clearly beat chance for ${weak.join(', ')}.` : 'The test beats chance for all 16 forages.'}`;
    $('#check-date').textContent = `Records accessed on ${new Date(v.accessed + 'T12:00').toLocaleDateString('en-US', {dateStyle: 'long'})}. A record shows that the plant was there, not that it was productive, and collectors visit some countries more than others.`;
  }
  await ask({type: 'start', profiles: forages.profiles, threshold: forages.fit_threshold});
  $('#country').onchange = $('#opening-country').onchange = e => { if (e.target.value) location.hash = e.target.value; };
  $('#s-rain').oninput = e => setChange('rain', +e.target.value); $('#s-temp').oninput = e => setChange('temp', +e.target.value); $('#s-ph').oninput = e => setChange('ph', +e.target.value);
  $$('[data-preset]').forEach(b => b.onclick = () => { const [rain, temp, ph] = b.dataset.preset.split(',').map(Number); state.change = {rain, temp, ph, dryYear: false}; setChange('rain', rain); });
  $('#dry-year').onclick = () => dryYear(!state.change.dryYear);
  $('#reset').onclick = () => { state.change = {rain: 0, temp: 0, ph: 0, dryYear: false}; setChange('rain', 0); };
  $$('[data-cover]').forEach(b => b.onclick = () => { state.cover = b.dataset.cover; render(); grass.repaint(); });
  $('#layer').onchange = e => { state.layer = e.target.value; controls(); legend(); grass.repaint(); };
  $('#year').oninput = e => { state.year = +e.target.value; $('#year-value').textContent = state.year; legend(); clearTimeout(timer); timer = setTimeout(() => grass.repaint(), 250); };
  $('#download').onclick = download; $('#open-sources').onclick = () => $('#sources').showModal(); $('#close-sources').onclick = () => $('#sources').close();
  addEventListener('hashchange', go); await go(); document.body.dataset.loaded = 'yes';
}
start().catch(e => { console.error(e); document.body.dataset.view = 'opening'; $('.opening-text p').textContent = 'The data did not load. Check the connection and reload the page.'; });
