/* Professeur : séances terminées avec leur bilan de présence ; les séances non lancées sont signalées. */
import { api } from '../api.js';
import { BTN_PETIT, chip, html, monter, occupe, pluriel } from '../ui.js';
import { barrePresence, couleurSure, etatVide, heure, jourCourt, squelette } from '../widgets.js';
import { chipSeance } from '../prof.js';

export async function rendre(racine) {
  const etat = { items: [], total: 0, nonLancees: 0 };
  monter(racine, squelette(3));

  const dessiner = () => monter(racine, html`<div class="space-y-4">
    <section class="rounded-3xl bg-white p-5 shadow-sm md:p-6"><div class="flex items-end justify-between gap-4">
      <div><p class="text-sm font-medium text-slate-500">Séances terminées</p><p class="num mt-1 text-4xl font-extrabold tracking-tight">${etat.total}</p></div>
      ${etat.nonLancees ? chip(`${pluriel(etat.nonLancees, 'non lancée', 'non lancées')}`, 'rouge') : chip('Toutes lancées', 'vert')}</div></section>
    <section class="overflow-hidden rounded-3xl bg-white shadow-sm">
      ${etat.items.length ? html`<ul class="divide-y divide-slate-100">${etat.items.map((s) => html`<li><a href="#/seance/${s.id}" class="flex items-stretch gap-3.5 px-5 py-4 transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
        <span class="w-1.5 shrink-0 rounded-full" style="background:${couleurSure(s.couleur)}"></span>
        <span class="min-w-0 flex-1"><span class="flex items-center justify-between gap-3"><span class="truncate font-bold tracking-tight">${s.intitule}</span>${chipSeance(s.statut)}</span>
          <span class="block truncate text-sm text-slate-500">${jourCourt(s.date_seance)}, ${heure(s.heure_debut_prevue)}, ${s.classe_nom}</span>
          ${s.statut === 'cloturee' ? html`<span class="mt-2.5 flex items-center gap-3">${html`<span class="min-w-0 flex-1">${barrePresence(s.presents, s.total)}</span>`}<span class="num shrink-0 text-xs font-semibold text-slate-500">${s.presents} / ${s.total}</span></span>` : ''}</span></a></li>`)}</ul>`
        : etatVide('document', 'Aucune séance terminée')}
      ${etat.items.length < etat.total ? html`<div class="p-4"><button type="button" data-plus class="${BTN_PETIT} w-full bg-slate-100 py-3 text-slate-700 hover:bg-slate-200">Afficher plus</button></div>` : ''}</section></div>`);

  const charger = async (ajouter = false) => {
    try {
      const r = await api.get('/presence/professeur/historique', { limit: 30, offset: ajouter ? etat.items.length : 0 });
      etat.items = ajouter ? [...etat.items, ...r.items] : r.items; etat.total = r.total; etat.nonLancees = r.non_lancees; dessiner();
    } catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.horsLigne ? 'Historique indisponible hors ligne' : e.message}</p></div>`); }
  };
  racine.addEventListener('click', (e) => { const b = e.target.closest('[data-plus]'); if (b) occupe(b, () => charger(true)); });
  await charger();
}
