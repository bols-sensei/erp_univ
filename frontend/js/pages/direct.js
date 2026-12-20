/* Section : suivi en direct des séances (rafraîchi toutes les 5 s tant que l'écran est affiché). */
import { api } from '../api.js';
import { chip, html, monter } from '../ui.js';
import { barrePresence, etatVide, heure, squelette } from '../widgets.js';

export async function rendre(racine) {
  monter(racine, squelette(3));
  let minuteur = null;

  const carte = (s, ton) => html`<li class="px-5 py-4 md:px-6"><div class="flex items-start justify-between gap-3">
    <span class="min-w-0"><span class="block truncate font-bold tracking-tight">${s.intitule}</span>
      <span class="block truncate text-sm text-slate-500">${s.classe_nom}, ${s.professeur_nom || 'sans professeur'}</span></span>
    <span class="num shrink-0 text-sm font-semibold text-slate-600">${heure(s.heure_debut_prevue)}–${heure(s.heure_fin_prevue)}</span></div>
    ${ton === 'ouverte' ? html`<div class="mt-3 flex items-center gap-3"><span class="min-w-0 flex-1">${barrePresence(s.presents, s.attendus)}</span>
      <span class="num shrink-0 text-xs font-semibold text-slate-500">${s.presents} / ${s.attendus}</span></div>` : ''}</li>`;

  const bloc = (titre, liste, ton, pastille) => html`<section class="overflow-hidden rounded-3xl bg-white shadow-sm">
    <div class="flex items-center justify-between px-5 pb-2 pt-4 md:px-6"><h2 class="text-lg font-bold tracking-tight">${titre}</h2>${pastille}</div>
    ${liste.length ? html`<ul class="divide-y divide-slate-100">${liste.map((s) => carte(s, ton))}</ul>` : html`<p class="px-5 pb-5 text-sm text-slate-400 md:px-6">Aucune séance</p>`}</section>`;

  async function charger() {
    try {
      const d = await api.get('/presence/direct');
      const total = d.en_cours.length + d.a_venir.length + d.non_lancees.length;
      monter(racine, html`<div class="space-y-4">
        <p class="px-1 text-sm text-slate-500">Mis à jour à ${new Date(d.maintenant).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}, rafraîchi automatiquement.</p>
        ${bloc('En cours', d.en_cours, 'ouverte', chip(String(d.en_cours.length), 'vert'))}
        ${d.non_lancees.length ? bloc('Non lancées malgré l\'heure', d.non_lancees, 'non_lancee', chip(String(d.non_lancees.length), 'rouge')) : ''}
        ${bloc("À venir aujourd'hui", d.a_venir, 'planifiee', chip(String(d.a_venir.length), 'bleu'))}
        ${total ? '' : html`<section class="rounded-3xl bg-white shadow-sm">${etatVide('calendrier', "Aucune séance aujourd'hui")}</section>`}</div>`);
    } catch (e) {
      monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.horsLigne ? 'Suivi indisponible hors ligne' : e.message}</p></div>`);
    }
  }
  const boucle = async () => {
    if (!racine.isConnected) return;       // l'utilisateur a quitté l'écran : on s'arrête
    if (!document.hidden) await charger();
    minuteur = setTimeout(boucle, 5000);
  };
  await boucle();
  window.addEventListener('hashchange', () => clearTimeout(minuteur), { once: true });
}
