// Local text search (RF-4): the contract has no search parameter, so the screen filters the rows the API returned
// for the chosen status/region/subregion. Case- and diacritic-insensitive ("peru" finds "Perú"); codes match too.
import type { Country } from './contract.ts';

export const normalize = (s: string) => s.normalize('NFD').replace(/\p{M}+/gu, '').toLocaleLowerCase('und').trim();

export function searchCountries(rows: readonly Country[], text: string): Country[] {
  const needle = normalize(text);
  if (!needle) return [...rows];
  return rows.filter((c) => [c.name, c.official_name, c.alpha2, c.alpha3, c.numeric_code, c.calling_code, c.calling_code ? `+${c.calling_code}` : null]
    .some((v) => v !== null && normalize(v).includes(needle)));
}

/** Rows ordered by name in the interface locale, then by alpha-2; untranslated names go last. */
export function sortByName(rows: readonly Country[], locale: string): Country[] {
  const collator = new Intl.Collator(locale, { sensitivity: 'base' });
  return [...rows].sort((a, b) => (a.name === null) !== (b.name === null) ? (a.name === null ? 1 : -1) : collator.compare(a.name ?? '', b.name ?? '') || a.alpha2.localeCompare(b.alpha2));
}
