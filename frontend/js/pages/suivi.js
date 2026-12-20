/* Suivi des présences : mes cours (professeur) ou tous les cours de mes sections (section), avec taux de présence. */
import { api } from '../api.js';
import { chip, html, icon, monter } from '../ui.js';
import { etatVide, squelette } from '../widgets.js';
import { brancherPeriode, formulairePeriode, lirePeriode, paramsPeriode } from '../periode.js';
import { aRole } from '../argent.js';

export const chipTaux = (t) => (t === null || t === undefined ? chip('—', 'gris') : chip(`${t} %`, t >= 75 ? 'vert' : (t >= 50 ? 'orange' : 'rouge')));

export async function rendre(racine, { utilisateur }) {
  monter(racine, squelette(3));
  const prof = aRole(utilisateur, 'professeur');
  const charger = async () => {
    try {
      const cours = await api.get('/presence/suivi/cours', paramsPeriode());
      monter(racine, html`<div class="space-y-4">${formulairePeriode(lirePeriode())}
        ${prof ? html`<a href="#/historique" class="flex items-center justify-between rounded-2xl bg-white px-4 py-3 text-sm font-semibold text-slate-700 shadow-sm">Historique de mes séances<span class="text-slate-300">${icon('chevron', 'h-5 w-5')}</span></a>` : ''}
        ${cours.length ? html`<section class="overflow-hidden rounded-3xl bg-white shadow-sm"><ul class="divide-y divide-slate-100">${cours.map((c) => html`<li><a href="#/suivi-cours/${c.cours_id}" class="flex items-center gap-3 px-5 py-4 transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
          <span class="min-w-0 flex-1"><span class="block truncate font-bold tracking-tight">${c.intitule}</span>
            <span class="block truncate text-sm text-slate-500">${c.classe_nom}, ${c.section_code}${!prof && c.professeur_nom ? `, ${c.professeur_nom}` : ''}</span>
            <span class="block text-xs text-slate-400">${c.seances} séance${c.seances > 1 ? 's' : ''} clôturée${c.seances > 1 ? 's' : ''}</span></span>
          ${chipTaux(c.taux_presence)}<span class="text-slate-300">${icon('chevron', 'h-5 w-5')}</span></a></li>`)}</ul></section>`
          : html`<section class="rounded-3xl bg-white shadow-sm">${etatVide('document', prof ? "Aucun cours ne vous est attribué cette année" : 'Aucun cours dans vos sections cette année')}</section>`}</div>`);
    } catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.horsLigne ? 'Suivi indisponible hors ligne' : e.message}</p></div>`); }
  };
  brancherPeriode(racine, charger);
  await charger();
}
