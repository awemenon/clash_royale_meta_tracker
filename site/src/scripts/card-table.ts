/**
 * Îlot de S2 (ARCHITECTURE §11.2) : lit `?segment=&window=&sort=&order=&signal=`, charge
 * `/data/snapshot.json` (copie du snapshot du build) et réaffiche les lignes. Il trie, filtre et
 * met en forme avec les mêmes fonctions que le build ; il ne calcule aucune métrique.
 */
import { referenceText, unrankedText, windowStatus } from '../lib/display';
import { int } from '../lib/format';
import { cardName, COLUMNS, iconMap, viewCaption, viewRows } from '../lib/table';
import type { Snapshot } from '../lib/types';
import { defaultView, parseView, viewQuery, type SortKey, type View } from '../lib/view';
import type { Cell } from '../lib/display';

const SNAPSHOT_URL = '/data/snapshot.json';

function cellNodes(cell: Cell): Node[] {
  const nodes: Node[] = [document.createTextNode(cell.main)];
  for (const [cls, text] of [['detail', cell.detail], ['note', cell.note]] as const) {
    if (text) {
      const span = document.createElement('span');
      span.className = cls;
      span.textContent = text;
      nodes.push(span);
    }
  }
  return nodes;
}

function cardNode(id: number, name: string, icon: string | null): HTMLElement {
  const wrap = document.createElement('span');
  wrap.className = 'card';
  if (icon) {
    const img = document.createElement('img');
    // B8 : alt vide, le nom est écrit juste à côté ; aucun référent envoyé (S5, D68 (4)) : même rendu que CardName.astro.
    Object.assign(img, { src: icon, alt: '', width: 48, height: 58, loading: 'lazy', decoding: 'async', referrerPolicy: 'no-referrer' });
    wrap.append(img);
  }
  const link = document.createElement('a');
  link.href = `/cartes/${id}`;
  link.textContent = name;
  wrap.append(link);
  return wrap;
}

function render(snapshot: Snapshot, view: View): void {
  const table = document.querySelector<HTMLTableElement>('[data-card-table]');
  if (!table) return;
  const { ctx, rows } = viewRows(snapshot, view);
  const icons = iconMap(snapshot);
  const body = document.createElement('tbody');
  for (const row of rows) {
    const tr = document.createElement('tr');
    COLUMNS.forEach((column, index) => {
      if (index === 0) {
        const th = document.createElement('th');
        th.scope = 'row';
        th.append(cardNode(row.card_id, cardName(ctx.names, row.card_id), icons.get(row.card_id) ?? null));
        tr.append(th);
      } else {
        const td = document.createElement('td');
        if (column.key === 'winrate') td.className = 'muted';
        td.append(...cellNodes(column.cell(row, ctx)));
        tr.append(td);
      }
    });
    body.append(tr);
  }
  table.tBodies[0]?.replaceWith(body);
  const caption = table.querySelector('[data-caption]');
  if (caption) caption.textContent = viewCaption(view);
  for (const th of table.querySelectorAll<HTMLElement>('th[data-sort-key]')) {
    const state = th.dataset.sortKey === view.sort ? (view.order === 'asc' ? 'ascending' : 'descending') : 'none';
    th.setAttribute('aria-sort', state);
  }
  const fact = (name: string) => document.querySelector(`[data-fact="${name}"]`);
  fact('decks')!.textContent = int(ctx.window.totals.decks);
  fact('status')!.textContent = windowStatus(ctx.window);
  fact('reference')!.textContent = referenceText(ctx.window.reference);
  fact('unranked')!.textContent =
    unrankedText(ctx.window);
  const filter = document.querySelector<HTMLElement>('[data-signal-filter]');
  if (filter) {
    filter.hidden = !view.signal;
    filter.textContent = view.signal ? `Filtre : cartes avec un signal ${view.signal} (${rows.length}).` : '';
  }
  const empty = document.querySelector<HTMLElement>('[data-empty]');
  if (empty) empty.hidden = rows.length > 0;
  for (const name of ['segment', 'window'] as const) {
    const select = document.querySelector<HTMLSelectElement>(`[data-control="${name}"]`);
    if (select) select.value = view[name];
  }
}

/** Charge la copie du snapshot ; `null` si le réseau, le statut HTTP ou le JSON échoue (B3). */
async function fetchSnapshot(): Promise<Snapshot | null> {
  try {
    const response = await fetch(SNAPSHOT_URL);
    if (!response.ok) return null;
    const data = (await response.json()) as Snapshot;
    return data && typeof data === 'object' && data.segments ? data : null;
  } catch {
    return null;
  }
}

/**
 * B3 : sans données, la vue par défaut rendue au build reste affichée ; un message visible le dit,
 * et les sélecteurs et en-têtes de tri sont désactivés pour ne pas laisser croire à une autre vue.
 */
function showLoadError(): void {
  const message = document.querySelector<HTMLElement>('[data-load-error]');
  if (message) message.hidden = false;
  for (const el of document.querySelectorAll<HTMLSelectElement | HTMLButtonElement>('[data-control], th[data-sort-key] button')) {
    el.disabled = true;
  }
}

export async function mountCardTable(): Promise<void> {
  const snapshot = await fetchSnapshot();
  if (!snapshot) {
    showLoadError();
    return;
  }
  let view = parseView(location.search, snapshot);
  // B5 : chaque changement de vue est empilé dans l'historique ; Précédent revient à la vue d'avant.
  const apply = (next: View) => {
    view = next;
    const url = `${location.pathname}${viewQuery(view, snapshot)}`;
    if (url !== `${location.pathname}${location.search}`) history.pushState(null, '', url);
    render(snapshot, view);
  };
  window.addEventListener('popstate', () => {
    view = parseView(location.search, snapshot);
    render(snapshot, view);
  });
  const initial = defaultView(snapshot);
  if (viewQuery(view, snapshot) !== viewQuery(initial, snapshot)) render(snapshot, view);

  for (const name of ['segment', 'window'] as const) {
    document.querySelector<HTMLSelectElement>(`[data-control="${name}"]`)?.addEventListener('change', (event) => {
      apply({ ...view, [name]: (event.target as HTMLSelectElement).value });
    });
  }
  for (const th of document.querySelectorAll<HTMLElement>('th[data-sort-key]')) {
    th.querySelector('button')?.addEventListener('click', () => {
      const key = th.dataset.sortKey as SortKey;
      const order = key === view.sort ? (view.order === 'asc' ? 'desc' : 'asc') : (th.dataset.firstOrder as View['order']);
      apply({ ...view, sort: key, order });
    });
  }
}
