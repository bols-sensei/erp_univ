/* Hub de gestion : accès aux comptes et aux données, avec un résumé vivant sur chaque carte. */
import { lireAvecCache } from '../api.js';
import { chip, html, icon, monter, pluriel } from '../ui.js';
import { squelette } from '../widgets.js';

export async function rendre(racine) {
  monter(racine, squelette(3));
  const lire = (chemin, query) => lireAvecCache(chemin, query).then((r) => r.data).catch(() => null);
  const [profs, attente, annees, sections, cours, refs] = await Promise.all([
    lire('/presence/professeurs', { limit: 1 }), lire('/presence/professeurs', { statut: 'en_attente', limit: 1 }),
    lire('/presence/annees'), lire('/presence/sections'),
    lire('/presence/cours'), lire('/presence/references', { limit: 1 }),
  ]);
  const courante = annees?.find((a) => a.est_courante);

  const tuile = (href, ic, titre, resume, pastille = '') => html`<a href="${href}" class="group flex items-center gap-4 rounded-3xl bg-white p-5 shadow-sm transition-all hover:shadow-md active:scale-[.98]">
    <span class="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-blue-50 text-blue-600 transition-all group-hover:bg-blue-600 group-hover:text-white">${icon(ic, 'h-6 w-6')}</span>
    <span class="min-w-0 flex-1"><span class="block font-bold tracking-tight">${titre}</span><span class="block truncate text-sm text-slate-500">${resume}</span>${pastille}</span>
    ${icon('chevron', 'h-5 w-5 shrink-0 text-slate-300')}</a>`;

  monter(racine, html`<div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
    ${tuile('#/professeurs', 'users', 'Professeurs', profs ? pluriel(profs.total, 'professeur', 'professeurs') : 'Indisponible', attente?.total ? html`<span class="mt-1.5 inline-block">${chip(pluriel(attente.total, 'invitation en attente', 'invitations en attente'), 'orange')}</span>` : '')}
    ${tuile('#/academique', 'academique', 'Mes sections', courante ? `Année ${courante.libelle}` : (annees ? 'Aucune année courante' : 'Indisponible'),
      sections?.length ? html`<span class="mt-1.5 block text-sm text-slate-500">${pluriel(sections.length, 'section', 'sections')}</span>` : '')}
    ${tuile('#/cours', 'livre', 'Cours', cours ? pluriel(cours.length, 'cours', 'cours') : 'Indisponible')}
    ${tuile('#/references', 'users', 'Base des étudiants', refs ? pluriel(refs.total, 'étudiant référencé', 'étudiants référencés') : 'Indisponible')}
    ${tuile('#/import', 'document', 'Import Excel', 'Planning d\'une classe')}
    ${tuile('#/suivi', 'users', 'Suivi des présences', 'Par cours et par étudiant')}
    ${tuile('#/direct', 'qr', 'Suivi en direct', 'Séances ouvertes, présences en temps réel')}
    ${tuile('#/planning-seances', 'calendrier', 'Planning des séances', 'Annulations, remplacements, rattrapages, conflits')}
    ${tuile('#/rapports', 'document', "Rapports d'absences", 'Seuil, export Excel et PDF')}
    ${tuile('#/annonces', 'cloche', 'Annonces', 'Informer étudiants et professeurs')}
  </div>`);
}
