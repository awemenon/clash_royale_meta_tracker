// Mise en forme écrite par le QA, indépendante de site/src/lib/format.ts (Intl au lieu de toFixed).
const nf1 = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1, useGrouping: false });
const nfi = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 });
const norm = (s) => String(s).replace(/[   ]/g, ' ').replace(/−/g, '-').replace(/\s+/g, ' ').trim();
const n1 = (v) => { let t = norm(nf1.format(v)); if (t === '-0,0') t = '0,0'; return t; };
const sg = (v) => { const t = n1(v); return (!t.startsWith('-') && t !== '0,0') ? '+' + t : t; };
module.exports = {
  norm,
  pct: (v) => v == null ? '—' : n1(v * 100) + ' %',
  ci: (c) => c ? `[${n1(c[0] * 100)} – ${n1(c[1] * 100)}]` : '',
  pts: (v) => v == null ? '—' : sg(v * 100) + ' pt',
  ptsci: (c) => c ? `[${sg(c[0] * 100)} ; ${sg(c[1] * 100)}]` : '',
  int: (v) => v == null ? '—' : norm(nfi.format(v)),
};
