// Shapes of the public read-only API this screen consumes, as published in contracts/*-api.v1.openapi.json.
// The validators accept exactly what the contract guarantees and reject anything incomplete (RF-7): a response that
// does not have every required field with its type is an error, never a partially shown table.
// web/test/contract.test.ts checks every field and parameter used here against the OpenAPI documents.

export type CountryStatus = 'active' | 'inactive';
export type StatusFilter = CountryStatus | 'all';

export interface Country {
  country_id: string;
  alpha2: string;
  alpha3: string;
  numeric_code: string;
  status: CountryStatus;
  replacement_country_ids: string[];
  region_id: string | null;
  subregion_id: string | null;
  calling_code: string | null;
  name: string | null;
  official_name: string | null;
}
export interface Region { region_id: string; code: string | null; status: CountryStatus; replacement_region_id: string | null; name: string | null }
export interface Subregion { subregion_id: string; region_id: string; code: string | null; status: CountryStatus; replacement_subregion_id: string | null; name: string | null }
export interface Locale { locale_id: string; code: string; status: CountryStatus; iana_deprecated: boolean; replacement_locale_id: string | null }
export interface ListEnvelope<T> { snapshot_version: number | null; data: T[] }
export interface Envelope<T> { snapshot_version: number | null; data: T }

type Check = (v: unknown) => boolean;
const str: Check = (v) => typeof v === 'string';
const strOrNull: Check = (v) => v === null || typeof v === 'string';
const status: Check = (v) => v === 'active' || v === 'inactive';
const bool: Check = (v) => typeof v === 'boolean';
const strArray: Check = (v) => Array.isArray(v) && v.every((x) => typeof x === 'string');

/** The fields each record must have, with their contract type. Exported for the contract test. */
export const SHAPES = {
  Country: { country_id: str, alpha2: str, alpha3: str, numeric_code: str, status, replacement_country_ids: strArray, region_id: strOrNull, subregion_id: strOrNull, calling_code: strOrNull, name: strOrNull, official_name: strOrNull },
  Region: { region_id: str, code: strOrNull, status, replacement_region_id: strOrNull, name: strOrNull },
  Subregion: { subregion_id: str, region_id: str, code: strOrNull, status, replacement_subregion_id: strOrNull, name: strOrNull },
  Locale: { locale_id: str, code: str, status, iana_deprecated: bool, replacement_locale_id: strOrNull },
} as const satisfies Record<string, Record<string, Check>>;

export class ContractError extends Error {
  constructor(message: string) { super(message); this.name = 'ContractError'; }
}

function record<T>(shape: Record<string, Check>, v: unknown, where: string): T {
  if (typeof v !== 'object' || v === null || Array.isArray(v)) throw new ContractError(`${where}: not an object`);
  for (const [k, ok] of Object.entries(shape)) if (!ok((v as Record<string, unknown>)[k])) throw new ContractError(`${where}.${k}: missing or of the wrong type`);
  return v as T;
}
const version = (v: unknown, where: string) => {
  if (v !== null && !(typeof v === 'number' && Number.isInteger(v))) throw new ContractError(`${where}.snapshot_version: not an integer or null`);
  return v as number | null;
};

export function parseList<K extends keyof typeof SHAPES, T>(kind: K, body: unknown): ListEnvelope<T> {
  if (typeof body !== 'object' || body === null) throw new ContractError(`${kind} list: not an object`);
  const b = body as { snapshot_version?: unknown; data?: unknown };
  const snapshot_version = version(b.snapshot_version, `${kind} list`);
  if (!Array.isArray(b.data)) throw new ContractError(`${kind} list.data: not an array`);
  return { snapshot_version, data: b.data.map((x, i) => record<T>(SHAPES[kind], x, `${kind}[${i}]`)) };
}

export function parseOne<K extends keyof typeof SHAPES, T>(kind: K, body: unknown): Envelope<T> {
  if (typeof body !== 'object' || body === null) throw new ContractError(`${kind}: not an object`);
  const b = body as { snapshot_version?: unknown; data?: unknown };
  return { snapshot_version: version(b.snapshot_version, kind), data: record<T>(SHAPES[kind], b.data, kind) };
}
