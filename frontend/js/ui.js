/* Helpers d'interface : gabarits HTML sûrs, icônes, toasts, feuilles, indicateur réseau, formulaires. */
import { MODULES } from './config.js';

// ------------------------------------------------------------------ Gabarits HTML sûrs (anti-XSS)
class Sur { constructor(s) { this.s = s; } toString() { return this.s; } }
export const raw = (s) => new Sur(s);
export const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
function rendre(v) {
  if (v === null || v === undefined || v === false) return '';
  if (v instanceof Sur) return v.s;
  if (Array.isArray(v)) return v.map(rendre).join('');
  return esc(v);
}
/** Gabarit : toute valeur interpolée est échappée, sauf un autre `html` ou `raw`. */
export function html(chaines, ...valeurs) {
  let sortie = chaines[0];
  valeurs.forEach((v, i) => { sortie += rendre(v) + chaines[i + 1]; });
  return new Sur(sortie);
}
export const monter = (element, sur) => { element.innerHTML = String(sur); };
export const $ = (sel, racine = document) => racine.querySelector(sel);

// ------------------------------------------------------------------ Icônes (style Heroicons, contour)
const ICONES = {
  home: 'm2.25 12 8.954-8.955a1.126 1.126 0 0 1 1.591 0L21.75 12M4.5 9.75v10.125c0 .621.504 1.125 1.125 1.125H9.75v-4.875c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125V21h4.125c.621 0 1.125-.504 1.125-1.125V9.75M8.25 21h8.25',
  users: 'M18 18.72a9.094 9.094 0 0 0 3.741-.479 3 3 0 0 0-4.682-2.72m.94 3.198.001.031c0 .225-.012.447-.037.666A11.944 11.944 0 0 1 12 21c-2.17 0-4.207-.576-5.963-1.584A6.062 6.062 0 0 1 6 18.719m12 0a5.971 5.971 0 0 0-.941-3.197m0 0A5.995 5.995 0 0 0 12 12.75a5.995 5.995 0 0 0-5.058 2.772m0 0a3 3 0 0 0-4.681 2.72 8.986 8.986 0 0 0 3.74.477m.94-3.197a5.971 5.971 0 0 0-.94 3.197M15 6.75a3 3 0 1 1-6 0 3 3 0 0 1 6 0Zm6 3a2.25 2.25 0 1 1-4.5 0 2.25 2.25 0 0 1 4.5 0Zm-13.5 0a2.25 2.25 0 1 1-4.5 0 2.25 2.25 0 0 1 4.5 0Z',
  plus: 'M12 4.5v15m7.5-7.5h-15',
  billet: 'M2.25 18.75a60.07 60.07 0 0 1 15.797 2.101c.727.198 1.453-.342 1.453-1.096V18.75M3.75 4.5v.75A.75.75 0 0 1 3 6h-.75m0 0v-.375c0-.621.504-1.125 1.125-1.125H20.25M2.25 6v9m18-10.5v.75c0 .414.336.75.75.75h.75m-1.5-1.5h.375c.621 0 1.125.504 1.125 1.125v9.75c0 .621-.504 1.125-1.125 1.125h-.375m1.5-1.5H21a.75.75 0 0 0-.75.75v.75m0 0H3.75m0 0h-.375a1.125 1.125 0 0 1-1.125-1.125V15m1.5 1.5v-.75A.75.75 0 0 0 3 15h-.75M15 10.5a3 3 0 1 1-6 0 3 3 0 0 1 6 0Zm3 0h.008v.008H18V10.5Zm-12 0h.008v.008H6V10.5Z',
  grille: 'M3.75 6A2.25 2.25 0 0 1 6 3.75h2.25A2.25 2.25 0 0 1 10.5 6v2.25a2.25 2.25 0 0 1-2.25 2.25H6a2.25 2.25 0 0 1-2.25-2.25V6ZM3.75 15.75A2.25 2.25 0 0 1 6 13.5h2.25a2.25 2.25 0 0 1 2.25 2.25V18a2.25 2.25 0 0 1-2.25 2.25H6A2.25 2.25 0 0 1 3.75 18v-2.25ZM13.5 6a2.25 2.25 0 0 1 2.25-2.25H18A2.25 2.25 0 0 1 20.25 6v2.25A2.25 2.25 0 0 1 18 10.5h-2.25a2.25 2.25 0 0 1-2.25-2.25V6ZM13.5 15.75a2.25 2.25 0 0 1 2.25-2.25H18a2.25 2.25 0 0 1 2.25 2.25V18A2.25 2.25 0 0 1 18 20.25h-2.25A2.25 2.25 0 0 1 13.5 18v-2.25Z',
  cloche: 'M14.857 17.082a23.848 23.848 0 0 0 5.454-1.31A8.967 8.967 0 0 1 18 9.75V9A6 6 0 0 0 6 9v.75a8.967 8.967 0 0 1-2.312 6.022c1.733.64 3.56 1.085 5.455 1.31m5.714 0a24.255 24.255 0 0 1-5.714 0m5.714 0a3 3 0 1 1-5.714 0',
  upload: 'M3 16.5v2.25A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75V16.5m-13.5-9L12 3m0 0 4.5 4.5M12 3v13.5',
  document: 'M19.5 14.25v-2.625a3.375 3.375 0 0 0-3.375-3.375h-1.5A1.125 1.125 0 0 1 13.5 7.125v-1.5a3.375 3.375 0 0 0-3.375-3.375H8.25m6.75 12-3-3m0 0-3 3m3-3v6m-1.5-15H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 0 0-9-9Z',
  user: 'M17.982 18.725A7.488 7.488 0 0 0 12 15.75a7.488 7.488 0 0 0-5.982 2.975m11.963 0a9 9 0 1 0-11.963 0m11.963 0A8.966 8.966 0 0 1 12 21a8.966 8.966 0 0 1-5.982-2.275M15 9.75a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
  'user-plus': 'M18 7.5v3m0 0v3m0-3h3m-3 0h-3m-2.25-4.125a3.375 3.375 0 1 1-6.75 0 3.375 3.375 0 0 1 6.75 0ZM3 19.235v-.11a6.375 6.375 0 0 1 12.75 0v.109A12.318 12.318 0 0 1 9.374 21c-2.331 0-4.512-.645-6.374-1.766Z',
  alerte: 'M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126ZM12 15.75h.008v.008H12v-.008Z',
  check: 'M9 12.75 11.25 15 15 9.75M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z',
  x: 'M6 18 18 6M6 6l12 12',
  cadenas: 'M13.5 10.5V6.75a4.5 4.5 0 1 1 9 0v3.75M3.75 21.75h10.5a2.25 2.25 0 0 0 2.25-2.25v-6.75a2.25 2.25 0 0 0-2.25-2.25H3.75a2.25 2.25 0 0 0-2.25 2.25v6.75a2.25 2.25 0 0 0 2.25 2.25Z',
  loupe: 'm21 21-5.197-5.197m0 0A7.5 7.5 0 1 0 5.196 5.196a7.5 7.5 0 0 0 10.607 10.607Z',
  copier: 'M15.666 3.888A2.25 2.25 0 0 0 13.5 2.25h-3c-1.03 0-1.9.693-2.166 1.638m7.332 0c.055.194.084.4.084.612v0a.75.75 0 0 1-.75.75H9a.75.75 0 0 1-.75-.75v0c0-.212.03-.418.084-.612m7.332 0c.646.049 1.288.11 1.927.184 1.1.128 1.907 1.077 1.907 2.185V19.5a2.25 2.25 0 0 1-2.25 2.25H6.75A2.25 2.25 0 0 1 4.5 19.5V6.257c0-1.108.806-2.057 1.907-2.185a48.208 48.208 0 0 1 1.927-.184',
  sortie: 'M15.75 9V5.25A2.25 2.25 0 0 0 13.5 3h-6a2.25 2.25 0 0 0-2.25 2.25v13.5A2.25 2.25 0 0 0 7.5 21h6a2.25 2.25 0 0 0 2.25-2.25V15m3 0 3-3m0 0-3-3m3 3H9',
  batiment: 'M2.25 21h19.5m-18-18v18m10.5-18v18m6-13.5V21M6.75 6.75h.75m-.75 3h.75m-.75 3h.75m3-6h.75m-.75 3h.75m-.75 3h.75M6.75 21v-3.375c0-.621.504-1.125 1.125-1.125h2.25c.621 0 1.125.504 1.125 1.125V21M3 3h12m-.75 4.5H21m-3.75 3.75h.008v.008h-.008v-.008Zm0 3h.008v.008h-.008v-.008Zm0 3h.008v.008h-.008v-.008Z',
  reglages: 'M10.5 6h9.75M10.5 6a1.5 1.5 0 1 1-3 0m3 0a1.5 1.5 0 1 0-3 0M3.75 6H7.5m3 12h9.75m-9.75 0a1.5 1.5 0 0 1-3 0m3 0a1.5 1.5 0 0 0-3 0m-3.75 0H7.5m9-6h3.75m-3.75 0a1.5 1.5 0 0 1-3 0m3 0a1.5 1.5 0 0 0-3 0m-9.75 0h9.75',
  partager: 'M7.217 10.907a2.25 2.25 0 1 0 0 2.186m0-2.186c.18.324.283.696.283 1.093s-.103.77-.283 1.093m0-2.186 9.566-5.314m-9.566 7.5 9.566 5.314m0 0a2.25 2.25 0 1 0 3.935 2.186 2.25 2.25 0 0 0-3.935-2.186Zm0-12.814a2.25 2.25 0 1 0 3.933-2.185 2.25 2.25 0 0 0-3.933 2.185Z',
  chevron: 'm8.25 4.5 7.5 7.5-7.5 7.5',
  qr: 'M3.75 4.875c0-.621.504-1.125 1.125-1.125h4.5c.621 0 1.125.504 1.125 1.125v4.5c0 .621-.504 1.125-1.125 1.125h-4.5A1.125 1.125 0 0 1 3.75 9.375v-4.5ZM3.75 14.625c0-.621.504-1.125 1.125-1.125h4.5c.621 0 1.125.504 1.125 1.125v4.5c0 .621-.504 1.125-1.125 1.125h-4.5a1.125 1.125 0 0 1-1.125-1.125v-4.5ZM13.5 4.875c0-.621.504-1.125 1.125-1.125h4.5c.621 0 1.125.504 1.125 1.125v4.5c0 .621-.504 1.125-1.125 1.125h-4.5A1.125 1.125 0 0 1 13.5 9.375v-4.5ZM6.75 6.75h.75v.75h-.75v-.75ZM6.75 16.5h.75v.75h-.75v-.75ZM16.5 6.75h.75v.75h-.75v-.75ZM13.5 13.5h.75v.75h-.75v-.75ZM13.5 19.5h.75v.75h-.75v-.75ZM19.5 13.5h.75v.75h-.75v-.75ZM19.5 19.5h.75v.75h-.75v-.75ZM16.5 16.5h.75v.75h-.75v-.75Z',
  corbeille: 'm14.74 9-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 0 1-2.244 2.077H8.084a2.25 2.25 0 0 1-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 0 0-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 0 1 3.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 0 0-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 0 0-7.5 0',
  cle: 'M15.75 5.25a3 3 0 0 1 3 3m3 0a6 6 0 0 1-7.029 5.912c-.563-.097-1.159.026-1.563.43L10.5 17.25H8.25v2.25H6v2.25H2.25v-2.818c0-.597.237-1.17.659-1.591l6.499-6.499c.404-.404.527-1 .43-1.563A6 6 0 1 1 21.75 8.25Z',
  academique: 'M4.26 10.147a60.438 60.438 0 0 0-.491 6.347A48.62 48.62 0 0 1 12 20.904a48.62 48.62 0 0 1 8.232-4.41 60.46 60.46 0 0 0-.491-6.347m-15.482 0a50.636 50.636 0 0 0-2.658-.813A59.906 59.906 0 0 1 12 3.493a59.903 59.903 0 0 1 10.399 5.84c-.896.248-1.783.52-2.658.814m-15.482 0A50.717 50.717 0 0 1 12 13.489a50.702 50.702 0 0 1 7.74-3.342M6.75 15a.75.75 0 1 0 0-1.5.75.75 0 0 0 0 1.5Zm0 0v-3.675A55.378 55.378 0 0 1 12 8.443m-7.007 11.55A5.981 5.981 0 0 0 6.75 15.75v-1.5',
  livre: 'M12 6.042A8.967 8.967 0 0 0 6 3.75c-1.052 0-2.062.18-3 .512v14.25A8.987 8.987 0 0 1 6 18c2.305 0 4.408.867 6 2.292m0-14.25a8.966 8.966 0 0 1 6-2.292c1.052 0 2.062.18 3 .512v14.25A8.987 8.987 0 0 0 18 18a8.967 8.967 0 0 0-6 2.292m0-14.25v14.25',
  calendrier: 'M6.75 3v2.25M17.25 3v2.25M3 18.75V7.5a2.25 2.25 0 0 1 2.25-2.25h13.5A2.25 2.25 0 0 1 21 7.5v11.25m-18 0A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75m-18 0v-7.5A2.25 2.25 0 0 1 5.25 9h13.5A2.25 2.25 0 0 1 21 11.25v7.5',
  caisse: 'M2.25 8.25h19.5M2.25 9h19.5m-16.5 5.25h6m-6 2.25h3m-3.75 3h15a2.25 2.25 0 0 0 2.25-2.25V6.75A2.25 2.25 0 0 0 19.5 4.5h-15a2.25 2.25 0 0 0-2.25 2.25v10.5A2.25 2.25 0 0 0 4.5 19.5Z',
};
export function icon(nom, classes = 'h-6 w-6') {
  return raw(`<svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width="1.6" stroke="currentColor" class="${classes}" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="${ICONES[nom]}"/></svg>`);
}

// ------------------------------------------------------------------ Styles réutilisables
const BTN = 'inline-flex items-center justify-center gap-2 rounded-2xl px-5 py-3 text-base font-semibold transition-all active:scale-95 disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100';
export const BTN_PRIMAIRE = `${BTN} bg-blue-600 text-white shadow-sm hover:bg-blue-700`;
export const BTN_SECONDAIRE = `${BTN} border border-slate-200 bg-white text-slate-700 hover:bg-slate-50`;
export const BTN_DANGER = `${BTN} border border-red-200 bg-white text-red-600 hover:bg-red-50`;
export const BTN_PETIT = 'inline-flex items-center justify-center gap-1.5 rounded-xl px-3.5 py-2 text-sm font-semibold transition-all active:scale-95 disabled:opacity-50';
const CHAMP = 'block w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-base text-slate-900 placeholder:text-slate-400 transition-all focus:border-blue-600 focus:outline-none focus:ring-4 focus:ring-blue-600/15';

export function champ({ id, label, type = 'text', valeur = '', requis = false, placeholder = '', autocomplete = 'off', inputmode = '', min = '' }) {
  return html`<div>
    <label for="${id}" class="mb-1.5 block text-sm font-medium text-slate-700">${label}</label>
    <input id="${id}" name="${id}" type="${type}" value="${valeur}" placeholder="${placeholder}" autocomplete="${autocomplete}"
           ${requis ? raw('required') : ''} ${inputmode ? raw(`inputmode="${esc(inputmode)}"`) : ''} ${min !== '' ? raw(`min="${esc(min)}"`) : ''}
           class="${CHAMP}">
  </div>`;
}

/** <select> natif, stylisé : compatibilité maximale sur tous les téléphones. */
export function selectNatif({ id, label, options, valeur = '' }) {
  return html`<div>
    ${label ? html`<label for="${id}" class="mb-1.5 block text-sm font-medium text-slate-700">${label}</label>` : ''}
    <div class="relative">
      <select id="${id}" name="${id}" class="${CHAMP} appearance-none pr-11">
        ${options.map((o) => html`<option value="${o.valeur}" ${String(o.valeur) === String(valeur) ? raw('selected') : ''}>${o.libelle}</option>`)}
      </select>
      <svg class="pointer-events-none absolute right-4 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-400" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path stroke-linecap="round" stroke-linejoin="round" d="m19.5 8.25-7.5 7.5-7.5-7.5"/></svg>
    </div>
  </div>`;
}

export function chip(texte, ton) {
  const tons = {
    vert: 'bg-green-50 text-green-700', rouge: 'bg-red-50 text-red-700',
    orange: 'bg-orange-50 text-orange-700', bleu: 'bg-blue-50 text-blue-700', gris: 'bg-slate-100 text-slate-600',
    violet: 'bg-violet-50 text-violet-700',
  };
  return html`<span class="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${tons[ton] || tons.gris}">${texte}</span>`;
}

// ------------------------------------------------------------------ Formats
const fmtDate = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const fmtRel = new Intl.RelativeTimeFormat('fr', { numeric: 'auto' });
export const dateCourte = (iso) => fmtDate.format(new Date(iso));
export function tempsRelatif(iso) {
  const min = Math.round((new Date(iso) - Date.now()) / 60000);
  if (Math.abs(min) < 60) return fmtRel.format(min, 'minute');
  if (Math.abs(min) < 1440) return fmtRel.format(Math.round(min / 60), 'hour');
  return fmtRel.format(Math.round(min / 1440), 'day');
}
export const initiales = (nom = '', prenom = '') => `${(prenom[0] || '')}${(nom[0] || '')}`.toUpperCase() || '?';
export const pluriel = (n, un, plusieurs) => `${n} ${n > 1 ? plusieurs : un}`;
export const nomComplet = (u) => [u.prenom, u.nom, u.postnom].filter(Boolean).join(' ');

// ------------------------------------------------------------------ Réseau (en-tête de toutes les pages)
let enLigne = typeof navigator === 'undefined' ? true : navigator.onLine;
export function signalerReseau(ok) { if (ok !== enLigne) { enLigne = ok; majReseau(); } }
export const estEnLigne = () => enLigne;
function majReseau() {
  const el = $('#reseau');
  if (!el) return;
  monter(el, html`<span class="inline-flex items-center gap-2 rounded-full bg-white px-3 py-1.5 text-xs font-semibold shadow-sm ${enLigne ? 'text-slate-600' : 'text-orange-700'}">
    <span class="h-2 w-2 rounded-full ${enLigne ? 'bg-green-500' : 'bg-orange-500'}"></span>${enLigne ? 'En ligne' : 'Hors ligne'}</span>`);
  document.body.dataset.reseau = enLigne ? 'en-ligne' : 'hors-ligne';
}
export function initReseau() {
  window.addEventListener('online', () => signalerReseau(true));
  window.addEventListener('offline', () => signalerReseau(false));
  majReseau();
}

// ------------------------------------------------------------------ Modules (masquage dynamique)
export function appliquerModules() {
  Object.entries(MODULES).forEach(([nom, actif]) => {
    document.querySelectorAll(`[data-module="${nom}"], #module-${nom}`).forEach((el) => el.classList.toggle('hidden', !actif));
  });
}

// ------------------------------------------------------------------ Toasts
export function toast(message, type = 'succes') {
  const styles = { succes: ['bg-green-600', 'check'], erreur: ['bg-red-600', 'alerte'], alerte: ['bg-orange-500', 'alerte'] };
  const [fond, ic] = styles[type] || styles.succes;
  const el = document.createElement('div');
  el.setAttribute('role', type === 'erreur' ? 'alert' : 'status');
  el.className = `toast pointer-events-auto flex max-w-md items-center gap-2.5 rounded-2xl ${fond} px-4 py-3 text-sm font-semibold text-white shadow-lg`;
  el.innerHTML = String(html`${icon(ic, 'h-5 w-5 shrink-0')}<span>${message}</span>`);
  $('#toasts').append(el);
  setTimeout(() => el.remove(), 3800);
}

// ------------------------------------------------------------------ Feuille (bottom sheet sur mobile, modale sur PC)
let retourFocus = null;
export function fermerFeuille() {
  const racine = $('#feuille-racine');
  if (racine) racine.innerHTML = '';
  document.removeEventListener('keydown', surEchap);
  retourFocus?.focus?.();
  retourFocus = null;
}
function surEchap(e) { if (e.key === 'Escape') fermerFeuille(); }

export function ouvrirFeuille(contenu, { onMonte } = {}) {
  retourFocus = document.activeElement;
  const racine = $('#feuille-racine');
  monter(racine, html`<div class="fixed inset-0 z-50 flex items-end justify-center md:items-center">
    <button type="button" data-fermer class="absolute inset-0 bg-slate-900/40" aria-label="Fermer"></button>
    <section role="dialog" aria-modal="true" class="feuille relative max-h-[90dvh] w-full overflow-y-auto rounded-t-3xl bg-white p-5 shadow-xl md:max-w-md md:rounded-3xl md:p-6"
             style="padding-bottom:max(env(safe-area-inset-bottom),1.25rem)">${contenu}</section></div>`);
  racine.querySelectorAll('[data-fermer]').forEach((b) => b.addEventListener('click', fermerFeuille));
  document.addEventListener('keydown', surEchap);
  const section = racine.querySelector('section');
  section.querySelector('input, select, button:not([data-fermer])')?.focus({ preventScroll: true });
  onMonte?.(section);
  return section;
}

/** Remplace le contenu de la feuille déjà ouverte (ex. formulaire → résultat). */
export function remplacerFeuille(contenu, onMonte) {
  const section = $('#feuille-racine section');
  monter(section, contenu);
  section.querySelectorAll('[data-fermer]').forEach((b) => b.addEventListener('click', fermerFeuille));
  onMonte?.(section);
}

export const entetesFeuille = (titre) => html`<div class="mb-5 flex items-center justify-between">
  <h2 class="text-xl font-bold tracking-tight">${titre}</h2>
  <button type="button" data-fermer aria-label="Fermer" class="flex h-10 w-10 items-center justify-center rounded-full text-slate-500 transition-all hover:bg-slate-100 active:scale-95">${icon('x', 'h-5 w-5')}</button>
</div>`;

/** Désactive un bouton pendant une action asynchrone. */
export async function occupe(bouton, action) {
  if (bouton) bouton.disabled = true;
  try { return await action(); } finally { if (bouton) bouton.disabled = false; }
}
