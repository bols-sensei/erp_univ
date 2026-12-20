/* Écran d'accueil « Modules » : une carte par module que la personne peut ouvrir (selon son rôle). */
import { lireAvecCache } from '../api.js';
import { html, icon, monter } from '../ui.js';
import { bandeauHorsLigne, etatVide, squelette } from '../widgets.js';
import { dateCourte } from '../ui.js';

export async function rendre(racine, { utilisateur }) {
  monter(racine, squelette(2));
  const r = await lireAvecCache('/modules/cartes');
  const cartes = r.data;
  monter(racine, html`<div class="space-y-4">${bandeauHorsLigne(r.date, dateCourte)}
    <div class="px-1"><p class="text-sm font-medium text-slate-500">Bonjour</p><h2 class="text-2xl font-extrabold tracking-tight">${utilisateur?.prenom || ''}</h2></div>
    ${cartes.length ? html`<div class="grid gap-3.5 md:grid-cols-2">${cartes.map((c) => html`<a href="${c.route}" data-module-carte="${c.module}"
      class="flex items-center gap-4 rounded-3xl bg-white p-5 shadow-sm transition-all hover:shadow-md active:scale-[.98] md:p-6">
      <span class="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-blue-600 text-white">${icon(c.icone, 'h-7 w-7')}</span>
      <span class="min-w-0 flex-1"><span class="block text-lg font-bold tracking-tight">${c.titre}</span><span class="block text-sm text-slate-500">${c.description}</span></span>
      <span class="text-slate-300">${icon('chevron', 'h-5 w-5')}</span></a>`)}</div>`
      : html`<section class="rounded-3xl bg-white shadow-sm">${etatVide('grille', "Aucun module n'est disponible pour votre compte")}</section>`}</div>`);
}
