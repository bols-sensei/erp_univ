/* Étudiant : prochain cours (ou séance ouverte à pointer), taux de présence, cours du jour. */
import { lireAvecCache } from '../api.js';
import { enAttente } from '../pointage.js';
import { chip, dateCourte, html, icon, monter, pluriel } from '../ui.js';
import { JOURS, bandeauHorsLigne, barrePresence, etatVide, heure, jourIso, squelette } from '../widgets.js';

const localISO = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

export async function rendre(racine) {
  monter(racine, squelette(3));
  try {
    const [p, h, e, file] = await Promise.all([
      lireAvecCache('/presence/etudiant/prochain-cours'), lireAvecCache('/presence/etudiant/historique', { limit: 1 }),
      lireAvecCache('/presence/etudiant/emploi-du-temps'), enAttente(),
    ]);
    const cours = p.data; const hist = h.data; const planning = e.data;
    const aujourdhui = planning.filter((x) => x.jour_semaine === jourIso());
    const demain = new Date(); demain.setDate(demain.getDate() + 1);
    const quand = (iso) => (iso === localISO(new Date()) ? "Aujourd'hui" : iso === localISO(demain) ? 'Demain' : JOURS[((new Date(`${iso}T00:00:00`).getDay() + 6) % 7) + 1]);

    const carteCours = () => {
      if (!cours) return html`<section class="rounded-3xl bg-white shadow-sm">${etatVide('calendrier', planning.length ? 'Aucun cours à venir' : "Votre classe n'a pas encore d'emploi du temps")}</section>`;
      if (cours.seance_ouverte) {
        return html`<a href="#/scan" class="flex items-center gap-4 rounded-3xl bg-blue-600 p-5 text-white shadow-sm transition-all active:scale-[.98]">
          <span class="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-white/15">${icon('qr', 'h-8 w-8')}</span>
          <span class="min-w-0 flex-1"><span class="block text-sm font-medium text-blue-100">Séance ouverte</span>
            <span class="block truncate text-lg font-bold tracking-tight">${cours.intitule}</span>
            <span class="block text-sm font-semibold text-white">Pointer ma présence</span></span>${icon('chevron', 'h-5 w-5 shrink-0 text-blue-200')}</a>`;
      }
      return html`<section class="rounded-3xl bg-white p-5 shadow-sm md:p-6"><div class="flex items-start justify-between gap-3">
        <div class="min-w-0"><p class="text-sm font-medium text-slate-500">${cours.en_cours ? 'Cours en cours' : 'Prochain cours'}</p>
          <p class="mt-1 truncate text-xl font-extrabold tracking-tight">${cours.intitule}</p>
          <p class="num mt-1 text-sm text-slate-500">${quand(cours.date)}, de ${heure(cours.heure_debut)} à ${heure(cours.heure_fin)}</p>
          ${cours.professeur_nom ? html`<p class="text-sm text-slate-500">${cours.professeur_nom}</p>` : ''}</div>
        ${cours.en_cours ? chip("En attente du professeur", 'orange') : chip(cours.code_cours, 'bleu')}</div></section>`;
    };
    const compte = hist.presents + hist.absents;

    monter(racine, html`<div class="space-y-4">${bandeauHorsLigne(p.date || h.date || e.date, dateCourte)}
      ${file.length ? html`<a href="#/scan" class="flex items-center gap-2 rounded-2xl bg-orange-50 px-4 py-3 text-sm font-semibold text-orange-700">${pluriel(file.length, 'pointage en attente', 'pointages en attente')} d'envoi, il partira dès le retour du réseau</a>` : ''}
      ${carteCours()}
      ${compte ? html`<section class="rounded-3xl bg-white p-5 shadow-sm md:p-6"><div class="flex items-end justify-between gap-4">
        <div><p class="text-sm font-medium text-slate-500">Taux de présence</p><p class="num mt-1 text-4xl font-extrabold tracking-tight">${hist.taux_presence ?? 0}<span class="ml-1 text-xl font-semibold text-slate-400">%</span></p></div>
        <div class="flex flex-wrap justify-end gap-2">${chip(pluriel(hist.presents, 'présence', 'présences'), 'vert')}${hist.absents ? chip(pluriel(hist.absents, 'absence', 'absences'), 'rouge') : ''}</div></div>
        <div class="mt-5">${barrePresence(hist.presents, compte, { grand: true })}</div></section>` : ''}
      <section class="overflow-hidden rounded-3xl bg-white shadow-sm"><div class="px-5 pb-2 pt-4 md:px-6"><h2 class="text-lg font-bold tracking-tight">Aujourd'hui</h2></div>
        ${aujourdhui.length ? html`<ul class="divide-y divide-slate-100">${aujourdhui.map((c) => html`<li class="flex items-stretch gap-3.5 px-5 py-3.5 md:px-6"><span class="w-1.5 shrink-0 rounded-full bg-blue-600"></span>
          <span class="num w-12 shrink-0 text-sm font-semibold leading-snug text-slate-600">${heure(c.heure_debut)}<br><span class="font-normal text-slate-400">${heure(c.heure_fin)}</span></span>
          <span class="min-w-0 flex-1"><span class="block truncate font-bold tracking-tight">${c.intitule}</span><span class="block truncate text-sm text-slate-500">${c.professeur_nom || c.code_cours}</span></span></li>`)}</ul>`
          : etatVide('calendrier', "Pas de cours aujourd'hui")}</section></div>`);
  } catch (err) {
    monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${err.message}</p></div>`);
  }
}
