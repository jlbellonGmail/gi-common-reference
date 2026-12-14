#!/usr/bin/env node
// Server of the Countries screen (RF-12): static files with a strict CSP, a read-only allowlist proxy to the
// GI-COMMON-REFERENCE API, and a narrow proxy to the GI branding service (session and published themes only).
//   node scripts/serve.mjs [--port 4180]
// GI_REFERENCE_URL  Reference API (default http://127.0.0.1:55480, the local service of its runbook).
// GI_BRANDING_URL   branding service of the GI Design System (e.g. http://127.0.0.1:4173); unset = GI theme only.
import { createServer, request as httpRequest } from 'node:http';
import { request as httpsRequest } from 'node:https';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { extname, join, normalize, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const web = join(fileURLToPath(new URL('.', import.meta.url)), '..');
const dist = join(web, 'dist');
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.json': 'application/json', '.woff2': 'font/woff2', '.txt': 'text/plain; charset=utf-8' };
const THEME_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox";
const CSP = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'";
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Reference routes this screen uses, each with the query parameters its contract defines and a value check. */
export const REFERENCE_ROUTES = [
  { path: /^\/v1\/countries$/, params: { status: /^(active|inactive|all)$/, region_id: UUID, subregion_id: UUID, locale_id: UUID } },
  { path: /^\/v1\/regions$/, params: { status: /^(active|inactive)$/, locale_id: UUID } },
  { path: /^\/v1\/subregions$/, params: { region_id: UUID, status: /^(active|inactive)$/, locale_id: UUID } },
  { path: /^\/v1\/locales\/by-code\/[a-z]{2,3}$/, params: {} },
];
/** Branding routes: session and published themes; nothing that edits a brand. */
export const BRANDING_ROUTES = [
  { method: 'GET', path: /^\/api\/branding\/session$/ },
  { method: 'POST', path: /^\/api\/branding\/(login|logout|session)$/ },
  { method: 'GET', path: /^\/api\/themes\/[a-z0-9-]{1,63}\/active$/ },
  { method: 'GET', path: /^\/api\/themes\/[a-z0-9-]{1,63}\/r\d{1,9}\/[a-z0-9][a-z0-9.-]{0,127}\.(css|json|svg|png)$/ },
];

export function allowedReference(method, url) {
  if (method !== 'GET') return false;
  const route = REFERENCE_ROUTES.find((r) => r.path.test(url.pathname));
  if (!route) return false;
  for (const [k, v] of url.searchParams) if (!Object.hasOwn(route.params, k) || !route.params[k].test(v) || url.searchParams.getAll(k).length > 1) return false;
  return true;
}
export const allowedBranding = (method, url) => url.search === '' && BRANDING_ROUTES.some((r) => r.method === method && r.path.test(url.pathname));

function send(res, status, body, headers = {}) {
  const buf = Buffer.from(typeof body === 'string' ? body : JSON.stringify(body));
  res.writeHead(status, { 'content-type': 'application/json', 'content-length': buf.length, 'cache-control': 'no-store', 'x-content-type-options': 'nosniff', ...headers });
  res.end(buf);
}

function readBody(req, limit = 16_384) {
  return new Promise((ok, fail) => {
    const chunks = [];
    let size = 0;
    req.on('data', (c) => { size += c.length; if (size > limit) { fail(Object.assign(new Error('too large'), { status: 413 })); req.destroy(); } else chunks.push(c); });
    req.on('end', () => ok(Buffer.concat(chunks)));
    req.on('error', fail);
  });
}

/** Forwards to an upstream; only the headers that matter cross (cookies for branding, never the other way round). */
function forward(upstream, req, res, path, body, { cookies }) {
  const u = new URL(path, upstream);
  const headers = { accept: req.headers.accept ?? 'application/json', ...(body?.length ? { 'content-type': 'application/json', 'content-length': body.length } : {}), ...(cookies && req.headers.cookie ? { cookie: req.headers.cookie } : {}) };
  const r = (u.protocol === 'https:' ? httpsRequest : httpRequest)(u, { method: req.method, headers, timeout: 15_000 }, (up) => {
    const out = { 'content-type': up.headers['content-type'] ?? 'application/octet-stream', 'cache-control': up.headers['cache-control'] ?? 'no-store', 'x-content-type-options': 'nosniff' };
    if (up.headers['content-security-policy']) out['content-security-policy'] = up.headers['content-security-policy'];
    // Theme files (CSS, JSON, SVG and PNG logos) never run as a document of this origin, whatever the upstream sends:
    // a second policy only narrows the first one.
    if (path.startsWith('/api/themes/')) out['content-security-policy'] = [out['content-security-policy'], THEME_CSP].filter(Boolean);
    if (cookies && up.headers['set-cookie']) out['set-cookie'] = up.headers['set-cookie'];
    const chunks = [];
    up.on('data', (c) => chunks.push(c));
    up.on('end', () => { if (up.complete) { const b = Buffer.concat(chunks); res.writeHead(up.statusCode ?? 502, { ...out, 'content-length': b.length }); res.end(b); } });
    // An upstream that drops the connection mid-body: 502, never a truncated body nor a hanging request.
    const fail = () => { if (!res.headersSent) send(res, 502, { error: 'upstream unavailable' }); };
    up.on('aborted', fail);
    up.on('error', fail);
  });
  r.on('timeout', () => r.destroy(new Error('timeout')));
  r.on('error', () => { if (!res.headersSent) send(res, 502, { error: 'upstream unavailable' }); });
  r.end(body);
}

function serveStatic(res, pathname, dist) {
  if (!pathname.startsWith('/countries/')) return false;
  let rel;
  try { rel = decodeURIComponent(pathname.slice('/countries/'.length)); } catch { return false; }
  let file = normalize(join(dist, rel));
  if (!file.startsWith(dist + sep) && file !== dist) return false;
  if (existsSync(file) && statSync(file).isDirectory()) file = join(file, 'index.html');
  if (!existsSync(file)) return false;
  const body = readFileSync(file);
  res.writeHead(200, { 'content-type': TYPES[extname(file)] ?? 'application/octet-stream', 'content-length': body.length, 'cache-control': extname(file) === '.html' ? 'no-cache' : 'public, max-age=300', 'content-security-policy': CSP, 'x-content-type-options': 'nosniff', 'referrer-policy': 'no-referrer' });
  res.end(body);
  return true;
}

/**
 * A POST to the branding service only from this screen itself: a cross-site page could otherwise sign a visitor in
 * or out (login CSRF), because the forwarded request always looks like JSON upstream. The browser tells the origin
 * (Origin, Sec-Fetch-Site); the body must already be JSON.
 */
/** This server listens on loopback only; a Host that is not loopback is a DNS-rebinding attempt. */
export const loopbackHost = (host) => /^(127\.0\.0\.1|localhost|\[::1\])(:\d{1,5})?$/i.test(host ?? '');

export function sameOriginJson(req) {
  if (!loopbackHost(req.headers.host)) return false;
  const site = req.headers['sec-fetch-site'];
  if (site !== undefined && site !== 'same-origin' && site !== 'none') return false;
  const origin = req.headers.origin;
  if (origin !== undefined && origin !== `http://${req.headers.host}`) return false;
  return /^application\/json(;|$)/i.test(req.headers['content-type'] ?? '');
}

export function createCountriesServer({ referenceUrl = process.env.GI_REFERENCE_URL ?? 'http://127.0.0.1:55480', brandingUrl = process.env.GI_BRANDING_URL, distDir = dist } = {}) {
  return createServer(async (req, res) => {
    try {
      const url = new URL(req.url ?? '/', 'http://localhost');
      if (url.pathname === '/' || url.pathname === '/countries') { res.writeHead(302, { location: '/countries/' }); return res.end(); }
      if (url.pathname.startsWith('/v1/')) {
        if (!allowedReference(req.method, url)) return send(res, req.method === 'GET' ? 404 : 405, { error: 'not available through this screen' });
        return forward(referenceUrl, req, res, url.pathname + url.search, undefined, { cookies: false });
      }
      if (url.pathname.startsWith('/api/')) {
        if (!allowedBranding(req.method, url)) return send(res, 404, { error: 'not available through this screen' });
        if (!loopbackHost(req.headers.host)) return send(res, 421, { error: 'unexpected host' });
        // Without a branding service the screen uses the GI theme; the session endpoint says so.
        if (!brandingUrl) return send(res, 503, { backend: 'none', error: 'branding service not configured' });
        if (req.method === 'POST' && !sameOriginJson(req)) return send(res, 403, { error: 'cross-site or non-JSON request refused' });
        const body = req.method === 'POST' ? await readBody(req) : undefined;
        return forward(brandingUrl, req, res, url.pathname, body, { cookies: true });
      }
      if (req.method === 'GET' && serveStatic(res, url.pathname, distDir)) return;
      send(res, 404, 'not found', { 'content-type': 'text/plain; charset=utf-8' });
    } catch (e) {
      if (!res.headersSent) send(res, e?.status === 413 ? 413 : 500, { error: e?.status === 413 ? 'too large' : 'error' });
    }
  });
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const i = process.argv.indexOf('--port');
  const port = Number(i > 0 ? process.argv[i + 1] : process.env.PORT ?? 4180);
  if (!existsSync(join(dist, 'index.html'))) { console.error('build first: npm run build'); process.exit(1); }
  const server = createCountriesServer();
  server.keepAliveTimeout = 120_000;
  server.headersTimeout = 125_000;
  server.listen(port, '127.0.0.1', () => console.log(`Países: http://127.0.0.1:${port}/countries/  (Reference ${process.env.GI_REFERENCE_URL ?? 'http://127.0.0.1:55480'}, branding ${process.env.GI_BRANDING_URL ?? 'sin configurar: tema GI'})`));
}
