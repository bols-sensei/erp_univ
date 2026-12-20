/* Période d'analyse partagée par les écrans de suivi (mémorisée pour la session). */
import { champ, BTN_SECONDAIRE, html } from './ui.js';

const CLE = 'erp.suivi.periode';
export const lirePeriode = () => { try { return JSON.parse(sessionStorage.getItem(CLE)) || {}; } catch { return {}; } };
export const ecrirePeriode = (p) => { try { sessionStorage.setItem(CLE, JSON.stringify(p)); } catch { /* stockage indisponible */ } };

export function formulairePeriode(p = {}) {
  return html`<form id="f-periode" class="flex items-end gap-2 rounded-3xl bg-white p-3 shadow-sm" novalidate>
    <div class="min-w-0 flex-1">${champ({ id: 'du', label: 'Du', type: 'date', valeur: p.du || '' })}</div>
    <div class="min-w-0 flex-1">${champ({ id: 'au', label: 'Au', type: 'date', valeur: p.au || '' })}</div>
    <button type="submit" class="${BTN_SECONDAIRE} mb-0.5 shrink-0 px-4 py-3 text-sm">Afficher</button></form>`;
}

/** Branche le formulaire : appelle `rechargement()` après avoir mémorisé la période (vide = année en cours jusqu'à aujourd'hui). */
export function brancherPeriode(racine, rechargement) {
  racine.addEventListener('submit', (e) => {
    if (e.target.id !== 'f-periode') return;
    e.preventDefault();
    const v = Object.fromEntries(new FormData(e.target).entries());
    if (v.du && v.au && v.du > v.au) return;
    ecrirePeriode({ du: v.du || '', au: v.au || '' });
    rechargement();
  });
}

export const paramsPeriode = () => Object.fromEntries(Object.entries(lirePeriode()).filter(([, v]) => v));
