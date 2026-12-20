/* Comptes de section et d'administration (réservé à l'administrateur). */
import { lireAvecCache } from '../api.js';
import { estAdmin } from '../auth.js';
import { ouvrirCompte, ouvrirNouveauCompte, ouvrirProfesseur } from '../sheets-gestion.js';
import { BTN_PRIMAIRE, chip, dateCourte, html, icon, monter, nomComplet, pluriel, selectNatif } from '../ui.js';
import { avatar, bandeauHorsLigne, chipStatut, etatVide, squelette } from '../widgets.js';

export async function rendre(racine, { utilisateur }) {
  if (!estAdmin(utilisateur)) return monter(racine, html`<section class="rounded-3xl bg-white shadow-sm">${etatVide('cle', 'Réservé à l\'administrateur')}</section>`);
  const etat = { role: 'section', comptes: [], total: 0, sections: [], affectations: [], depuisCache: false, date: null };
  monter(racine, html`<div class="space-y-4">
    <div class="flex gap-3 rounded-3xl bg-white p-4 shadow-sm md:p-5"><div class="min-w-0 flex-1">${selectNatif({ id: 'role', options: [{ valeur: 'section', libelle: 'Responsables de section' }, { valeur: 'professeur', libelle: 'Professeurs' }, { valeur: 'caissier', libelle: 'Caissiers' }, { valeur: 'admin', libelle: 'Administrateurs' }] })}</div>
      <button type="button" id="bouton-nouveau" data-action="nouveau" class="${BTN_PRIMAIRE} shrink-0 px-4">${icon('plus', 'h-5 w-5')}<span class="hidden sm:inline">Nouveau</span></button></div>
    <div id="liste">${squelette(2)}</div></div>`);
  const zone = racine.querySelector('#liste');

  const dessiner = () => monter(zone, html`<div class="space-y-3">${bandeauHorsLigne(etat.date, dateCourte)}
    <section class="overflow-hidden rounded-3xl bg-white shadow-sm"><p class="num px-5 pb-1 pt-4 text-sm font-semibold text-slate-500 md:px-6">${pluriel(etat.total, 'compte', 'comptes')}</p>
      ${etat.comptes.length ? html`<ul class="divide-y divide-slate-100">${etat.comptes.map((c) => html`<li><button type="button" data-id="${c.id}" class="flex w-full items-center gap-3.5 px-5 py-3.5 text-left transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
        ${avatar(c.nom, c.prenom)}<span class="min-w-0 flex-1"><span class="block truncate font-semibold">${nomComplet(c)}</span><span class="block truncate text-sm text-slate-500">${c.email}</span>
          ${etat.role === 'section' ? html`<span class="mt-1 flex flex-wrap gap-1.5">${etat.sections.filter((s) => s.responsables.some((r) => r.id === c.id)).map((s) => chip(s.code, 'bleu'))}</span>` : ''}</span>
        ${chipStatut(c.statut)}</button></li>`)}</ul>` : etatVide('cle', 'Aucun compte')}</section></div>`);

  const charger = async () => {
    try {
      const [c, s, a] = await Promise.all([lireAvecCache('/comptes', { role: etat.role, limit: 200 }), lireAvecCache('/presence/sections'), lireAvecCache('/presence/professeurs/affectations')]);
      Object.assign(etat, { comptes: c.data.items, total: c.data.total, sections: s.data, affectations: a.data, depuisCache: c.depuisCache, date: c.date });
      dessiner();
    } catch (e) { monter(zone, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`); }
  };
  racine.querySelector('#role').addEventListener('change', (e) => {
    etat.role = e.target.value; racine.querySelector('#bouton-nouveau').classList.toggle('hidden', etat.role === 'professeur'); charger();
  });
  racine.addEventListener('click', (e) => {
    if (e.target.closest('[data-action="nouveau"]')) return ouvrirNouveauCompte({ sections: etat.sections, onChange: charger });
    const b = e.target.closest('[data-id]');
    if (!b) return;
    const compte = etat.comptes.find((c) => c.id === b.dataset.id);
    if (etat.role === 'professeur') ouvrirProfesseur(compte, { sections: etat.sections, affectations: etat.affectations, onChange: charger, mode: 'admin' });
    else ouvrirCompte(compte, { sections: etat.sections, onChange: charger });
  });
  await charger();
}
