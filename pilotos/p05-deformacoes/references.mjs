// Copyright (c) 2026 InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
// Execute pinned original modules. No npm packages, UI, renderer or copied solver.
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';

const LIMIT = 1048576;
function need(ok, message) { if (!ok) throw new Error(message); }
function integer(n, lo, hi) { return Number.isInteger(n) && n >= lo && n <= hi; }
function finite(n) { return typeof n === 'number' && Number.isFinite(n) && Math.abs(n) <= 1e6; }
function point(p) { return Array.isArray(p) && p.length === 2 && p.every(finite); }
function checkRows(rows, h) {
  need(Array.isArray(rows) && integer(rows.length, 1, 1024), 'row count');
  for (const row of rows) {
    need(Array.isArray(row) && row.length <= h, 'influence count');
    const seen = new Set();
    for (const e of row) {
      need(Array.isArray(e) && e.length === 2 && integer(e[0], 0, h - 1) && finite(e[1]) && e[1] >= -1e-9, 'invalid influence');
      need(!seen.has(e[0]), 'duplicate influence'); seen.add(e[0]);
    }
  }
}
function check(r) {
  need(r && r.protocol === 'P05_REFS_V1', 'protocol version');
  need(['rigby2d', 'openbone'].includes(r.library), 'reference');
  need((r.library === 'rigby2d' ? ['auto', 'normalize', 'paint'] : ['normalize', 'set', 'restore']).includes(r.op), 'operation');
  need(integer(r.handles, 1, 16) && integer(r.repeat, 1, 32), 'count limit');
  const h = r.handles;
  if (r.op === 'auto') {
    need(Array.isArray(r.points) && integer(r.points.length, 1, 1024) && r.points.every(point), 'point count/values');
    need(Array.isArray(r.bone_points) && r.bone_points.length === h && r.bone_points.every(point), 'point-bone count/values');
    need(finite(r.scale) && r.scale >= 1e-6 && r.scale <= 64, 'scale limit');
    need([...r.points, ...r.bone_points].every(p => p.every(x => Math.abs(x * r.scale) <= 1e6)), 'scaled coordinate limit');
  } else checkRows(r.rows, h);
  if (r.op === 'restore') { checkRows(r.before_rows, h); need(r.before_rows.length === r.rows.length, 'restore shape'); }
  const locked = r.locked ?? [];
  need(Array.isArray(locked) && locked.length <= h && locked.every(i => integer(i, 0, h - 1)) && new Set(locked).size === locked.length, 'locked ids');
  need(integer(r.max_influences ?? 4, 1, 16), 'influence limit');
  need(r.keep_order === undefined || typeof r.keep_order === 'boolean', 'keep_order type');
  if (r.op === 'set' || r.op === 'paint') need(integer(r.bone, 0, h - 1), 'target bone');
  if (r.op === 'set') need(finite(r.value) && r.value >= 0 && r.value <= 1, 'target value');
  if (r.op === 'paint') {
    need(Array.isArray(r.points) && r.points.length === r.rows.length && r.points.every(point) && point(r.center), 'paint geometry');
    need(finite(r.radius) && r.radius > 0 && finite(r.strength) && r.strength >= 0 && r.strength <= 1, 'paint radius/strength');
    need(r.subtract === undefined || typeof r.subtract === 'boolean', 'subtract type');
  }
}
function run(r, api) {
  // Prepare fresh mutable values before every timed call: no cumulative edits.
  const h = r.handles;
  const lists = (r.rows ?? []).map(row => row.map(([i, weight]) => ({ bone: `b${i}`, weight })));
  const maps = lists.map(row => new Map(row.map(w => [w.bone, w.weight])));
  const before = (r.before_rows ?? []).map(row => new Map(row.map(([i, w]) => [`b${i}`, w])));
  const locked = new Set((r.locked ?? []).map(i => `b${i}`));
  const points = (r.points ?? []).map(p => p.map(x => x * (r.op === 'auto' ? r.scale : 1)));
  const bones = (r.bone_points ?? []).map((p, i) => ({ bone: `b${i}`, from: p.map(x => x * r.scale), to: p.map(x => x * r.scale) }));
  let result, returns = [], changed = null;
  const start = process.hrtime.bigint();
  if (r.library === 'rigby2d') {
    if (r.op === 'auto') result = api.autoWeights(points, bones);
    else if (r.op === 'normalize') result = lists.map(row => api.normalizeWeights(row, r.max_influences ?? 4, { keepOrder: r.keep_order ?? false }));
    else { changed = api.paintWeights(points, lists, `b${r.bone}`, r.center.slice(), r.radius, r.strength, r.subtract ?? false); result = lists; }
  } else {
    returns = maps.map((m, i) => {
      if (r.op === 'normalize') { api.renormalizeAround(m, locked); return null; }
      if (r.op === 'set') return api.setInfluence(m, `b${r.bone}`, r.value, locked);
      api.restoreLocked(m, before[i], locked); return null;
    });
  }
  const ns = Number(process.hrtime.bigint() - start);
  if (r.library === 'openbone') result = maps.map(m => [...m].map(([bone, weight]) => ({ bone, weight })));
  need(Array.isArray(result) && result.length === (r.op === 'auto' ? r.points.length : r.rows.length), 'reference output shape');
  const orders = [], weights = result.map(row => {
    const out = Array(h).fill(0), ids = [];
    for (const { bone, weight } of row) {
      need(typeof bone === 'string' && /^b\d+$/.test(bone), 'reference output bone');
      const i = Number(bone.slice(1));
      need(integer(i, 0, h - 1) && !ids.includes(i) && finite(weight), 'reference output value/id');
      out[i] = weight; ids.push(i);
    }
    orders.push(ids); return out;
  });
  return { data: { weights, orders, return_values: returns, changed_indices: changed }, ns };
}

try {
  need(process.argv.length === 4 && process.version === 'v24.22.3', 'Node version/arguments');
  const chunks = []; let bytes = 0;
  for await (const chunk of process.stdin) { bytes += chunk.length; need(bytes <= LIMIT, 'input byte limit'); chunks.push(chunk); }
  const r = JSON.parse(Buffer.concat(chunks).toString('utf8')); check(r);
  const api = await import(pathToFileURL(process.argv[r.library === 'rigby2d' ? 2 : 3]).href);
  const samples = [], hashes = new Set(); let data;
  for (let i = 0; i <= r.repeat; i++) {
    const out = run(r, api); data = out.data;
    hashes.add(createHash('sha256').update(JSON.stringify(data)).digest('hex'));
    if (i) samples.push(out.ns);
  }
  const output = JSON.stringify({ protocol: 'P05_REFS_RESULT_V1', node: process.version, ...data,
    algorithm_ns_samples: samples, warmup_calls_discarded: 1, unique_outputs: hashes.size });
  need(Buffer.byteLength(output) <= LIMIT, 'output byte limit');
  process.stdout.write(output + '\n');
} catch (e) {
  process.stderr.write(String(e?.message ?? e).slice(0, 512) + '\n'); process.exitCode = 2;
}
