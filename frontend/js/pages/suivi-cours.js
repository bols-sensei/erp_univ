/* Suivi d'un cours : chaque étudiant de la classe, présences, absences et taux (les plus absents d'abord). */
import { api } from '../api.js';
import { chip, html, icon, monter } from '../ui.js';
import { etatVide, squelette } from '../widgets.js';
import { brancherPeriode, formulairePeriode, lirePeriode, paramsPeriode } from '../periode.js';
import { chipTaux } from './suivi.js';

export async function rendre(racine, { param }) {
  monter(racine, squelette(3));
  let donnees = null; let filtre = '';
  const dessiner = () => {
    const liste = donnees.etudiants.filter((e) => e.nom_complet.toLowerCase().includes(filtre.toLowerCase()));
    monter(racine, html`<div class="space-y-4">
      <section class="rounded-3xl bg-white p-5 shadow-sm md:p-6"><div class="flex items-start justify-between gap-3"><div class="min-w-0"><h2 class="truncate text-lg font-bold tracking-tight">${donnees.cours.intitule}</h2>
        <p class="truncate text-sm text-slate-500">${donnees.cours.classe_nom}, ${donnees.cours.section_code}</p><p class="mt-1 text-xs text-slate-400">${donnees.cours.seances} séance${donnees.cours.seances > 1 ? 's' : ''} clôturée${donnees.cours.seances > 1 ? 's' : ''}</p></div>${chipTaux(donnees.cours.taux_presence)}</div></section>
      ${formulairePeriode(lirePeriode())}
      <input id="filtre" type="search" value="${filtre}" placeholder="Chercher un étudiant" aria-label="Chercher un étudiant" class="block w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-base placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-4 focus:ring-blue-600/15">
      ${liste.length ? html`<section class="overflow-hidden rounded-3xl bg-white shadow-sm"><ul class="divide-y divide-slate-100">${liste.map((e) => html`<li><a href="#/suivi-etudiant/${e.etudiant_id}" class="flex items-center gap-3 px-5 py-3.5 transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
        <span class="min-w-0 flex-1"><span class="block truncate font-bold tracking-tight">${e.nom_complet}</span>
          <span class="block text-sm text-slate-500">${e.presents} présent${e.presents > 1 ? 's' : ''}, ${e.absents} absent${e.absents > 1 ? 's' : ''}${e.excuses ? `, ${e.excuses} excusé${e.excuses > 1 ? 's' : ''}` : ''}</span></span>
        ${e.absents ? chip(`${e.absents} abs.`, 'rouge') : ''}${chipTaux(e.taux_presence)}<span class="text-slate-300">${icon('chevron', 'h-5 w-5')}</span></a></li>`)}</ul></section>`
        : html`<section class="rounded-3xl bg-white shadow-sm">${etatVide('users', 'Aucun étudiant')}</section>`}</div>`);
    const f = racine.querySelector('#filtre'); if (filtre) { f.focus(); f.setSelectionRange(filtre.length, filtre.length); }
  };
  const charger = async () => {
    try { donnees = await api.get(`/presence/suivi/cours/${param}`, paramsPeriode()); dessiner(); }
    catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.horsLigne ? 'Suivi indisponible hors ligne' : e.message}</p></div>`); }
  };
  racine.addEventListener('input', (e) => { if (e.target.id === 'filtre') { filtre = e.target.value; dessiner(); } });
  brancherPeriode(racine, charger);
  await charger();
}
