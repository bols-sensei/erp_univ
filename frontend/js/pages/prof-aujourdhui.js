/* Professeur : séances du jour avec code couleur par section ; la séance en cours passe en tête. */
import { lireAvecCache } from '../api.js';
import { chipSeance } from '../prof.js';
import { dateCourte, html, icon, monter, pluriel } from '../ui.js';
import { bandeauHorsLigne, couleurSure, etatVide, heure, jourLong, squelette } from '../widgets.js';

export async function rendre(racine) {
  monter(racine, squelette(3));
  try {
    const r = await lireAvecCache('/presence/professeur/seances');
    const seances = r.data;
    const ouverte = seances.find((s) => s.statut === 'ouverte');

    const ligneAnnulee = (s) => html`<li class="flex items-stretch gap-3.5 px-5 py-4 md:px-6">
      <span class="w-1.5 shrink-0 rounded-full bg-orange-400"></span>
      <span class="num w-12 shrink-0 text-sm font-semibold leading-snug text-slate-400">${heure(s.heure_debut_prevue)}<br>${heure(s.heure_fin_prevue)}</span>
      <span class="min-w-0 flex-1"><span class="block truncate font-bold tracking-tight text-slate-400 line-through">${s.intitule}</span>
        <span class="block truncate text-sm text-slate-500">${s.classe_nom}${s.motif_annulation ? `, ${s.motif_annulation}` : ''}</span></span>${chipSeance(s.statut)}</li>`;
    const ligne = (s) => s.statut === 'annulee' ? ligneAnnulee(s) : html`<li><a href="#/seance/${s.id}" class="flex items-stretch gap-3.5 px-5 py-4 transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
      <span class="w-1.5 shrink-0 rounded-full" style="background:${couleurSure(s.couleur)}"></span>
      <span class="num w-12 shrink-0 text-sm font-semibold leading-snug text-slate-600">${heure(s.heure_debut_prevue)}<br><span class="font-normal text-slate-400">${heure(s.heure_fin_prevue)}</span></span>
      <span class="min-w-0 flex-1"><span class="block truncate font-bold tracking-tight">${s.intitule}</span>
        <span class="block truncate text-sm text-slate-500">${s.code_cours}, ${s.classe_nom}, ${s.section_code}${s.est_rattrapage ? ', rattrapage' : ''}</span></span>
      <span class="flex shrink-0 flex-col items-end justify-between gap-1">${chipSeance(s.statut)}
        ${s.statut === 'cloturee' || s.statut === 'ouverte' ? html`<span class="num text-xs font-semibold text-slate-500">${pluriel(s.nb_presents, 'présent', 'présents')}</span>` : ''}</span></a></li>`;

    monter(racine, html`<div class="space-y-4">${bandeauHorsLigne(r.date, dateCourte)}
      <p class="px-1 text-sm font-semibold capitalize text-slate-500">${jourLong()}</p>
      ${ouverte ? html`<a href="#/seance/${ouverte.id}" class="flex items-center gap-4 rounded-3xl bg-blue-600 p-5 text-white shadow-sm transition-all active:scale-[.98]">
        <span class="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-white/15">${icon('qr', 'h-7 w-7')}</span>
        <span class="min-w-0 flex-1"><span class="block text-sm font-medium text-blue-100">Séance en cours</span>
          <span class="block truncate text-lg font-bold tracking-tight">${ouverte.intitule}</span>
          <span class="num block text-sm text-blue-100">${ouverte.classe_nom}, ${pluriel(ouverte.nb_presents, 'présent', 'présents')}</span></span>
        ${icon('chevron', 'h-5 w-5 shrink-0 text-blue-200')}</a>` : ''}
      <section class="overflow-hidden rounded-3xl bg-white shadow-sm">
        ${seances.length ? html`<ul class="divide-y divide-slate-100">${seances.map(ligne)}</ul>` : etatVide('calendrier', "Aucune séance aujourd'hui")}</section></div>`);
  } catch (e) {
    monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`);
  }
}
