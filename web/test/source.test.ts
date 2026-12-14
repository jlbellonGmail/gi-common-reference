// Data source and search, with SIMULATED responses ([SIMULADO]): contract shape, failures without partial data,
// parameters, local search and ordering.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { Country } from '../src/countries/contract.ts';
import { searchCountries, sortByName } from '../src/countries/search.ts';
import { countriesPath, httpCountriesSource, SourceError } from '../src/countries/source.ts';

const country = (o: Partial<Country>): Country => ({ country_id: '00000000-0000-4000-8000-000000000001', alpha2: 'AA', alpha3: 'AAA', numeric_code: '001', status: 'active', replacement_country_ids: [], region_id: null, subregion_id: null, calling_code: null, name: null, official_name: null, ...o });
const fake = (handler: (url: string) => { status?: number; body?: unknown; raw?: string }) => {
  const calls: string[] = [];
  const f = (async (input: string | URL) => {
    const url = String(input);
    calls.push(url);
    const r = handler(url);
    return new Response(r.raw ?? JSON.stringify(r.body ?? {}), { status: r.status ?? 200, headers: { 'content-type': 'application/json' } });
  }) as typeof fetch;
  return { f, calls };
};

test('[SIMULADO] countries: devuelve filas y snapshot y envía solo parámetros del contrato', async () => {
  const { f, calls } = fake(() => ({ body: { snapshot_version: 7, data: [country({ name: 'Perú', alpha2: 'PE' })] } }));
  const r = await httpCountriesSource('', f).countries({ status: 'all', regionId: '11111111-1111-4111-8111-111111111111', localeId: '33333333-3333-4333-8333-333333333333' });
  assert.equal(r.snapshotVersion, 7);
  assert.equal(r.countries[0]!.name, 'Perú');
  assert.equal(calls[0], '/v1/countries?status=all&region_id=11111111-1111-4111-8111-111111111111&locale_id=33333333-3333-4333-8333-333333333333');
});

test('[SIMULADO] sin snapshot incorporado: snapshot nulo y sin filas no es un error', async () => {
  const { f } = fake(() => ({ body: { snapshot_version: null, data: [] } }));
  assert.deepEqual(await httpCountriesSource('', f).countries({ status: 'active' }), { snapshotVersion: null, countries: [] });
});

test('[SIMULADO] una respuesta incompleta o de otro tipo se rechaza entera (sin datos parciales)', async () => {
  const bad = [
    { snapshot_version: 1, data: [country({}), { ...country({}), alpha3: undefined }] },
    { snapshot_version: 1, data: [{ ...country({}), status: 'retired' }] },
    { snapshot_version: '1', data: [] },
    { snapshot_version: 1, data: {} },
    { snapshot_version: 1, data: [{ ...country({}), replacement_country_ids: [1] }] },
  ];
  for (const body of bad) {
    const { f } = fake(() => ({ body }));
    await assert.rejects(httpCountriesSource('', f).countries({ status: 'active' }), (e) => e instanceof SourceError && /contract/.test(e.message), JSON.stringify(body).slice(0, 80));
  }
  const { f } = fake(() => ({ raw: '<html>' }));
  await assert.rejects(httpCountriesSource('', f).countries({ status: 'active' }), /not JSON/);
});

test('[SIMULADO] errores HTTP y de red se informan con SourceError', async () => {
  const { f } = fake(() => ({ status: 503, body: { error: 'x' } }));
  await assert.rejects(httpCountriesSource('', f).countries({ status: 'active' }), (e) => e instanceof SourceError && e.status === 503);
  const down = (async () => { throw new TypeError('fetch failed'); }) as typeof fetch;
  await assert.rejects(httpCountriesSource('', down).countries({ status: 'active' }), /network error/);
});

test('[SIMULADO] locale por código: 404 = sin locale; un código o UUID inválido no sale del cliente', async () => {
  const { f, calls } = fake((u) => (u.endsWith('/xx') ? { status: 404, body: {} } : { body: { snapshot_version: 2, data: { locale_id: '33333333-3333-4333-8333-333333333333', code: 'es', status: 'active', iana_deprecated: false, replacement_locale_id: null } } }));
  const s = httpCountriesSource('', f);
  assert.equal(await s.localeId('es'), '33333333-3333-4333-8333-333333333333');
  assert.equal(await s.localeId('xx'), undefined);
  await assert.rejects(s.localeId('es/../v1'), /locale code/);
  assert.throws(() => countriesPath({ status: 'active', regionId: "1' or 1=1" }), /region_id/);
  assert.equal(calls.length, 2);
});

test('[SIMULADO] subregiones: filtra por región con el parámetro del contrato', async () => {
  const { f, calls } = fake(() => ({ body: { snapshot_version: 1, data: [] } }));
  await httpCountriesSource('', f).subregions(undefined, '11111111-1111-4111-8111-111111111111');
  assert.equal(calls[0], '/v1/subregions?status=active&region_id=11111111-1111-4111-8111-111111111111');
});

test('[SIMULADO] búsqueda local sin mayúsculas ni diacríticos, por nombre, códigos y código de llamada', () => {
  const rows = [
    country({ country_id: '1', name: 'Perú', official_name: 'República del Perú', alpha2: 'PE', alpha3: 'PER', numeric_code: '604', calling_code: '51' }),
    country({ country_id: '2', name: 'Argentina', alpha2: 'AR', alpha3: 'ARG', numeric_code: '032', calling_code: '54' }),
    country({ country_id: '3', name: null, alpha2: 'ZZ', alpha3: 'ZZZ', numeric_code: '999' }),
  ];
  const ids = (q: string) => searchCountries(rows, q).map((c) => c.country_id);
  assert.deepEqual(ids('PERU'), ['1']);
  assert.deepEqual(ids('república'), ['1']);
  assert.deepEqual(ids('arg'), ['2']);
  assert.deepEqual(ids('+54'), ['2']);
  assert.deepEqual(ids('999'), ['3']);
  assert.deepEqual(ids('   '), ['1', '2', '3']);
  assert.deepEqual(ids('xyz'), []);
  assert.deepEqual(sortByName(rows, 'es').map((c) => c.country_id), ['2', '1', '3'], 'sin traducción al final');
});
