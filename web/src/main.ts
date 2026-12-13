// Countries screen of GI-COMMON-REFERENCE (spec 008). Composition only: the data source (countries/source.ts),
// stable columns (countries/columns.ts), local search (countries/search.ts), the provisional table renderer
// (countries/table.ts) and the tenant brand (brand.ts) are separate so GI DataGrid can replace the renderer alone.
import { COLUMNS, type Lookups } from './countries/columns.ts';
import type { Country, Region, StatusFilter, Subregion } from './countries/contract.ts';
import { searchCountries, sortByName } from './countries/search.ts';
import { httpCountriesSource, SourceError, type CountriesQuery } from './countries/source.ts';
import { renderCountriesTable } from './countries/table.ts';
import { chooseTenant, createBrand, readSession, signIn, signOut, type BrandController, type BrandState, type Session } from './brand.ts';
import { intlLocale, isLocale, t, type Key, type Locale } from './i18n.ts';

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const source = httpCountriesSource();
const url = new URL(location.href);

let locale: Locale = isLocale(url.searchParams.get('locale')) ? (url.searchParams.get('locale') as Locale) : 'es';
const tr = (k: Key, v?: Record<string, string | number>) => t(locale, k, v);
const localeIds = new Map<Locale, string | undefined>();
let rows: Country[] = [];
let snapshot: number | null | undefined;
let lookups: Lookups = { regions: new Map(), subregions: new Map() };
// Only active subregions are offered as filters; lookups also keeps inactive ones to name inactive countries.
let activeSubregions: Subregion[] = [];
/** Locale whose region lookups are loaded; until a load completes them, every load asks for them again. */
let lookupsFor: string | undefined;
let session: Session = { backend: 'none', signedIn: false, tenantId: null, memberships: [] };
let brandState: BrandState = { kind: 'gi', reason: 'no-session' };
let loadSeq = 0;
let brand: BrandController | undefined;
let scheme: 'system' | 'light' | 'dark' = 'system';
// Filters from the address apply to the first load only; afterwards the controls are the source of truth.
let initialRegion = url.searchParams.get('region') ?? '';
let initialSubregion = url.searchParams.get('subregion') ?? '';
let inflight: AbortController | undefined;

const controls = {
  search: $<HTMLInputElement>('search'), status: $<HTMLSelectElement>('status'), region: $<HTMLSelectElement>('region'),
  subregion: $<HTMLSelectElement>('subregion'), locale: $<HTMLSelectElement>('locale'), scheme: $<HTMLSelectElement>('scheme'),
};
const STATUS: readonly StatusFilter[] = ['active', 'inactive', 'all'];

/** Static texts and attributes for the interface locale. */
function translatePage() {
  document.documentElement.lang = locale;
  document.title = `${tr('app.title')} — ${tr('app.module')}`;
  for (const el of document.querySelectorAll<HTMLElement>('[data-i18n]')) el.textContent = tr(el.dataset.i18n as Key);
  for (const el of document.querySelectorAll<HTMLElement>('[data-i18n-aria]')) el.setAttribute('aria-label', tr(el.dataset.i18nAria as Key));
  $('table-region').setAttribute('aria-label', tr('table.region'));
  $('table-region').removeAttribute('aria-labelledby');
}

function option(value: string, label: string) { const o = document.createElement('option'); o.value = value; o.textContent = label; return o; }
type Named = { name: string | null; code: string | null };
const label = (x: Named) => x.name ?? `${x.code ?? '—'} · ${tr('missing.translation')}`;
const byName = (a: Named, b: Named) => label(a).localeCompare(label(b), intlLocale(locale));

function fillRegions(regions: Region[], keep: string) {
  controls.region.replaceChildren(option('', tr('filters.all')), ...[...regions].sort(byName).map((r) => option(r.region_id, label(r))));
  controls.region.value = regions.some((r) => r.region_id === keep) ? keep : '';
}
function fillSubregions(subregions: Subregion[], keep: string) {
  const regionId = controls.region.value;
  const visible = subregions.filter((s) => !regionId || s.region_id === regionId).sort(byName);
  controls.subregion.replaceChildren(option('', tr('filters.all')), ...visible.map((s) => option(s.subregion_id, label(s))));
  controls.subregion.value = visible.some((s) => s.subregion_id === keep) ? keep : '';
  controls.subregion.disabled = visible.length === 0;
}

function query(): CountriesQuery {
  return { status: (STATUS.includes(controls.status.value as StatusFilter) ? controls.status.value : 'active') as StatusFilter, regionId: controls.region.value || undefined, subregionId: controls.subregion.value || undefined, localeId: localeIds.get(locale) };
}

/** Keeps the filters in the address so a view can be shared and reloaded (no persistence: DESIGN-07). */
function syncUrl() {
  const u = new URL(location.href);
  const set = (k: string, v: string, d: string) => (v && v !== d ? u.searchParams.set(k, v) : u.searchParams.delete(k));
  set('locale', locale, 'es'); set('status', controls.status.value, 'active'); set('region', controls.region.value, ''); set('subregion', controls.subregion.value, ''); set('q', controls.search.value.trim(), '');
  history.replaceState(null, '', u);
}

function render() {
  const table = $<HTMLTableElement>('countries');
  const shown = sortByName(searchCountries(rows, controls.search.value), intlLocale(locale));
  renderCountriesTable($<HTMLTableSectionElement>('countries-body'), $<HTMLTableRowElement>('countries-head'), shown, COLUMNS, lookups, {
    header: (c) => tr(c.label), missing: (k) => tr(`missing.${k}`), status: (s) => tr(`status.${s}`),
  });
  table.setAttribute('aria-busy', 'false');
  const nf = new Intl.NumberFormat(intlLocale(locale));
  $('result-count').textContent = tr('result.count', { shown: nf.format(shown.length), total: nf.format(rows.length) });
  $('snapshot').textContent = snapshot === undefined ? '' : snapshot === null ? tr('result.snapshotNone') : tr('result.snapshot', { version: snapshot });
  const empty = $('empty');
  empty.hidden = shown.length > 0;
  empty.textContent = rows.length === 0 && snapshot === null ? tr('result.none') : tr('result.empty');
  $('table-region').hidden = shown.length === 0;
  syncUrl();
}

function showError(e: unknown) {
  const detail = e instanceof SourceError ? e.message : 'error';
  rows = []; snapshot = undefined;
  $('countries-body').replaceChildren();
  $('table-region').hidden = true;
  $('empty').hidden = true;
  $('result-count').textContent = '';
  $('snapshot').textContent = '';
  $('error-body').textContent = tr('error.body', { detail });
  $('error').hidden = false;
  $<HTMLTableElement>('countries').setAttribute('aria-busy', 'false');
}

/**
 * Loads the locale id, the region lookups and the countries; the last request wins, a failure shows no data. The
 * lookups are also loaded whenever the current locale has none yet: a load that aborts an earlier one (a filter
 * changed while the page was still loading) must not leave the region and subregion lists empty.
 */
async function load({ lookupsToo = false } = {}): Promise<boolean | undefined> {
  const seq = ++loadSeq;
  inflight?.abort();
  const ctl = new AbortController();
  inflight = ctl;
  $('error').hidden = true;
  $<HTMLTableElement>('countries').setAttribute('aria-busy', 'true');
  $('result-count').textContent = tr('result.loading');
  try {
    if (!localeIds.has(locale)) localeIds.set(locale, await source.localeId(locale, ctl.signal));
    const lid = localeIds.get(locale);
    if (lookupsToo || lookupsFor !== locale) {
      // Inactive regions name the region of inactive countries; only active ones are offered as filters.
      const [regions, oldRegions, subregions, oldSubregions] = await Promise.all([
        source.regions(lid, ctl.signal), source.regions(lid, ctl.signal, 'inactive'),
        source.subregions(lid, undefined, ctl.signal), source.subregions(lid, undefined, ctl.signal, 'inactive'),
      ]);
      if (seq !== loadSeq) return;
      lookups = { regions: new Map([...oldRegions, ...regions].map((r) => [r.region_id, r])), subregions: new Map([...oldSubregions, ...subregions].map((s) => [s.subregion_id, s])) };
      fillRegions(regions, controls.region.value || initialRegion);
      activeSubregions = subregions;
      fillSubregions(subregions, controls.subregion.value || initialSubregion);
      initialRegion = '';
      initialSubregion = '';
      lookupsFor = locale;
    }
    const result = await source.countries(query(), ctl.signal);
    if (seq !== loadSeq) return false;
    rows = result.countries;
    snapshot = result.snapshotVersion;
    render();
    return true;
  } catch (e) {
    if ((e as Error).name === 'AbortError' || seq !== loadSeq) return false;
    showError(e);
    return false;
  }
}

// ------------------------------------------------------------------------------------------------ session & brand
function describeBrand() {
  const status = $('brand-status');
  const logo = $<HTMLImageElement>('brand-logo');
  if (brandState.kind === 'tenant') {
    status.textContent = tr('brand.tenant', { name: brandState.name, revision: brandState.revision });
    $('brand-name').textContent = brandState.name;
    if (brandState.logo) { logo.src = brandState.logo.url; logo.alt = brandState.logo.alt || brandState.name; logo.hidden = false; } else logo.hidden = true;
  } else {
    status.textContent = tr(`brand.gi.${brandState.reason}`);
    $('brand-name').textContent = tr('app.module');
    logo.hidden = true;
    logo.removeAttribute('src');
  }
}

function showSession() {
  const supabase = session.backend === 'supabase';
  $('login-form').hidden = !supabase || session.signedIn;
  $('account-form').hidden = !session.signedIn;
  $('account-email').textContent = session.email ? tr('session.signedAs', { email: session.email }) : '';
  $('sign-out').hidden = !supabase;
  const sel = $<HTMLSelectElement>('tenant');
  sel.replaceChildren(...session.memberships.map((m) => option(m.tenantId, `${m.name ?? m.tenantId} — ${tr(m.role === 'branding-admin' ? 'session.admin' : 'session.viewer')}`)));
  sel.value = session.tenantId ?? '';
  sel.disabled = session.memberships.length < 2;
}

async function refreshBrand() {
  session = await readSession();
  showSession();
  if (!brand) { brandState = { kind: 'gi', reason: 'unavailable' }; describeBrand(); return; }
  brandState = await brand.apply(session);
  describeBrand();
}

/** Every handler is in place before the first request, so nothing the user does while loading is lost. */
function wire() {
  $('filters').addEventListener('submit', (e) => e.preventDefault());
  controls.search.addEventListener('input', () => { if (rows.length || snapshot !== undefined) render(); });
  controls.status.addEventListener('change', () => void load());
  controls.region.addEventListener('change', () => { fillSubregions(activeSubregions, ''); void load(); });
  controls.subregion.addEventListener('change', () => void load());
  controls.locale.addEventListener('change', () => { locale = isLocale(controls.locale.value) ? controls.locale.value : 'es'; translatePage(); describeBrand(); showSession(); void load({ lookupsToo: true }); });
  controls.scheme.addEventListener('change', () => { scheme = controls.scheme.value as typeof scheme; void brand?.setScheme(scheme); });
  $('filters').addEventListener('reset', () => {
    // After the browser resets the fields: back to the defaults, keeping language and theme.
    setTimeout(() => { controls.locale.value = locale; controls.scheme.value = scheme; controls.status.value = 'active'; controls.region.value = ''; fillSubregions(activeSubregions, ''); void load(); });
  });
  // The retry button disappears with the error: on success the focus moves to the results, never to the page.
  $('retry').addEventListener('click', async () => {
    if (await load({ lookupsToo: true })) ($('table-region').hidden ? $('result-count') : $('table-region')).focus();
  });
  $('login-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const ok = await signIn($<HTMLInputElement>('login-email').value, $<HTMLInputElement>('login-password').value).catch(() => false);
    $<HTMLInputElement>('login-password').value = '';
    $('login-error').hidden = ok;
    $('login-error').textContent = ok ? '' : tr('session.failed');
    if (ok) { await refreshBrand(); (($<HTMLSelectElement>('tenant').disabled ? $('sign-out') : $('tenant')) as HTMLElement).focus(); }
  });
  $('sign-out').addEventListener('click', async () => {
    // A logout the service could not complete leaves the session open: say so, and keep the button to retry.
    if (!(await signOut())) { $('brand-status').textContent = tr('session.signOutFailed'); return; }
    await refreshBrand();
    $('login-email').focus();
  });
  $('tenant').addEventListener('change', async () => { chooseTenant($<HTMLSelectElement>('tenant').value); await refreshBrand(); });
}

async function main() {
  translatePage();
  const initialStatus = url.searchParams.get('status');
  if (initialStatus && STATUS.includes(initialStatus as StatusFilter)) controls.status.value = initialStatus;
  controls.locale.value = locale;
  controls.search.value = url.searchParams.get('q') ?? '';
  wire();
  // The catalog does not wait for the brand, and a brand failure does not stop the catalog.
  const data = load({ lookupsToo: true });
  try {
    brand = await createBrand($('app'), (code) => { $('brand-status').textContent = tr('brand.error', { code }); });
  } catch {
    brand = undefined;
  }
  await Promise.all([refreshBrand(), data]);
}

void main();
