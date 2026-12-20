/* Fiche de présence d'un étudiant : cours par cours, séance par séance (dans mon champ d'action). */
import { api } from '../api.js';
import { chip, html, monter, pluriel } from '../ui.js';
import { barrePresence, dateFr, etatVide, heure, squelette } from '../widgets.js';
import { chipPresence } from '../prof.js';
import { brancherPeriode, formulairePeriode, lirePeriode, paramsPeriode } from '../periode.js';
import { chipTaux } from './suivi.js';

const MODES = { qr_code: 'QR code', code: 'Code', manuel: 'Appel manuel' };

export async function rendre(racine, { param }) {
  monter(racine, squelette(3));
  const charger = async () => {
    try {
      const f = await api.get(`/presence/suivi/etudiants/${param}`, paramsPeriode());
      monter(racine, html`<div class="space-y-4">
        <section class="rounded-3xl bg-white p-5 shadow-sm md:p-6"><div class="flex items-start justify-between gap-3"><div class="min-w-0"><h2 class="text-lg font-bold tracking-tight">${f.nom_complet}</h2>
          <p class="text-sm text-slate-500">${f.classe_nom}, ${f.section_code}</p></div>${chipTaux(f.taux_presence)}</div>
          <div class="mt-3 flex flex-wrap gap-2">${chip(pluriel(f.presents, 'présence', 'présences'), 'vert')}${chip(pluriel(f.absents, 'absence', 'absences'), f.absents ? 'rouge' : 'gris')}${f.excuses ? chip(pluriel(f.excuses, 'excusé', 'excusés'), 'gris') : ''}</div>
          <div class="mt-4">${barrePresence(f.presents, f.presents + f.absents, { grand: true })}</div></section>
        ${formulairePeriode(lirePeriode())}
        ${f.cours.length ? f.cours.map((c) => html`<section class="overflow-hidden rounded-3xl bg-white shadow-sm"><div class="flex items-center justify-between gap-3 px-5 pb-2 pt-4 md:px-6">
          <div class="min-w-0"><h3 class="truncate font-bold tracking-tight">${c.intitule}</h3><p class="text-xs text-slate-500">${c.presents} présent${c.presents > 1 ? 's' : ''}, ${c.absents} absent${c.absents > 1 ? 's' : ''}${c.excuses ? `, ${c.excuses} excusé${c.excuses > 1 ? 's' : ''}` : ''} sur ${c.seances}</p></div>${chipTaux(c.taux_presence)}</div>
          <ul class="divide-y divide-slate-100">${c.details.map((d) => html`<li class="flex items-center gap-3 px-5 py-3 md:px-6"><span class="min-w-0 flex-1"><span class="block font-semibold capitalize">${dateFr(d.date_seance)}</span>
            <span class="block text-xs text-slate-500">${heure(d.heure_debut)}–${heure(d.heure_fin)}${d.statut === 'present' ? `, ${MODES[d.mode_pointage] || ''}` : ''}</span></span>${chipPresence(d.statut)}</li>`)}</ul></section>`)
          : html`<section class="rounded-3xl bg-white shadow-sm">${etatVide('document', 'Aucune séance clôturée sur cette période')}</section>`}</div>`);
    } catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.horsLigne ? 'Fiche indisponible hors ligne' : e.message}</p></div>`); }
  };
  brancherPeriode(racine, charger);
  await charger();
}
