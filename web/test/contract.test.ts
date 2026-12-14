// CA-5: every field the screen reads and every parameter it sends exists in the published OpenAPI contracts with
// the expected type; the server's allowlist never forwards a parameter the contract does not define.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { SHAPES } from '../src/countries/contract.ts';
import { countriesPath } from '../src/countries/source.ts';
// @ts-expect-error plain ESM script without types
import { REFERENCE_ROUTES } from '../scripts/serve.mjs';

type Schema = { type?: string; enum?: string[]; anyOf?: Schema[]; items?: Schema; properties?: Record<string, Schema>; required?: string[]; $ref?: string };
type OpenApi = { paths: Record<string, Record<string, { parameters?: { name: string; in: string; schema: Schema }[] }>>; components: { schemas: Record<string, Schema> } };
const load = (name: string): OpenApi => JSON.parse(readFileSync(new URL(`../../contracts/${name}-api.v1.openapi.json`, import.meta.url), 'utf8'));
const countries = load('countries');
const regions = load('regions');
const locales = load('locales');

/** The contract type of a property, normalized: 'string', 'string|null', 'boolean', 'string[]', 'enum:a,b'. */
function kind(s: Schema): string {
  if (s.anyOf) return s.anyOf.map(kind).sort().join('|');
  if (s.enum) return `enum:${[...s.enum].sort().join(',')}`;
  if (s.type === 'array') return `${kind(s.items!)}[]`;
  return s.type ?? 'unknown';
}
const EXPECTED: Record<string, (field: string) => string> = {
  str: () => 'string', strOrNull: () => 'null|string', status: () => 'enum:active,inactive', bool: () => 'boolean', strArray: () => 'string[]',
};
const checkName = (fn: unknown) => (fn as { name: string }).name;

for (const [model, doc] of [['Country', countries], ['Region', regions], ['Subregion', regions], ['Locale', locales]] as const) {
  test(`[contrato] ${model}: cada campo leído existe, es obligatorio y tiene el tipo del OpenAPI`, () => {
    const schema = doc.components.schemas[model]!;
    for (const [field, check] of Object.entries(SHAPES[model])) {
      const prop = schema.properties?.[field];
      assert.ok(prop, `${model}.${field} no está en el contrato`);
      assert.ok(schema.required?.includes(field), `${model}.${field} no es obligatorio en el contrato`);
      assert.equal(kind(prop), EXPECTED[checkName(check)]!(field), `${model}.${field}`);
    }
  });
}

test('[contrato] GET /v1/countries: los parámetros enviados existen y status tiene el enum del contrato', () => {
  const params = countries.paths['/v1/countries']!.get!.parameters!;
  const byName = Object.fromEntries(params.map((p) => [p.name, p]));
  const url = new URL(countriesPath({ status: 'all', regionId: '11111111-1111-4111-8111-111111111111', subregionId: '22222222-2222-4222-8222-222222222222', localeId: '33333333-3333-4333-8333-333333333333' }), 'http://x');
  assert.equal(url.pathname, '/v1/countries');
  for (const k of url.searchParams.keys()) assert.equal(byName[k]?.in, 'query', `${k} no es un parámetro de consulta del contrato`);
  assert.deepEqual([...byName.status!.schema.enum!].sort(), ['active', 'all', 'inactive']);
  const minimal = new URL(countriesPath({ status: 'active', regionId: '', subregionId: undefined }), 'http://x');
  assert.deepEqual([...minimal.searchParams.keys()], ['status'], 'los filtros vacíos no se envían');
});

test('[contrato] la lista blanca del servidor solo admite rutas y parámetros del contrato', () => {
  const docs = [countries, regions, locales];
  for (const route of REFERENCE_ROUTES as { path: RegExp; params: Record<string, RegExp> }[]) {
    const match = docs.flatMap((d) => Object.entries(d.paths)).find(([p]) => route.path.test(p.replace(/\{code\}/, 'es')));
    assert.ok(match, `ruta ${route.path} sin contrato`);
    const params = new Set((match[1].get?.parameters ?? []).filter((p) => p.in === 'query').map((p) => p.name));
    for (const k of Object.keys(route.params)) assert.ok(params.has(k), `${route.path}: ${k} no está en el contrato`);
  }
});

test('[contrato] los sobres de lista declaran snapshot_version entero o nulo y data como arreglo', () => {
  for (const [doc, name] of [[countries, 'CountryListEnvelope'], [regions, 'RegionListEnvelope'], [regions, 'SubregionListEnvelope']] as const) {
    const s = doc.components.schemas[name]!;
    assert.equal(kind(s.properties!.snapshot_version!), 'integer|null');
    assert.equal(s.properties!.data!.type, 'array');
  }
});
