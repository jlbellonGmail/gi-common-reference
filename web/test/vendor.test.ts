// CA-6: the artifact check fails when a tarball, its listing, the lockfile pin or the installed copy does not match.
// Each case runs on a temporary copy of the real vendored artifact and lockfile, altered in one way.
import assert from 'node:assert/strict';
import { cpSync, mkdtempSync, mkdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
// @ts-expect-error plain ESM script without types
import { verifyVendor, web } from '../scripts/verify-vendor.mjs';

const roots: string[] = [];
after(() => { for (const r of roots) rmSync(r, { recursive: true, force: true }); });
/** A copy of web/ with the vendored artifact, both lockfiles and the installed @gi packages. */
function copy(): string {
  const root = mkdtempSync(join(tmpdir(), 'gi-vendor-'));
  roots.push(root);
  cpSync(join(web, 'vendor'), join(root, 'vendor'), { recursive: true });
  cpSync(join(web, 'package-lock.json'), join(root, 'package-lock.json'));
  mkdirSync(join(root, 'node_modules'), { recursive: true });
  cpSync(join(web, 'node_modules', '.package-lock.json'), join(root, 'node_modules', '.package-lock.json'));
  cpSync(join(web, 'node_modules', '@gi'), join(root, 'node_modules', '@gi'), { recursive: true });
  return root;
}
const problems = (root: string, installed = true) => (verifyVendor({ root, installed }) as { problems: string[] }).problems;
const V = (root: string, f: string) => join(root, 'vendor', 'gi-design-system', f);

test('[SIMULADO] el artefacto real y su instalación pasan', () => {
  assert.deepEqual(problems(copy()), []);
});

test('[SIMULADO] un tarball alterado falla por sha256', () => {
  const root = copy();
  const f = V(root, 'gi-tokens-0.1.0.tgz');
  const bytes = readFileSync(f);
  bytes[bytes.length - 1] = bytes[bytes.length - 1]! ^ 0xff;
  writeFileSync(f, bytes);
  assert.ok(problems(root).some((p) => /gi-tokens-0\.1\.0\.tgz: sha256/.test(p)));
});

test('[SIMULADO] un tarball sin listar, o una lista parcial o vacía, falla', () => {
  const extra = copy();
  writeFileSync(V(extra, 'gi-extra-0.1.0.tgz'), 'x');
  assert.ok(problems(extra).some((p) => /gi-extra-0\.1\.0\.tgz: not listed/.test(p)));
  const partial = copy();
  const sums = readFileSync(V(partial, 'SHA256SUMS'), 'utf8').split('\n').filter((l) => !l.includes('gi-components'));
  writeFileSync(V(partial, 'SHA256SUMS'), sums.join('\n'));
  assert.ok(problems(partial).some((p) => /must list exactly/.test(p)));
  const empty = copy();
  writeFileSync(V(empty, 'SHA256SUMS'), '');
  assert.ok(problems(empty).some((p) => /must list exactly/.test(p)));
});

test('[SIMULADO] procedencia sin commit o de un árbol con cambios falla', () => {
  const root = copy();
  writeFileSync(V(root, 'provenance.json'), JSON.stringify({ commit: 'abc', cleanTree: false }));
  const p = problems(root);
  assert.ok(p.some((x) => /no source commit/.test(x)) && p.some((x) => /uncommitted/.test(x)));
});

test('[SIMULADO] el lockfile o la instalación con otro tarball fallan', () => {
  const root = copy();
  const lock = JSON.parse(readFileSync(join(root, 'package-lock.json'), 'utf8'));
  lock.packages['node_modules/@gi/tokens'].integrity = 'sha512-AAAA';
  writeFileSync(join(root, 'package-lock.json'), JSON.stringify(lock));
  assert.ok(problems(root, false).some((p) => /@gi\/tokens: package-lock\.json does not pin/.test(p)));
  const inst = copy();
  const hidden = JSON.parse(readFileSync(join(inst, 'node_modules', '.package-lock.json'), 'utf8'));
  hidden.packages['node_modules/@gi/components'].integrity = 'sha512-BBBB';
  writeFileSync(join(inst, 'node_modules', '.package-lock.json'), JSON.stringify(hidden));
  assert.ok(problems(inst).some((p) => /@gi\/components: node_modules was installed from another tarball/.test(p)));
});

test('[SIMULADO] un paquete ausente, enlazado o de otra versión falla', () => {
  const missing = copy();
  rmSync(join(missing, 'node_modules', '@gi', 'theme-engine'), { recursive: true });
  assert.ok(problems(missing).some((p) => /@gi\/theme-engine: not installed/.test(p)));
  const linked = copy();
  rmSync(join(linked, 'node_modules', '@gi', 'theme-engine'), { recursive: true });
  symlinkSync(join(web, 'node_modules', '@gi', 'theme-engine'), join(linked, 'node_modules', '@gi', 'theme-engine'), 'junction');
  assert.ok(problems(linked).some((p) => /@gi\/theme-engine: is a link/.test(p)));
  const version = copy();
  const pj = join(version, 'node_modules', '@gi', 'tokens', 'package.json');
  writeFileSync(pj, JSON.stringify({ ...JSON.parse(readFileSync(pj, 'utf8')), version: '0.0.9' }));
  assert.ok(problems(version).some((p) => /@gi\/tokens: installed 0\.0\.9, vendored 0\.1\.0/.test(p)));
});
