// RF-12: the screen's server forwards only the read-only Reference routes of the contract and the branding
// session/theme routes; cookies travel only to and from the branding service. Upstreams are SIMULATED servers.
import assert from 'node:assert/strict';
import { createServer, type Server } from 'node:http';
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
// @ts-expect-error plain ESM script without types
import { allowedBranding, allowedReference, createCountriesServer } from '../scripts/serve.mjs';

const U = '11111111-1111-4111-8111-111111111111';
const ok = (m: string, p: string) => allowedReference(m, new URL(p, 'http://x')) as boolean;
const okB = (m: string, p: string) => allowedBranding(m, new URL(p, 'http://x')) as boolean;

test('[SIMULADO] lista blanca de Reference: solo GET, rutas y parámetros del contrato, valores válidos', () => {
  assert.ok(ok('GET', `/v1/countries?status=all&region_id=${U}&subregion_id=${U}&locale_id=${U}`));
  assert.ok(ok('GET', '/v1/regions?status=active'));
  assert.ok(ok('GET', `/v1/subregions?region_id=${U}`));
  assert.ok(ok('GET', '/v1/locales/by-code/es'));
  for (const p of ['/v1/countries?status=retired', '/v1/countries?q=peru', `/v1/countries?region_id=${U}&region_id=${U}`, '/v1/countries/by-alpha2/AR', '/v1/currencies', '/v1/conversions', '/v1/countries?region_id=x', '/v1/openapi/countries.json']) assert.equal(ok('GET', p), false, p);
  assert.equal(ok('POST', '/v1/countries?status=all'), false);
  // Keys inherited from Object.prototype are not parameters of any route: refused, never a TypeError (500).
  for (const k of ['constructor', 'toString', '__proto__', 'hasOwnProperty']) assert.equal(ok('GET', `/v1/countries?${k}=x`), false, k);
});

test('[SIMULADO] lista blanca de branding: sesión y temas publicados; nada que edite una marca', () => {
  assert.ok(okB('GET', '/api/branding/session'));
  assert.ok(okB('POST', '/api/branding/login'));
  assert.ok(okB('GET', `/api/themes/${U}/active`));
  assert.ok(okB('GET', `/api/themes/${U}/r3/base.0123456789ab.css`));
  assert.ok(okB('GET', `/api/themes/${U}/r3/logo-light.0123456789ab.svg`));
  const denied: [string, string][] = [['POST', '/api/branding/drafts'], ['POST', `/api/branding/drafts/${U}/publish`], ['POST', '/api/branding/rollback'], ['POST', '/api/branding/assets'], ['GET', '/api/branding/history'], ['GET', '/api/branding/session?x=1'], ['DELETE', '/api/branding/session'], ['GET', '/api/themes/..%2fsecrets/active'], ['GET', '/api/themes/a/r1/..%2f..%2fbranding%2fhistory']];
  for (const [m, p] of denied) assert.equal(okB(m, p), false, `${m} ${p}`);
});

let reference: Server; let branding: Server; let app: Server; let base = '';
const seen: { ref: { url: string; cookie?: string }[]; brand: { url: string; cookie?: string; body: string }[] } = { ref: [], brand: [] };
const listen = (s: Server) => new Promise<string>((r) => s.listen(0, '127.0.0.1', () => r(`http://127.0.0.1:${(s.address() as { port: number }).port}`)));

before(async () => {
  reference = createServer((req, res) => { seen.ref.push({ url: req.url!, cookie: req.headers.cookie }); res.writeHead(200, { 'content-type': 'application/json', 'set-cookie': 'leak=1' }); res.end('{"snapshot_version":1,"data":[]}'); });
  branding = createServer((req, res) => {
    let body = ''; req.on('data', (c) => (body += c)); req.on('end', () => { seen.brand.push({ url: req.url!, cookie: req.headers.cookie, body }); res.writeHead(200, { 'content-type': 'application/json', 'set-cookie': 'gi_sb_at=t; HttpOnly' }); res.end('{"backend":"supabase"}'); });
  });
  const [r, b] = await Promise.all([listen(reference), listen(branding)]);
  app = createCountriesServer({ referenceUrl: r, brandingUrl: b });
  base = await listen(app);
});
after(() => { for (const s of [reference, branding, app]) s?.close(); });

test('[SIMULADO] proxy: Reference sin cookies en ningún sentido; branding con cookies de sesión', async () => {
  const r = await fetch(`${base}/v1/countries?status=all`, { headers: { cookie: 'gi_sb_at=secret' } });
  assert.equal(r.status, 200);
  assert.equal(r.headers.get('set-cookie'), null, 'Reference no fija cookies a través de la pantalla');
  assert.deepEqual(seen.ref.at(-1), { url: '/v1/countries?status=all', cookie: undefined });
  const l = await fetch(`${base}/api/branding/login`, { method: 'POST', headers: { cookie: 'gi_sb_tenant=a', 'content-type': 'application/json' }, body: '{"email":"x@y.example","password":"p"}' });
  assert.equal(l.status, 200);
  assert.match(l.headers.get('set-cookie') ?? '', /gi_sb_at=t/);
  assert.deepEqual(seen.brand.at(-1), { url: '/api/branding/login', cookie: 'gi_sb_tenant=a', body: '{"email":"x@y.example","password":"p"}' });
});

test('[SIMULADO] proxy: rutas fuera de la lista no llegan a los servicios', async () => {
  const before = { ref: seen.ref.length, brand: seen.brand.length };
  assert.equal((await fetch(`${base}/v1/currencies`)).status, 404);
  assert.equal((await fetch(`${base}/v1/countries?status=all`, { method: 'POST' })).status, 405);
  assert.equal((await fetch(`${base}/api/branding/drafts`, { method: 'POST', body: '{}' })).status, 404);
  assert.deepEqual({ ref: seen.ref.length, brand: seen.brand.length }, before);
});

test('[SIMULADO] estáticos: CSP estricta, nosniff y ningún archivo fuera de dist (traversal codificado, %zz)', async () => {
  // A fixture build with a secret NEXT TO dist: every traversal below would reach it if the guard failed.
  const tmp = mkdtempSync(join(tmpdir(), 'countries-dist-'));
  mkdirSync(join(tmp, 'dist'));
  writeFileSync(join(tmp, 'dist', 'index.html'), '<!doctype html><title>fixture</title>');
  writeFileSync(join(tmp, 'secret.txt'), 'do not serve');
  const fixture = createCountriesServer({ referenceUrl: 'http://127.0.0.1:9', brandingUrl: undefined, distDir: join(tmp, 'dist') });
  const url = await listen(fixture);
  try {
    const page = await fetch(`${url}/countries/`);
    assert.equal(page.status, 200);
    assert.equal(await page.text(), '<!doctype html><title>fixture</title>');
    assert.match(page.headers.get('content-security-policy') ?? '', /default-src 'self'; script-src 'self'.*object-src 'none'.*frame-ancestors 'none'/);
    assert.equal(page.headers.get('x-content-type-options'), 'nosniff');
    for (const p of ['/countries/..%2fsecret.txt', '/countries/%2e%2e/secret.txt', '/countries/..%5csecret.txt', '/countries/%zz', '/secret.txt']) {
      const r = await fetch(`${url}${p}`);
      assert.equal(r.status, 404, p);
      assert.doesNotMatch(await r.text(), /do not serve/, p);
    }
  } finally { fixture.close(); rmSync(tmp, { recursive: true, force: true }); }
});

test('[SIMULADO] branding: un POST de otro sitio o sin JSON se rechaza y no llega al servicio', async () => {
  const before = seen.brand.length;
  const post = (headers: Record<string, string>) => fetch(`${base}/api/branding/login`, { method: 'POST', headers, body: '{"email":"x@y.example","password":"p"}' });
  assert.equal((await post({ 'content-type': 'text/plain' })).status, 403, 'formulario text/plain');
  assert.equal((await post({ 'content-type': 'application/json', origin: 'http://evil.example' })).status, 403, 'Origin ajeno');
  assert.equal((await post({ 'content-type': 'application/json', 'sec-fetch-site': 'cross-site' })).status, 403, 'Sec-Fetch-Site cross-site');
  assert.equal(seen.brand.length, before, 'ninguno llegó al servicio de branding');
  const host = new URL(base).host;
  assert.equal((await post({ 'content-type': 'application/json', origin: `http://${host}`, 'sec-fetch-site': 'same-origin' })).status, 200, 'la propia pantalla sí');
});

test('[SIMULADO] branding: un Host que no es loopback (DNS rebinding) se rechaza y no llega al servicio', async () => {
  const before = seen.brand.length;
  const { request } = await import('node:http');
  const status = (path: string, host: string, method = 'GET') => new Promise<number>((resolve, reject) => {
    const r = request(base + path, { method, headers: { host, 'content-type': 'application/json', origin: `http://${host}`, 'sec-fetch-site': 'same-origin' } }, (res) => { res.resume(); resolve(res.statusCode ?? 0); });
    r.on('error', reject);
    r.end(method === 'POST' ? '{}' : undefined);
  });
  assert.equal(await status('/api/branding/session', 'evil.example:4180'), 421);
  assert.equal(await status('/api/branding/login', 'evil.example:4180', 'POST'), 421);
  assert.equal(seen.brand.length, before, 'ninguno llegó al servicio de branding');
  assert.equal(await status('/api/branding/session', `localhost:${new URL(base).port}`), 200, 'loopback sí');
});

test('[SIMULADO] archivos de tema: CSP propia con sandbox, aunque el servicio no envíe ninguna', async () => {
  const r = await fetch(`${base}/api/themes/${U}/r3/logo-light.0123456789ab.svg`);
  assert.match(r.headers.get('content-security-policy') ?? '', /default-src 'none'.*sandbox/);
  assert.equal(r.headers.get('x-content-type-options'), 'nosniff');
});

test('[SIMULADO] UUID en mayúsculas es válido en la lista blanca (el cliente acepta ambos)', () => {
  assert.ok(ok('GET', `/v1/countries?status=all&region_id=${U.toUpperCase()}`));
});

test('[SIMULADO] sin servicio de branding configurado la sesión responde 503 y la pantalla usa el tema GI', async () => {
  const solo = createCountriesServer({ referenceUrl: 'http://127.0.0.1:9', brandingUrl: undefined });
  const url = await listen(solo);
  try {
    const r = await fetch(`${url}/api/branding/session`);
    assert.equal(r.status, 503);
    assert.deepEqual(await r.json(), { backend: 'none', error: 'branding service not configured' });
    assert.equal((await fetch(`${url}/v1/countries?status=all`)).status, 502, 'Reference caída: 502, sin datos');
  } finally { solo.close(); }
});
