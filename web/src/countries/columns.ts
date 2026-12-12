// Stable column ids of the Countries screen (RF-5). The ids, their order and their accessors are the contract the
// GI DataGrid of DESIGN-07 keeps; only the renderer changes. Labels are i18n keys, values come from the API.
import type { Country, Region, Subregion } from './contract.ts';

export const COLUMN_IDS = ['name', 'official_name', 'alpha2', 'alpha3', 'numeric_code', 'calling_code', 'region', 'subregion', 'status'] as const;
export type ColumnId = (typeof COLUMN_IDS)[number];

export interface Lookups { regions: ReadonlyMap<string, Region>; subregions: ReadonlyMap<string, Subregion> }

/** A cell value: the text to show, or a marker the renderer turns into a localized "missing" message. */
export type Cell = { text: string } | { missing: 'translation' | 'region' | 'subregion' | 'calling_code' };

export interface Column {
  id: ColumnId;
  /** i18n key of the header. */
  label: `col.${ColumnId}`;
  /** Codes are left-to-right data even in a right-to-left interface. */
  code?: boolean;
  value(c: Country, l: Lookups): Cell;
}

const named = (name: string | null | undefined, missing: 'translation' | 'region' | 'subregion'): Cell => (name ? { text: name } : { missing });

export const COLUMNS: readonly Column[] = [
  { id: 'name', label: 'col.name', value: (c) => named(c.name, 'translation') },
  { id: 'official_name', label: 'col.official_name', value: (c) => named(c.official_name, 'translation') },
  { id: 'alpha2', label: 'col.alpha2', code: true, value: (c) => ({ text: c.alpha2 }) },
  { id: 'alpha3', label: 'col.alpha3', code: true, value: (c) => ({ text: c.alpha3 }) },
  { id: 'numeric_code', label: 'col.numeric_code', code: true, value: (c) => ({ text: c.numeric_code }) },
  { id: 'calling_code', label: 'col.calling_code', code: true, value: (c) => (c.calling_code ? { text: `+${c.calling_code}` } : { missing: 'calling_code' }) },
  { id: 'region', label: 'col.region', value: (c, l) => (c.region_id ? named(l.regions.get(c.region_id)?.name, 'translation') : { missing: 'region' }) },
  { id: 'subregion', label: 'col.subregion', value: (c, l) => (c.subregion_id ? named(l.subregions.get(c.subregion_id)?.name, 'translation') : { missing: 'subregion' }) },
  { id: 'status', label: 'col.status', value: (c) => ({ text: c.status }) },
];
