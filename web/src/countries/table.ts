// PROVISIONAL renderer of the Countries table: a semantic, read-only HTML table with the GI component classes.
// DESIGN-07 replaces this file with GI DataGrid; it receives the same rows, columns and lookups (RF-5, RF-6).
// Values from the catalog are external data: they are always set as text, never as HTML.
import type { Country } from './contract.ts';
import type { Cell, Column, Lookups } from './columns.ts';

export interface TableText {
  header(column: Column): string;
  missing(kind: 'translation' | 'region' | 'subregion' | 'calling_code'): string;
  status(status: 'active' | 'inactive'): string;
}

export function renderCountriesTable(tbody: HTMLTableSectionElement, thead: HTMLTableRowElement, rows: readonly Country[], columns: readonly Column[], lookups: Lookups, text: TableText): void {
  thead.replaceChildren(...columns.map((c) => {
    const th = document.createElement('th');
    th.scope = 'col';
    th.dataset.column = c.id;
    th.textContent = text.header(c);
    return th;
  }));
  const fragment = document.createDocumentFragment();
  for (const country of rows) {
    const tr = document.createElement('tr');
    tr.dataset.countryId = country.country_id;
    for (const col of columns) {
      // The first column names the row for assistive technology.
      const cell = document.createElement(col.id === 'name' ? 'th' : 'td');
      if (col.id === 'name') (cell as HTMLTableCellElement).scope = 'row';
      cell.dataset.column = col.id;
      if (col.code) { cell.dir = 'ltr'; cell.classList.add('countries__code'); }
      fill(cell, col.value(country, lookups), col, text);
      tr.append(cell);
    }
    fragment.append(tr);
  }
  tbody.replaceChildren(fragment);
}

function fill(cell: HTMLElement, value: Cell, col: Column, text: TableText) {
  if ('missing' in value) {
    const span = document.createElement('span');
    span.className = 'countries__missing';
    span.textContent = text.missing(value.missing);
    cell.append(span);
    return;
  }
  if (col.id === 'status') {
    const s = value.text as 'active' | 'inactive';
    const badge = document.createElement('span');
    badge.className = `gi-badge ${s === 'active' ? 'gi-badge--success' : 'gi-badge--warning'}`;
    badge.textContent = text.status(s);
    cell.append(badge);
    return;
  }
  cell.textContent = value.text;
}
