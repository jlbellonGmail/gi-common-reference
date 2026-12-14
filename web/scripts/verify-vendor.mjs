#!/usr/bin/env node
// Verifies the vendored GI Design System artifact (RF-9, CA-6):
// - SHA256SUMS lists exactly the three expected packages, every listed tarball exists with that hash, and no
//   unlisted tarball is present;
// - provenance.json names a source commit packed from a clean tree;
// - package-lock.json pins each @gi/* package to its vendored tarball with that tarball's sha512;
// - with --installed (after `npm ci`): each @gi/* package in node_modules is an installed copy (not a link) of that
//   version, and npm's record of the installation (node_modules/.package-lock.json) has the same tarball and sha512.
//   node scripts/verify-vendor.mjs [--installed]
import { createHash } from 'node:crypto';
import { existsSync, lstatSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const web = join(dirname(fileURLToPath(import.meta.url)), '..');
export const PACKAGES = { 'gi-tokens': '@gi/tokens', 'gi-theme-engine': '@gi/theme-engine', 'gi-components': '@gi/components' };

export function verifyVendor({ installed = false, root = web } = {}) {
  const vendor = join(root, 'vendor', 'gi-design-system');
  const problems = [];
  const read = (f) => readFileSync(join(vendor, f));
  const sums = readFileSync(join(vendor, 'SHA256SUMS'), 'utf8').trim().split('\n').filter((l) => l.trim()).map((l) => {
    const m = /^([0-9a-f]{64}) {2}(\S+)$/.exec(l);
    if (!m) problems.push(`SHA256SUMS: malformed line «${l}»`);
    return m && { sha256: m[1], file: m[2] };
  }).filter(Boolean);
  const listed = sums.map((s) => /^(gi-[a-z-]+)-(\d+\.\d+\.\d+)\.tgz$/.exec(s.file)?.[1]).sort();
  if (JSON.stringify(listed) !== JSON.stringify(Object.keys(PACKAGES).sort())) problems.push(`SHA256SUMS must list exactly ${Object.keys(PACKAGES).join(', ')} (found ${listed.join(', ') || 'none'})`);
  for (const f of readdirSync(vendor).filter((x) => x.endsWith('.tgz'))) if (!sums.some((s) => s.file === f)) problems.push(`${f}: not listed in SHA256SUMS`);
  const lock = JSON.parse(readFileSync(join(root, 'package-lock.json'), 'utf8'));
  const hidden = installed && existsSync(join(root, 'node_modules', '.package-lock.json')) ? JSON.parse(readFileSync(join(root, 'node_modules', '.package-lock.json'), 'utf8')) : undefined;
  if (installed && !hidden) problems.push('node_modules/.package-lock.json missing: run npm ci');
  for (const s of sums) {
    if (!existsSync(join(vendor, s.file))) { problems.push(`${s.file}: missing`); continue; }
    const bytes = read(s.file);
    const got = createHash('sha256').update(bytes).digest('hex');
    if (got !== s.sha256) { problems.push(`${s.file}: sha256 ${got} != ${s.sha256}`); continue; }
    const m = /^(gi-[a-z-]+)-(\d+\.\d+\.\d+)\.tgz$/.exec(s.file);
    const name = m && PACKAGES[m[1]];
    if (!name) continue;
    const integrity = `sha512-${createHash('sha512').update(bytes).digest('base64')}`;
    const resolved = `file:vendor/gi-design-system/${s.file}`;
    const key = `node_modules/${name}`;
    const pinned = lock.packages?.[key];
    if (pinned?.resolved !== resolved || pinned?.integrity !== integrity) problems.push(`${name}: package-lock.json does not pin ${s.file} with its sha512`);
    if (!installed) continue;
    const dir = join(root, 'node_modules', ...name.split('/'));
    if (!existsSync(dir)) { problems.push(`${name}: not installed`); continue; }
    if (lstatSync(dir).isSymbolicLink()) { problems.push(`${name}: is a link, not an installed package`); continue; }
    const v = JSON.parse(readFileSync(join(dir, 'package.json'), 'utf8')).version;
    if (v !== m[2]) problems.push(`${name}: installed ${v}, vendored ${m[2]}`);
    const rec = hidden?.packages?.[key];
    if (hidden && (rec?.resolved !== resolved || rec?.integrity !== integrity)) problems.push(`${name}: node_modules was installed from another tarball (run npm ci)`);
  }
  let provenance = {};
  try { provenance = JSON.parse(read('provenance.json').toString('utf8')); } catch { problems.push('provenance.json: missing or not JSON'); }
  if (!/^[0-9a-f]{40}$/.test(provenance.commit ?? '')) problems.push('provenance.json: no source commit');
  if (provenance.cleanTree !== true) problems.push('provenance.json: packed from a tree with uncommitted changes');
  return { problems, sums, provenance };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { problems, sums, provenance } = verifyVendor({ installed: process.argv.includes('--installed') });
  if (problems.length) { for (const p of problems) console.error(`FAIL ${p}`); process.exit(1); }
  console.log(`PASS ${sums.length} tarballs del GI Design System verificados (commit ${provenance.commit.slice(0, 12)})`);
}
