// [REAL] Acceptance CA-1..CA-3 against the real GI-COMMON-REFERENCE API (incorporated catalog release) and the real
// GI branding service with its two test tenants (fictitious data of DESIGN-03 E3). Nothing here is simulated.
//   GI_E3_USERS  path of the test-users.json written by the GI Design System (passwords never printed).
//   GI_BRANDING_URL  the branding service, used directly to publish and restore a revision (CA-3).
//   GI_EXPECT_COUNTRIES  countries of the incorporated release with status=all (default 249, PREP v1.0.0).
import { readFileSync } from 'node:fs';
import { expect, request, test, type APIRequestContext, type Page } from '@playwright/test';

interface User { key: string; email: string; password: string; tenant: 'a' | 'b' | null }
const file = process.env.GI_E3_USERS;
const brandingUrl = process.env.GI_BRANDING_URL;
// Missing configuration fails: an acceptance run that executes nothing must not end green.
if (!file || !brandingUrl) throw new Error('[REAL] GI_E3_USERS y GI_BRANDING_URL son obligatorios para la aceptación real');
const secrets = file ? (JSON.parse(readFileSync(file, 'utf8')) as { users: User[]; tenants: Record<'a' | 'b', { id: string; name: string }> }) : undefined;
const user = (key: string) => secrets!.users.find((u) => u.key === key)!;
const tenant = (t: 'a' | 'b') => secrets!.tenants[t];
const EXPECTED = Number(process.env.GI_EXPECT_COUNTRIES ?? 249);

const ready = (page: Page) => expect(page.locator('#countries')).toHaveAttribute('aria-busy', 'false');
async function signIn(page: Page, key: string) {
  const u = user(key);
  await page.getByLabel('Correo', { exact: true }).fill(u.email);
  await page.getByLabel('Contraseña').fill(u.password);
  await page.getByRole('button', { name: 'Iniciar sesión' }).click();
  await expect(page.locator('#account-email')).toContainText(u.email);
}
/** Active revision of the session's tenant, read from the branding service through the screen's own proxy. */
async function activeRevision(page: Page, tenantId: string) {
  const r = await page.request.get(`/api/themes/${tenantId}/active`);
  expect(r.status()).toBe(200);
  return ((await r.json()) as { brandRevision: number }).brandRevision;
}
async function adminApi(key: string): Promise<APIRequestContext> {
  const api = await request.newContext({ baseURL: brandingUrl });
  const u = user(key);
  expect((await api.post('/api/branding/login', { data: { email: u.email, password: u.password } })).status()).toBe(200);
  return api;
}

test('[REAL] CA-1: catálogo real completo, sin sesión, con nombres en es y en', async ({ page }) => {
  await page.goto('/countries/?status=all');
  await ready(page);
  const fmt = new Intl.NumberFormat('es-AR').format(EXPECTED);
  await expect(page.locator('#result-count')).toHaveText(`${fmt} de ${fmt} países`);
  await expect(page.locator('#snapshot')).toHaveText(/^Versión del catálogo: \d+$/);
  await expect(page.locator('#countries-body tr')).toHaveCount(EXPECTED);
  const ar = page.locator('#countries-body tr', { has: page.locator('td', { hasText: /^ARG$/ }) });
  await expect(ar.locator('th')).toHaveText('Argentina');
  await expect(ar.locator('td').nth(1)).toHaveText('AR');
  await expect(page.locator('#brand-status')).toHaveText('Sin sesión: se usa el tema GI. Iniciá sesión para ver la marca de tu tenant.');
  await page.getByLabel('Idioma').selectOption('en');
  await ready(page);
  await expect(page.locator('#countries-body tr', { has: page.locator('td', { hasText: /^ARG$/ }) }).locator('th')).toHaveText('Argentina');
  await expect(page.locator('#countries-body tr', { has: page.locator('td', { hasText: /^DEU$/ }) }).locator('th')).toHaveText('Germany');
});

test('[REAL] CA-2: región y subregión filtran en la API; cada fila las respeta; búsqueda local sobre el resultado', async ({ page }) => {
  const sent: URL[] = [];
  page.on('request', (r) => { const u = new URL(r.url()); if (u.pathname === '/v1/countries') sent.push(u); });
  await page.goto('/countries/?status=all');
  await ready(page);
  await page.getByLabel('Región', { exact: true }).selectOption({ label: 'Américas' });
  await ready(page);
  // UN M49 in the real catalog: Americas = «América septentrional» + «América Latina y el Caribe».
  await page.getByLabel('Subregión').selectOption({ label: 'América Latina y el Caribe' });
  await ready(page);
  const last = sent.at(-1)!;
  expect(last.searchParams.get('region_id')).toBe(await page.getByLabel('Región', { exact: true }).inputValue());
  expect(last.searchParams.get('subregion_id')).toBe(await page.getByLabel('Subregión').inputValue());
  const api = (await (await page.request.get(last.pathname + last.search)).json()) as { data: unknown[] };
  expect(api.data.length).toBeGreaterThan(0);
  const n = new Intl.NumberFormat('es-AR').format(api.data.length);
  await expect(page.locator('#result-count')).toHaveText(`${n} de ${n} países`);
  expect(new Set(await page.locator('#countries-body td[data-column=region]').allTextContents())).toEqual(new Set(['Américas']));
  expect(new Set(await page.locator('#countries-body td[data-column=subregion]').allTextContents())).toEqual(new Set(['América Latina y el Caribe']));
  await page.getByLabel('Buscar').fill('peru');
  await expect(page.locator('#countries-body th[scope=row]')).toHaveText(['Perú']);
  await page.getByLabel('Buscar').fill('+598');
  await expect(page.locator('#countries-body th[scope=row]')).toHaveText(['Uruguay']);
});

test('[REAL] CA-3: la pantalla refleja la revisión publicada del tenant, una nueva publicación y su restauración', async ({ page, browser }) => {
  const B = tenant('b');
  await page.goto('/countries/');
  await ready(page);
  await signIn(page, 'admin.b');
  const before = await activeRevision(page, B.id);
  await expect(page.locator('#app')).toHaveAttribute('data-gi-brand-revision', String(before));
  await expect(page.locator('#app')).toHaveAttribute('data-gi-theme', B.id);
  await expect(page.locator('#brand-status')).toHaveText(`Marca de ${B.name}, revisión publicada ${before}.`);
  const countBefore = await page.locator('#result-count').textContent();

  // Publish a new revision of B through the branding service (as B's brand administrator).
  const api = await adminApi('admin.b');
  let publishedRevision: number | undefined;
  let restored = false;
  try {
    const session = (await (await api.get('/api/branding/session')).json()) as { tokenVersion: string };
    const spec = { schemaVersion: 1, tenantId: B.id, revision: 1, baseTokenVersion: session.tokenVersion, brand: { seedSrgb: '#0d7a72', radiusPreset: 'rounded', fontPreset: 'gi', displayName: B.name }, defaults: { scheme: 'light', contrast: 'standard', density: 'comfortable' } };
    const draft = await api.post('/api/branding/drafts', { data: { spec } });
    expect(draft.status(), await draft.text()).toBe(200);
    const { draftId } = (await draft.json()) as { draftId: string };
    const published = await api.post(`/api/branding/drafts/${draftId}/publish`, { data: { expectedActive: before } });
    expect(published.status(), await published.text()).toBe(200);
    const { revision } = (await published.json()) as { revision: number };
    publishedRevision = revision;
    expect(revision).toBeGreaterThan(before);

    await page.reload();
    await ready(page);
    await expect(page.locator('#app')).toHaveAttribute('data-gi-brand-revision', String(revision));
    await expect(page.locator('#brand-status')).toHaveText(`Marca de ${B.name}, revisión publicada ${revision}.`);
    await expect(page.locator('#result-count')).toHaveText(countBefore!);

    // Tenant isolation: A's viewer, in another browser context, keeps A's brand and cannot read B's.
    const other = await browser.newPage();
    try {
      await other.goto(page.url());
      await ready(other);
      await signIn(other, 'viewer.a');
      const A = tenant('a');
      await expect(other.locator('#app')).toHaveAttribute('data-gi-theme', A.id);
      await expect(other.locator('#app')).toHaveAttribute('data-gi-brand-revision', String(await activeRevision(other, A.id)));
      expect((await other.request.get(`/api/themes/${B.id}/active`)).status()).toBe(403);
      await expect(other.locator('#result-count')).toHaveText(countBefore!);
    } finally { await other.close(); }

    // Restore the previous revision (pointer rollback); the screen follows.
    const rollback = await api.post('/api/branding/rollback', { data: { toRevision: before, expectedActive: revision } });
    expect(rollback.status(), await rollback.text()).toBe(200);
    restored = true;
    await page.reload();
    await ready(page);
    await expect(page.locator('#app')).toHaveAttribute('data-gi-brand-revision', String(before));
    await expect(page.locator('#brand-status')).toHaveText(`Marca de ${B.name}, revisión publicada ${before}.`);
  } finally {
    // A failed assertion must not leave the test revision published: restore the previous one.
    if (publishedRevision !== undefined && !restored) await api.post('/api/branding/rollback', { data: { toRevision: before, expectedActive: publishedRevision } }).catch(() => undefined);
    await api.dispose();
  }
});

test('[REAL] usuario sin membresía: tema GI y catálogo igual', async ({ page }) => {
  await page.goto('/countries/');
  await ready(page);
  const count = await page.locator('#result-count').textContent();
  await signIn(page, 'outsider');
  await expect(page.locator('#brand-status')).toHaveText('Tu usuario no pertenece a ningún tenant: se usa el tema GI.');
  await expect(page.locator('#app')).toHaveAttribute('data-gi-brand-revision', '');
  await expect(page.locator('#result-count')).toHaveText(count!);
});
