// Data source of the Countries screen: the public HTTP contract of GI-COMMON-REFERENCE and nothing else (RF-1).
// This interface, the query and the column ids are what DESIGN-07 keeps when GI DataGrid replaces the table
// renderer (RF-6): the grid consumes CountriesSource and rows, not this module's internals.
import { ContractError, parseList, parseOne, type Country, type Locale, type Region, type StatusFilter, type Subregion } from './contract.ts';

export interface CountriesQuery { status: StatusFilter; regionId?: string; subregionId?: string; localeId?: string }
export interface CountriesResult { snapshotVersion: number | null; countries: Country[] }

export interface CountriesSource {
  countries(query: CountriesQuery, signal?: AbortSignal): Promise<CountriesResult>;
  /** Regions of one status (the contract filters by one value; the lookups of inactive countries need both). */
  regions(localeId: string | undefined, signal?: AbortSignal, status?: 'active' | 'inactive'): Promise<Region[]>;
  subregions(localeId: string | undefined, regionId: string | undefined, signal?: AbortSignal, status?: 'active' | 'inactive'): Promise<Subregion[]>;
  localeId(code: string, signal?: AbortSignal): Promise<string | undefined>;
}

/** Thrown for a failed request: network, HTTP status or a body that is not the contract (ContractError). */
export class SourceError extends Error {
  readonly status: number | undefined;
  constructor(message: string, status?: number) { super(message); this.name = 'SourceError'; this.status = status; }
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const id = (v: string | undefined, what: string) => {
  if (v === undefined || v === '') return undefined;
  if (!UUID.test(v)) throw new SourceError(`${what}: not a UUID`);
  return v;
};

/** Builds the query string with the contract's parameter names only. Exported for the contract test. */
export function countriesPath(q: CountriesQuery): string {
  const p = new URLSearchParams({ status: q.status });
  const region = id(q.regionId, 'region_id');
  const subregion = id(q.subregionId, 'subregion_id');
  const locale = id(q.localeId, 'locale_id');
  if (region) p.set('region_id', region);
  if (subregion) p.set('subregion_id', subregion);
  if (locale) p.set('locale_id', locale);
  return `/v1/countries?${p}`;
}

export function httpCountriesSource(base = '', fetchFn: typeof fetch = fetch): CountriesSource {
  async function get(path: string, signal?: AbortSignal): Promise<unknown> {
    let r: Response;
    try { r = await fetchFn(`${base}${path}`, { headers: { accept: 'application/json' }, signal }); } catch (e) {
      if ((e as Error).name === 'AbortError') throw e;
      throw new SourceError('network error');
    }
    if (r.status === 404) return undefined;
    if (!r.ok) throw new SourceError(`HTTP ${r.status}`, r.status);
    try { return await r.json(); } catch { throw new SourceError('response is not JSON', r.status); }
  }
  const wrap = async <T>(fn: () => Promise<T>) => {
    try { return await fn(); } catch (e) { if (e instanceof ContractError) throw new SourceError(`contract: ${e.message}`); throw e; }
  };
  const locale = (l: string | undefined) => { const v = id(l, 'locale_id'); return v ? `locale_id=${v}` : ''; };
  return {
    countries: (q, signal) => wrap(async () => {
      const body = await get(countriesPath(q), signal);
      if (body === undefined) throw new SourceError('HTTP 404', 404);
      const env = parseList<'Country', Country>('Country', body);
      return { snapshotVersion: env.snapshot_version, countries: env.data };
    }),
    regions: (l, signal, status = 'active') => wrap(async () => {
      const body = await get(`/v1/regions?status=${status === 'inactive' ? 'inactive' : 'active'}${l ? `&${locale(l)}` : ''}`, signal);
      if (body === undefined) throw new SourceError('HTTP 404', 404);
      return parseList<'Region', Region>('Region', body).data;
    }),
    subregions: (l, regionId, signal, status = 'active') => wrap(async () => {
      const p = new URLSearchParams({ status: status === 'inactive' ? 'inactive' : 'active' });
      const region = id(regionId, 'region_id');
      if (region) p.set('region_id', region);
      const lid = id(l, 'locale_id');
      if (lid) p.set('locale_id', lid);
      const body = await get(`/v1/subregions?${p}`, signal);
      if (body === undefined) throw new SourceError('HTTP 404', 404);
      return parseList<'Subregion', Subregion>('Subregion', body).data;
    }),
    localeId: (code, signal) => wrap(async () => {
      if (!/^[a-z]{2,3}$/.test(code)) throw new SourceError('locale code');
      const body = await get(`/v1/locales/by-code/${code}`, signal);
      return body === undefined ? undefined : parseOne<'Locale', Locale>('Locale', body).data.locale_id;
    }),
  };
}
