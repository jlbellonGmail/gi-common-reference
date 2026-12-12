#!/usr/bin/env node
// Verifies the vendored GI Design System artifact (RF-9, CA-6): every tarball listed in SHA256SUMS exists with that
// hash, no unlisted tarball is present, provenance.json names the source commit, and — after `npm ci` — each @gi/*
// package in node_modules is an installed copy (not a link) whose version matches the tarball.
//   node scripts/verify-vendor.mjs [--installed]
import { createHash } from 'node:crypto';
import { existsSync, lstatSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

export const web = join(dirname(fileURLToPath(import.meta.url)), '..');
export const VENDOR = join(web, 'vendor', 'gi-design-system');
const PACKAGES = { 'gi-tokens': '@gi/tokens', 'gi-theme-engine': '@gi/theme-engine', 'gi-components': '@gi/components' };

export function verifyVendor({ installed = false } = {}) {
  const problems = [];
  const sums = readFileSync(join(VENDOR, 'SHA256SUMS'), 'utf8').trim().split('\n').map((l) => /^([0-9a-f]{64}) {2}(\S+)$/.exec(l)).filter(Boolean).map((m) => ({ sha256: m[1], file: m[2] }));
  const tarballs = readdirSync(VENDOR).filter((f) => f.endsWith('.tgz'));
  for (const f of tarballs) if (!sums.some((s) => s.file === f)) problems.push(`${f}: not listed in SHA256SUMS`);
  for (const s of sums) {
    const p = join(VENDOR, s.file);
    if (!existsSync(p)) { problems.push(`${s.file}: missing`); continue; }
    const got = createHash('sha256').update(readFileSync(p)).digest('hex');
    if (got !== s.sha256) problems.push(`${s.file}: sha256 ${got} != ${s.sha256}`);
  }
  const provenance = JSON.parse(readFileSync(join(VENDOR, 'provenance.json'), 'utf8'));
  if (!/^[0-9a-f]{40}$/.test(provenance.commit ?? '')) problems.push('provenance.json: no source commit');
  if (provenance.cleanTree !== true) problems.push('provenance.json: packed from a tree with uncommitted changes');
  if (installed) {
    for (const s of sums) {
      const m = /^(gi-[a-z-]+)-(\d+\.\d+\.\d+)\.tgz$/.exec(s.file);
      const name = m && PACKAGES[m[1]];
      if (!name) { problems.push(`${s.file}: unexpected package`); continue; }
      const dir = join(web, 'node_modules', ...name.split('/'));
      if (!existsSync(dir)) { problems.push(`${name}: not installed`); continue; }
      if (lstatSync(dir).isSymbolicLink()) { problems.push(`${name}: is a link, not an installed package`); continue; }
      const v = JSON.parse(readFileSync(join(dir, 'package.json'), 'utf8')).version;
      if (v !== m[2]) problems.push(`${name}: installed ${v}, vendored ${m[2]}`);
    }
  }
  return { problems, sums, provenance };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { problems, sums, provenance } = verifyVendor({ installed: process.argv.includes('--installed') });
  if (problems.length) { for (const p of problems) console.error(`FAIL ${p}`); process.exit(1); }
  console.log(`PASS ${sums.length} tarballs del GI Design System verificados (commit ${provenance.commit.slice(0, 12)})`);
}
