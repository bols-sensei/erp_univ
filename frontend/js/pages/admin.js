/* Console administrateur : aperçu du système (comptes, sessions, alertes, état de la base et des tâches de fond). */
import { lireAvecCache } from '../api.js';
import { chip, html, icon, monter, pluriel, tempsRelatif } from '../ui.js';
import { bandeauHorsLigne, carte, squelette } from '../widgets.js';
import { dateCourte } from '../ui.js';

const ROLES = [['section', 'Responsables de section'], ['professeur', 'Professeurs'], ['etudiant', 'Étudiants'], ['admin', 'Administrateurs']];

export async function rendre(racine) {
  monter(racine, squelette(3));
  const [a, s, an] = await Promise.all([lireAvecCache('/admin/apercu'), lireAvecCache('/presence/sections').catch(() => ({ data: [] })), lireAvecCache('/presence/annees').catch(() => ({ data: [] }))]);
  const ap = a.data;
  const courante = an.data.find((x) => x.est_courante);
  const taches = Object.entries(ap.taches);

  const stat = (valeur, libelle, pastille = '') => html`<div class="rounded-3xl bg-white p-5 shadow-sm"><p class="num text-3xl font-extrabold tracking-tight">${valeur}</p>
    <p class="mt-0.5 text-sm font-medium text-slate-500">${libelle}</p>${pastille}</div>`;
  const lien = (href, ic, titre, resume) => html`<a href="${href}" class="group flex items-center gap-4 rounded-3xl bg-white p-5 shadow-sm transition-all hover:shadow-md active:scale-[.98]">
    <span class="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-blue-50 text-blue-600 transition-all group-hover:bg-blue-600 group-hover:text-white">${icon(ic, 'h-6 w-6')}</span>
    <span class="min-w-0 flex-1"><span class="block font-bold tracking-tight">${titre}</span><span class="block truncate text-sm text-slate-500">${resume}</span></span>${icon('chevron', 'h-5 w-5 shrink-0 text-slate-300')}</a>`;

  monter(racine, html`<div class="space-y-4">${bandeauHorsLigne(a.date, dateCourte)}
    <div class="grid grid-cols-2 gap-4 lg:grid-cols-4">
      ${ROLES.map(([code, libelle]) => stat(ap.comptes[code] ?? 0, libelle))}
    </div>
    <div class="grid gap-4 lg:grid-cols-2 lg:items-start">
      ${carte('Système', html`<ul class="divide-y divide-slate-100">
        <li class="flex items-center justify-between gap-3 px-5 py-3.5 md:px-6"><span class="font-semibold">Base de données</span>
          <span class="flex items-center gap-2">${chip('Connectée', 'vert')}<span class="num text-sm text-slate-500">${ap.base_ms} ms</span></span></li>
        <li class="flex items-center justify-between gap-3 px-5 py-3.5 md:px-6"><span class="font-semibold">Sessions actives</span><span class="num font-semibold">${ap.sessions_actives}</span></li>
        <li class="flex items-center justify-between gap-3 px-5 py-3.5 md:px-6"><span class="font-semibold">Alertes d'inscription</span>${ap.alertes_inscription_en_attente ? chip(pluriel(ap.alertes_inscription_en_attente, 'en attente', 'en attente'), 'orange') : chip('Aucune', 'vert')}</li>
        ${taches.length ? taches.map(([nom, t]) => html`<li class="flex items-center justify-between gap-3 px-5 py-3.5 md:px-6"><span class="font-semibold">Tâche ${nom}</span>
          ${t.erreur ? chip('En erreur', 'rouge') : html`<span class="text-sm text-slate-500">${tempsRelatif(t.derniere_execution)}</span>`}</li>`) : html`<li class="px-5 py-3.5 text-sm text-slate-500 md:px-6">Tâches de fond : pas encore exécutées sur ce processus</li>`}
      </ul>`)}
      <div class="grid gap-4">
        ${lien('#/comptes', 'cle', 'Comptes', 'Sections, professeurs et administrateurs')}
        ${lien('#/structure', 'academique', 'Structure', courante ? `Année ${courante.libelle}, ${pluriel(s.data.length, 'section', 'sections')}` : 'Sections, années et semestres')}
        ${lien('#/references', 'users', 'Base des étudiants', 'Référence pour la vérification d\'identité')}
        ${lien('#/systeme', 'reglages', 'Système', 'Périmètre GPS, sessions et journal d\'audit')}
      </div>
    </div></div>`);
}
