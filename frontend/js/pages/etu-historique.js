/* Étudiant : historique de présence avec taux. */
import { api, lireAvecCache } from '../api.js';
import { chipPresence } from '../prof.js';
import { BTN_PETIT, chip, dateCourte, html, monter, occupe, pluriel } from '../ui.js';
import { bandeauHorsLigne, barrePresence, etatVide, heure, jourCourt, squelette } from '../widgets.js';

const PAGE = 30;

export async function rendre(racine) {
  monter(racine, squelette(3));
  let h = null; let items = []; let date = null; let depuisCache = false;
  const dessiner = () => {
    const compte = h.presents + h.absents;
    monter(racine, html`<div class="space-y-4">${bandeauHorsLigne(depuisCache ? date : null, dateCourte)}
      <section class="rounded-3xl bg-white p-5 shadow-sm md:p-6"><div class="flex items-end justify-between gap-4">
        <div><p class="text-sm font-medium text-slate-500">Taux de présence</p><p class="num mt-1 text-4xl font-extrabold tracking-tight">${compte ? h.taux_presence : '—'}${compte ? html`<span class="ml-1 text-xl font-semibold text-slate-400">%</span>` : ''}</p></div>
        <div class="flex flex-wrap justify-end gap-2">${chip(pluriel(h.presents, 'présence', 'présences'), 'vert')}${chip(pluriel(h.absents, 'absence', 'absences'), 'rouge')}</div></div>
        <div class="mt-5">${barrePresence(h.presents, compte, { grand: true })}</div></section>
      <section class="overflow-hidden rounded-3xl bg-white shadow-sm">
        ${items.length ? html`<ul class="divide-y divide-slate-100">${items.map((i) => html`<li class="flex items-center justify-between gap-3 px-5 py-3.5 md:px-6">
          <span class="min-w-0"><span class="block truncate font-semibold">${i.intitule}</span><span class="block truncate text-sm text-slate-500">${jourCourt(i.date_seance)}, ${heure(i.heure_debut)}</span></span>${chipPresence(i.statut)}</li>`)}</ul>`
          : etatVide('document', 'Aucune présence enregistrée')}
        ${items.length < h.total ? html`<div class="p-4"><button type="button" data-plus class="${BTN_PETIT} w-full bg-slate-100 py-3 text-slate-700 hover:bg-slate-200">Afficher plus</button></div>` : ''}</section></div>`);
  };
  try {
    const r = await lireAvecCache('/presence/etudiant/historique', { limit: PAGE });
    h = r.data; items = h.items; date = r.date; depuisCache = r.depuisCache; dessiner();
  } catch (e) { return monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`); }
  racine.addEventListener('click', (e) => {
    const b = e.target.closest('[data-plus]'); if (!b) return;
    occupe(b, async () => { try { const r = await api.get('/presence/etudiant/historique', { limit: PAGE, offset: items.length }); items = [...items, ...r.items]; dessiner(); } catch { /* garde l'affichage */ } });
  });
}
