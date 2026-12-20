/* Agenda de séances réelles (étudiant, professeur) : annulations, remplaçants et rattrapages visibles. */
import { chip, html } from './ui.js';
import { couleurSure, etatVide, heure, jourCourt } from './widgets.js';

const aujourdhui = () => new Date().toLocaleDateString('sv-SE');

export function chipsSeance(s) {
  return html`${s.statut === 'annulee' ? chip('Annulée', 'orange') : ''}${s.est_rattrapage ? chip('Rattrapage', 'violet') : ''}${s.titulaire_nom && s.statut !== 'annulee' ? chip('Remplaçant', 'bleu') : ''}`;
}

export function blocAgenda(items, vide = 'Aucune séance sur cette période') {
  if (!items.length) return html`<section class="rounded-3xl bg-white shadow-sm">${etatVide('calendrier', vide)}</section>`;
  const jours = [...new Set(items.map((s) => s.date_seance))];
  return html`${jours.map((jour) => html`<section class="overflow-hidden rounded-3xl bg-white shadow-sm">
    <div class="flex items-center justify-between px-5 pb-2 pt-4 md:px-6"><h2 class="text-lg font-bold capitalize tracking-tight">${jourCourt(jour)}</h2>${jour === aujourdhui() ? chip("Aujourd'hui", 'bleu') : ''}</div>
    <ul class="divide-y divide-slate-100">${items.filter((s) => s.date_seance === jour).map((s) => html`<li class="flex items-stretch gap-3.5 px-5 py-3.5 md:px-6">
      <span class="w-1.5 shrink-0 rounded-full" style="background:${s.statut === 'annulee' ? '#fb923c' : couleurSure(s.est_rattrapage ? '#7c3aed' : '#2563eb')}"></span>
      <span class="num w-12 shrink-0 text-sm font-semibold leading-snug text-slate-600">${heure(s.heure_debut_prevue)}<br><span class="font-normal text-slate-400">${heure(s.heure_fin_prevue)}</span></span>
      <span class="min-w-0 flex-1"><span class="flex flex-wrap items-center gap-x-2 gap-y-1"><span class="font-bold tracking-tight ${s.statut === 'annulee' ? 'text-slate-400 line-through' : ''}">${s.intitule}</span>${chipsSeance(s)}</span>
        <span class="block truncate text-sm text-slate-500">${s.code_cours}, ${s.classe_nom}${s.professeur_nom ? `, ${s.professeur_nom}` : ''}</span>
        ${s.titulaire_nom && s.statut !== 'annulee' ? html`<span class="block text-xs text-slate-500">Remplace ${s.titulaire_nom}</span>` : ''}
        ${s.statut === 'annulee' && s.motif_annulation ? html`<span class="block text-xs text-orange-700">${s.motif_annulation}</span>` : ''}</span></li>`)}</ul></section>`)}`;
}
