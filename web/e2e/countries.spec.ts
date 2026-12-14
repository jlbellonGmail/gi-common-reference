// [SIMULADO] The built Countries screen with SIMULATED Reference and branding responses (fixtures below, not the
// catalog). Proves behavior, parameters sent, states, keyboard and accessibility in Chromium, Firefox and WebKit.
import AxeBuilder from '@axe-core/playwright';
import axe from 'axe-core';
import { expect, test, type Page, type Route } from '@playwright/test';

const ES = '7d74e7f4-4dd7-4a85-a540-09d2393b9a91';
const EN = '0f6e4c1a-0000-4000-8000-0000000000e1';
const AMERICAS = '00000000-0000-4000-8000-0000000000a1';
const EUROPE = '00000000-0000-4000-8000-0000000000e1';
const SOUTH = '00000000-0000-4000-8000-0000000000b1';
const SOUTH_EU = '00000000-0000-4000-8000-0000000000b2';
const RETIRED = '00000000-0000-4000-8000-0000000000c1';
const RETIRED_SUB = '00000000-0000-4000-8000-0000000000c2';
const TENANT = '0e300000-0000-4000-8000-0000000000ff';
const names: Record<string, Record<string, [string | null, string | null]>> = {
  [ES]: { AR: ['Argentina', 'República Argentina'], PE: ['Perú', 'República del Perú'], ES: ['España', 'Reino de España'], XK: [null, null], YU: ['Yugoslavia', null] },
  [EN]: { AR: ['Argentina', 'Argentine Republic'], PE: ['Peru', 'Republic of Peru'], ES: ['Spain', 'Kingdom of Spain'], XK: [null, null], YU: ['Yugoslavia', null] },
};
const base = [
  { alpha2: 'AR', alpha3: 'ARG', numeric_code: '032', calling_code: '54', region_id: AMERICAS, subregion_id: SOUTH, status: 'active' },
  { alpha2: 'PE', alpha3: 'PER', numeric_code: '604', calling_code: '51', region_id: AMERICAS, subregion_id: SOUTH, status: 'active' },
  { alpha2: 'ES', alpha3: 'ESP', numeric_code: '724', calling_code: '34', region_id: EUROPE, subregion_id: SOUTH_EU, status: 'active' },
  { alpha2: 'XK', alpha3: 'XKX', numeric_code: '000', calling_code: null, region_id: EUROPE, subregion_id: null, status: 'active' },
  { alpha2: 'YU', alpha3: 'YUG', numeric_code: '891', calling_code: null, region_id: RETIRED, subregion_id: null, status: 'inactive' },
] as const;
const country = (c: (typeof base)[number], locale?: string) => ({
  country_id: `00000000-0000-4000-8000-${c.numeric_code.padStart(12, '0')}`, ...c, replacement_country_ids: [],
  name: locale ? names[locale]![c.alpha2]![0] : null, official_name: locale ? names[locale]![c.alpha2]![1] : null,
});

interface Sim { requests: URL[]; failCountries: number; snapshot: number | null; incomplete: boolean; branding: 'none' | 'supabase'; signedIn: boolean; regionsDelayMs: number; logoutFails: boolean }
async function simulate(page: Page, opts: Partial<Sim> = {}): Promise<Sim> {
  const sim: Sim = { requests: [], failCountries: 0, snapshot: 3, incomplete: false, branding: 'none', signedIn: false, regionsDelayMs: 0, logoutFails: false, ...opts };
  const json = (route: Route, body: unknown, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });
  await page.route('**/v1/**', async (route) => {
    const url = new URL(route.request().url());
    sim.requests.push(url);
    if (url.pathname === '/v1/regions' && sim.regionsDelayMs) await new Promise((r) => setTimeout(r, sim.regionsDelayMs));
    const p = url.searchParams;
    const lid = p.get('locale_id') ?? undefined;
    if (url.pathname === '/v1/locales/by-code/es') return json(route, { snapshot_version: 2, data: { locale_id: ES, code: 'es', status: 'active', iana_deprecated: false, replacement_locale_id: null } });
    if (url.pathname === '/v1/locales/by-code/en') return json(route, { snapshot_version: 2, data: { locale_id: EN, code: 'en', status: 'active', iana_deprecated: false, replacement_locale_id: null } });
    if (url.pathname === '/v1/regions' && p.get('status') === 'inactive') return json(route, { snapshot_version: 1, data: [
      { region_id: RETIRED, code: null, status: 'inactive', replacement_region_id: null, name: lid ? 'Región retirada (simulada)' : null },
    ] });
    // An inactive subregion of an active region: it names nothing here, and must never be offered as a filter.
    if (url.pathname === '/v1/subregions' && p.get('status') === 'inactive') return json(route, { snapshot_version: 1, data: [
      { subregion_id: RETIRED_SUB, region_id: AMERICAS, code: null, status: 'inactive', replacement_subregion_id: null, name: lid ? 'Subregión retirada (simulada)' : null },
    ] });
    if (url.pathname === '/v1/regions') return json(route, { snapshot_version: 1, data: [
      { region_id: AMERICAS, code: '019', status: 'active', replacement_region_id: null, name: lid === EN ? 'Americas' : lid ? 'Américas' : null },
      { region_id: EUROPE, code: '150', status: 'active', replacement_region_id: null, name: lid === EN ? 'Europe' : lid ? 'Europa' : null },
    ] });
    if (url.pathname === '/v1/subregions') return json(route, { snapshot_version: 1, data: [
      { subregion_id: SOUTH, region_id: AMERICAS, code: '005', status: 'active', replacement_subregion_id: null, name: lid ? 'América del Sur' : null },
      { subregion_id: SOUTH_EU, region_id: EUROPE, code: '039', status: 'active', replacement_subregion_id: null, name: lid ? 'Europa meridional' : null },
    ] });
    if (url.pathname === '/v1/countries') {
      if (sim.failCountries > 0) { sim.failCountries--; return json(route, { detail: 'unavailable' }, 503); }
      // One row without alpha3: the whole response must be rejected, not shown partially.
      if (sim.incomplete) return json(route, { snapshot_version: 3, data: [country(base[0], lid), { ...country(base[1], lid), alpha3: undefined }] });
      const status = p.get('status') ?? 'active';
      const rows = base.filter((c) => (status === 'all' || c.status === status) && (!p.get('region_id') || c.region_id === p.get('region_id')) && (!p.get('subregion_id') || c.subregion_id === p.get('subregion_id')));
      return json(route, { snapshot_version: sim.snapshot, data: sim.snapshot === null ? [] : rows.map((c) => country(c, lid)) });
    }
    return json(route, { detail: 'not simulated' }, 404);
  });
  // Branding: none (GI theme, and the screen says why) or a SIMULATED Supabase session with one membership whose
  // tenant has no published brand (the real brand path is the [REAL] acceptance).
  await page.route('**/api/**', (route) => {
    const path = new URL(route.request().url()).pathname;
    if (sim.branding === 'none') return json(route, { backend: 'none', error: 'branding service not configured' }, 503);
    if (path === '/api/branding/login') { sim.signedIn = true; return json(route, { ok: true }); }
    // The branding service could not end the session in Auth: 502, the session stays (its cookie is kept).
    if (path === '/api/branding/logout') { if (sim.logoutFails) return json(route, { error: 'auth logout failed' }, 502); sim.signedIn = false; return json(route, { ok: true }); }
    if (path === '/api/branding/session') return sim.signedIn
      ? json(route, { backend: 'supabase', email: 'persona@ejemplo.example', tenantId: TENANT, memberships: [{ tenantId: TENANT, role: 'viewer', name: 'Tenant simulado' }] })
      : json(route, { backend: 'supabase', error: 'no session' }, 401);
    if (path === `/api/themes/${TENANT}/active`) return json(route, { error: 'no active revision' }, 404);
    return json(route, { error: 'not simulated' }, 404);
  });
  return sim;
}
const axeTags = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'];
// axe judges a settled page. The catalog loads in parallel with the theme engine (main.ts) and the components have
// 150 ms colour transitions. WebKit in CI measured #retry at #eeacb4 behind white text: GI Crimson (#c8102e) at alpha
// 0.29 over the alert's background (#fdeceb), the same alpha on all three channels: most likely the button caught in
// the transition from transparent (no theme yet) to Crimson, before WebKit reported it (inferred, not measured).
// Settled means: the theme applied (#app[data-gi-brand-revision], set by brand.ts on every path), fonts loaded, two
// frames rendered with the pointer in the top-left corner, away from the controls (no hover transition starts under it), and no animation running or
// pending.
// A wait for a state, not a retry.
const themed = async (page: Page) => {
  await expect(page.locator('#app[data-gi-brand-revision]')).toHaveCount(1);
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  await page.mouse.move(0, 0);
  await page.evaluate(() => new Promise<void>((done) => requestAnimationFrame(() => requestAnimationFrame(() => done()))));
  await expect.poll(() => page.evaluate(() => document.getAnimations().filter((a) => a.playState === 'running' || a.pending).length)).toBe(0);
};
// `disabled`: run every rule of the WCAG 2.2 AA tags except these, named one by one (see FIREFOX_AXE_CRASH_RULES).
const noViolations = async (page: Page, disabled: string[] = []) => {
  await themed(page);
  const builder = new AxeBuilder({ page });
  if (disabled.length) builder.withRules(axe.getRules(axeTags).map((r) => r.ruleId).filter((id) => !disabled.includes(id)));
  else builder.withTags(axeTags);
  // Each node with its target and axe's summary (colours and ratio for color-contrast), so a failure in CI says why.
  const found = (await builder.analyze()).violations.flatMap((v) => v.nodes.map((n) => `${v.id}: ${n.target.join(' ')} — ${(n.failureSummary ?? '').replace(/\s+/g, ' ')}`));
  expect(found).toEqual([]);
};
const ready = (page: Page) => expect(page.locator('#countries')).toHaveAttribute('aria-busy', 'false');
const rowNames = (page: Page) => page.locator('#countries-body th[scope=row]').allTextContents();

test('[SIMULADO] tabla accesible de solo consulta con datos del contrato, orden por nombre y sin axe-violations', async ({ page }) => {
  const sim = await simulate(page);
  await page.goto('/countries/');
  await ready(page);
  await expect(page.locator('#result-count')).toHaveText('4 de 4 países');
  await expect(page.locator('#snapshot')).toHaveText('Versión del catálogo: 3');
  expect(await rowNames(page)).toEqual(['Argentina', 'España', 'Perú', 'Sin traducción']);
  await expect(page.locator('#countries thead th')).toHaveText(['Nombre', 'Nombre oficial', 'Alfa-2', 'Alfa-3', 'Numérico', 'Código de llamada', 'Región', 'Subregión', 'Estado']);
  const ar = page.locator('#countries-body tr', { hasText: 'Argentina' });
  await expect(ar.locator('td')).toHaveText(['República Argentina', 'AR', 'ARG', '032', '+54', 'Américas', 'América del Sur', 'Activo']);
  await expect(page.locator('#countries-body tr', { hasText: 'XKX' }).locator('td')).toHaveText(['Sin traducción', 'XK', 'XKX', '000', 'Sin código', 'Europa', 'Sin subregión', 'Activo']);
  await expect(page.locator('#brand-status')).toHaveText('Servicio de marca no disponible: se usa el tema GI.');
  await expect(page.locator('#app')).toHaveAttribute('data-gi-brand-revision', '');
  await expect(page.locator('#table-region')).toHaveAttribute('tabindex', '0');
  const countries = sim.requests.find((u) => u.pathname === '/v1/countries')!;
  expect(Object.fromEntries(countries.searchParams)).toEqual({ status: 'active', locale_id: ES });
  expect(sim.requests.every((u) => !u.searchParams.has('tenant_id')), 'el catálogo global nunca recibe tenant').toBe(true);
  await noViolations(page);
});

test('[SIMULADO] búsqueda local sin acentos y por códigos; filtros envían solo parámetros del contrato', async ({ page }) => {
  const sim = await simulate(page);
  await page.goto('/countries/');
  await ready(page);
  await page.getByLabel('Buscar').fill('PERU');
  await expect(page.locator('#result-count')).toHaveText('1 de 4 países');
  expect(await rowNames(page)).toEqual(['Perú']);
  await page.getByLabel('Buscar').fill('+34');
  expect(await rowNames(page)).toEqual(['España']);
  await page.getByLabel('Buscar').fill('zzz');
  await expect(page.locator('#empty')).toHaveText('No hay países que coincidan con los filtros.');
  await expect(page.locator('#table-region')).toBeHidden();
  await page.getByLabel('Buscar').fill('');

  await page.getByLabel('Estado').selectOption('all');
  await ready(page);
  await expect(page.locator('#result-count')).toHaveText('5 de 5 países');
  const yu = page.locator('#countries-body tr', { hasText: 'YUG' }).locator('td');
  await expect(yu.last()).toHaveText('Inactivo');
  // An inactive region still names its countries, but is not offered as a filter.
  await expect(yu.nth(5)).toHaveText('Región retirada (simulada)');
  await expect(page.getByLabel('Región', { exact: true }).locator('option')).toHaveText(['Todas', 'Américas', 'Europa']);
  await page.getByLabel('Región', { exact: true }).selectOption({ label: 'Américas' });
  await ready(page);
  await expect(page.locator('#result-count')).toHaveText('2 de 2 países');
  // Only active subregions, also after a region change (the inactive one of Américas is not offered).
  await expect(page.getByLabel('Subregión').locator('option')).toHaveText(['Todas', 'América del Sur']);
  await page.getByLabel('Subregión').selectOption({ label: 'América del Sur' });
  await ready(page);
  const last = sim.requests.filter((u) => u.pathname === '/v1/countries').at(-1)!;
  expect(Object.fromEntries(last.searchParams)).toEqual({ status: 'all', region_id: AMERICAS, subregion_id: SOUTH, locale_id: ES });
  expect(new URL(page.url()).searchParams.get('region')).toBe(AMERICAS);

  // The filters live in the address: a reload restores the same view.
  await page.reload();
  await ready(page);
  await expect(page.getByLabel('Estado')).toHaveValue('all');
  await expect(page.getByLabel('Región', { exact: true })).toHaveValue(AMERICAS);
  await expect(page.locator('#result-count')).toHaveText('2 de 2 países');
  await page.getByRole('button', { name: 'Limpiar filtros' }).click();
  await ready(page);
  await expect(page.locator('#result-count')).toHaveText('4 de 4 países');
});

test('[SIMULADO] idioma: textos, nombres y locale_id cambian juntos; sin traducción se indica', async ({ page }) => {
  const sim = await simulate(page);
  await page.goto('/countries/');
  await ready(page);
  await page.getByLabel('Idioma').selectOption('en');
  await expect(page.locator('h1')).toHaveText('Countries');
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await expect(page.locator('#result-count')).toHaveText('4 of 4 countries');
  expect(await rowNames(page)).toEqual(['Argentina', 'Peru', 'Spain', 'No translation']);
  expect(sim.requests.filter((u) => u.pathname === '/v1/countries').at(-1)!.searchParams.get('locale_id')).toBe(EN);
});

test('[SIMULADO] error del servicio: sin datos parciales, alerta y reintento', async ({ page }) => {
  await simulate(page, { failCountries: 1 });
  await page.goto('/countries/');
  await expect(page.getByRole('alert').filter({ hasText: 'No se pudo consultar el catálogo' })).toBeVisible();
  await expect(page.locator('#error-body')).toContainText('No se muestran datos parciales');
  await expect(page.locator('#countries-body tr')).toHaveCount(0);
  await expect(page.locator('#table-region')).toBeHidden();
  await page.getByRole('button', { name: 'Reintentar' }).click();
  await ready(page);
  await expect(page.locator('#error')).toBeHidden();
  await expect(page.locator('#result-count')).toHaveText('4 de 4 países');
  await expect(page.locator('#table-region')).toBeFocused();
});

// Firefox 1572 (Playwright build) crashes its content process ("Page crashed") while axe evaluates the error and
// signed-in states: reproduced on Windows and in CI Linux. Each of six axe rules alone crashes it (bisected rule by
// rule, 13/12/2026); they pass on the same markup in Chromium and WebKit. Signed in, Firefox runs every other WCAG 2.2
// AA rule, selected by name. In the error state it still crashes reproducibly with those six left out (while the same
// rules on a fresh page of the same state do not): there only the axe run is skipped in Firefox, declared in spec CA-4.
// No retries anywhere.
const FIREFOX_AXE_CRASH_RULES = ['aria-allowed-attr', 'aria-conditional-attr', 'aria-prohibited-attr', 'label-content-name-mismatch', 'nested-interactive', 'target-size'];
const axeRulesFor = (browserName: string) => (browserName === 'firefox' ? FIREFOX_AXE_CRASH_RULES : []);
test('[SIMULADO] estado de error: axe WCAG 2.2 AA sin violaciones', async ({ page, browserName }) => {
  test.skip(browserName === 'firefox', 'Firefox 1572 cierra el proceso de la página al ejecutar axe en el estado de error (ver comentario y CA-4)');
  await simulate(page, { failCountries: 1 });
  await page.goto('/countries/');
  await expect(page.locator('#error')).toBeVisible();
  await noViolations(page);
});

test('[SIMULADO] respuesta que no cumple el contrato: se rechaza entera, sin filas', async ({ page }) => {
  await simulate(page, { incomplete: true });
  await page.goto('/countries/');
  await expect(page.locator('#error-body')).toContainText('contract');
  await expect(page.locator('#countries-body tr')).toHaveCount(0);
  await expect(page.locator('#result-count')).toHaveText('');
});

test('[SIMULADO] modo oscuro: axe WCAG 2.2 AA sin violaciones', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' });
  await simulate(page);
  await page.goto('/countries/');
  await ready(page);
  await expect(page.locator('#app')).toHaveAttribute('data-gi-scheme', 'dark');
  await noViolations(page);
});

test('[SIMULADO] teclado: los controles y la región de la tabla se recorren en orden con Tab', async ({ page }) => {
  await simulate(page);
  await page.goto('/countries/');
  await ready(page);
  await page.getByLabel('Buscar').focus();
  const order: string[] = [];
  for (let k = 0; k < 7; k++) { await page.keyboard.press('Tab'); order.push(await page.evaluate(() => document.activeElement?.id ?? '')); }
  expect(order).toEqual(['status', 'region', 'subregion', 'locale', 'scheme', 'clear', 'table-region']);
});

test('[SIMULADO] catálogo sin snapshot incorporado: estado vacío explícito', async ({ page }) => {
  await simulate(page, { snapshot: null });
  await page.goto('/countries/');
  await ready(page);
  await expect(page.locator('#empty')).toHaveText('El catálogo todavía no tiene países incorporados.');
  await expect(page.locator('#snapshot')).toHaveText('Versión del catálogo: sin snapshot');
  await noViolations(page);
});

test('[SIMULADO] los filtros de la dirección valen solo para la primera carga', async ({ page }) => {
  const sim = await simulate(page);
  await page.goto(`/countries/?region=${AMERICAS}`);
  await ready(page);
  await expect(page.locator('#result-count')).toHaveText('2 de 2 países');
  await page.getByLabel('Región', { exact: true }).selectOption('');
  await ready(page);
  await page.getByLabel('Idioma').selectOption('en');
  await ready(page);
  await expect(page.getByLabel('Region', { exact: true })).toHaveValue('');
  expect(sim.requests.filter((u) => u.pathname === '/v1/countries').at(-1)!.searchParams.has('region_id')).toBe(false);
  await expect(page.locator('#result-count')).toHaveText('4 of 4 countries');
});

test('[SIMULADO] un filtro cambiado durante la primera carga no deja vacías las listas de región y subregión', async ({ page }) => {
  await simulate(page, { regionsDelayMs: 1500 });
  await page.goto('/countries/');
  // The first load is still waiting for the regions: this load aborts it.
  await page.getByLabel('Estado').selectOption('all');
  await ready(page);
  await expect(page.locator('#result-count')).toHaveText('5 de 5 países');
  await expect(page.getByLabel('Región', { exact: true }).locator('option')).toHaveText(['Todas', 'Américas', 'Europa']);
  await expect(page.getByLabel('Subregión').locator('option')).toHaveText(['Todas', 'América del Sur', 'Europa meridional']);
  await expect(page.locator('#countries-body tr', { hasText: 'Argentina' })).toContainText('Américas');
});

test('[SIMULADO] limpiar filtros conserva el tema elegido', async ({ page }) => {
  await simulate(page);
  await page.goto('/countries/');
  await ready(page);
  await page.getByLabel('Tema').selectOption('dark');
  await expect(page.locator('#app')).toHaveAttribute('data-gi-scheme', 'dark');
  await page.getByLabel('Estado').selectOption('all');
  await ready(page);
  await page.getByRole('button', { name: 'Limpiar filtros' }).click();
  await ready(page);
  await expect(page.getByLabel('Tema')).toHaveValue('dark');
  await expect(page.locator('#app')).toHaveAttribute('data-gi-scheme', 'dark');
  await expect(page.getByLabel('Estado')).toHaveValue('active');
});

test('[SIMULADO] formulario de inicio de sesión: axe WCAG 2.2 AA sin violaciones', async ({ page }) => {
  await simulate(page, { branding: 'supabase' });
  await page.goto('/countries/');
  await ready(page);
  await expect(page.locator('#login-form')).toBeVisible();
  await noViolations(page);
});

test('[SIMULADO] sesión: formulario accesible, foco tras iniciar sesión y tenant sin marca publicada', async ({ page, browserName }) => {
  await simulate(page, { branding: 'supabase' });
  await page.goto('/countries/');
  await ready(page);
  await expect(page.locator('#brand-status')).toHaveText('Sin sesión: se usa el tema GI. Iniciá sesión para ver la marca de tu tenant.');
  await expect(page.locator('#login-form')).toBeVisible();
  await page.getByLabel('Correo', { exact: true }).fill('persona@ejemplo.example');
  await page.getByLabel('Contraseña').fill('simulada');
  await page.getByRole('button', { name: 'Iniciar sesión' }).click();
  await expect(page.locator('#account-email')).toHaveText('Sesión de persona@ejemplo.example');
  // One membership: the tenant selector is disabled, so the focus goes to «Cerrar sesión», never to the page.
  await expect(page.getByRole('button', { name: 'Cerrar sesión' })).toBeFocused();
  await expect(page.locator('#brand-status')).toHaveText('El tenant no tiene una marca publicada: se usa el tema GI.');
  await noViolations(page, axeRulesFor(browserName));
});

test('[SIMULADO] sesión: un logout que el servicio no pudo cerrar se informa y la sesión sigue a la vista', async ({ page }) => {
  await simulate(page, { branding: 'supabase', signedIn: true, logoutFails: true });
  await page.goto('/countries/');
  await ready(page);
  await expect(page.locator('#account-email')).toHaveText('Sesión de persona@ejemplo.example');
  await page.getByRole('button', { name: 'Cerrar sesión' }).click();
  await expect(page.locator('#brand-status')).toHaveText('No se pudo cerrar la sesión: sigue abierta. Volvé a intentarlo.');
  await expect(page.getByRole('button', { name: 'Cerrar sesión' })).toBeVisible();
  await expect(page.locator('#account-email')).toHaveText('Sesión de persona@ejemplo.example');
  await expect(page.locator('#login-form')).toBeHidden();
});

test('[SIMULADO] reflow a 320 px: sin desplazamiento horizontal de la página; la tabla se desplaza en su región', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  await simulate(page);
  await page.goto('/countries/');
  await ready(page);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
  const region = await page.locator('#table-region').evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }));
  expect(region.scroll).toBeGreaterThan(region.client);
  await page.locator('#table-region').focus();
  await page.keyboard.press('ArrowRight');
  await expect.poll(() => page.locator('#table-region').evaluate((el) => el.scrollLeft)).toBeGreaterThan(0);
});
