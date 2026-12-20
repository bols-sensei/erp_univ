/* Professeurs : liste, invitation, affectation aux sections, désactivation. */
import { lireAvecCache } from '../api.js';
import { ouvrirInvitation } from '../sheets.js';
import { ouvrirProfesseur } from '../sheets-gestion.js';
import { BTN_PRIMAIRE, dateCourte, html, icon, monter, nomComplet, pluriel, selectNatif } from '../ui.js';
import { avatar, bandeauHorsLigne, chipStatut, etatVide, pastille, squelette } from '../widgets.js';

const STATUTS = [{ valeur: '', libelle: 'Tous les statuts' }, { valeur: 'actif', libelle: 'Actifs' }, { valeur: 'en_attente', libelle: 'Invitations en attente' }, { valeur: 'desactive', libelle: 'Désactivés' }];

export async function rendre(racine) {
  const etat = { q: '', statut: '', profs: [], total: 0, sections: [], affectations: [], depuisCache: false, date: null, requete: 0 };
  monter(racine, html`<div class="space-y-4">
    <div class="rounded-3xl bg-white p-4 shadow-sm md:p-5">
      <div class="flex gap-3">
        <div class="relative min-w-0 flex-1"><span class="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400">${icon('loupe', 'h-5 w-5')}</span>
          <input id="recherche" type="search" placeholder="Rechercher un professeur" autocomplete="off" class="block w-full rounded-2xl border border-slate-200 bg-white py-3 pl-12 pr-4 text-base placeholder:text-slate-400 transition-all focus:border-blue-600 focus:outline-none focus:ring-4 focus:ring-blue-600/15"></div>
        <button type="button" data-action="inviter" class="${BTN_PRIMAIRE} shrink-0 px-4">${icon('user-plus', 'h-5 w-5')}<span class="hidden sm:inline">Inviter</span></button></div>
      <div class="mt-3">${selectNatif({ id: 'statut', options: STATUTS })}</div></div>
    <div id="liste">${squelette(3)}</div></div>`);
  const zone = racine.querySelector('#liste');

  const dessiner = () => monter(zone, html`<div class="space-y-3">${bandeauHorsLigne(etat.date, dateCourte)}
    <section class="overflow-hidden rounded-3xl bg-white shadow-sm"><p class="num px-5 pb-1 pt-4 text-sm font-semibold text-slate-500 md:px-6">${pluriel(etat.total, 'professeur', 'professeurs')}</p>
      ${etat.profs.length ? html`<ul class="divide-y divide-slate-100">${etat.profs.map((p) => html`<li><button type="button" data-id="${p.id}" class="flex w-full items-center gap-3.5 px-5 py-3.5 text-left transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
        ${avatar(p.nom, p.prenom)}
        <span class="min-w-0 flex-1"><span class="block truncate font-semibold">${nomComplet(p)}</span>
          <span class="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-500">${etat.affectations.filter((a) => a.professeur_id === p.id).map((a) => html`<span class="inline-flex items-center gap-1.5">${pastille(a.couleur)}${a.section_code}</span>`)}
            <span class="hidden truncate md:inline">${p.email}</span></span></span>
        ${chipStatut(p.statut)}</button></li>`)}</ul>` : etatVide('users', 'Aucun professeur')}</section></div>`);

  const charger = async () => {
    const mon = ++etat.requete;
    try {
      const [p, s, a] = await Promise.all([
        lireAvecCache('/presence/professeurs', { q: etat.q, statut: etat.statut, limit: 200 }),
        lireAvecCache('/presence/sections'), lireAvecCache('/presence/professeurs/affectations'),
      ]);
      if (mon !== etat.requete) return;
      Object.assign(etat, { profs: p.data.items, total: p.data.total, sections: s.data, affectations: a.data, depuisCache: p.depuisCache, date: p.date });
      dessiner();
    } catch (e) { if (mon === etat.requete) monter(zone, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`); }
  };

  let minuteur;
  racine.querySelector('#recherche').addEventListener('input', (e) => { clearTimeout(minuteur); minuteur = setTimeout(() => { etat.q = e.target.value; charger(); }, 300); });
  racine.querySelector('#statut').addEventListener('change', (e) => { etat.statut = e.target.value; charger(); });
  racine.addEventListener('click', (e) => {
    if (e.target.closest('[data-action="inviter"]')) return ouvrirInvitation({ onChange: charger });
    const b = e.target.closest('[data-id]');
    if (b) ouvrirProfesseur(etat.profs.find((p) => p.id === b.dataset.id), { sections: etat.sections, affectations: etat.affectations, onChange: charger });
  });
  await charger();
}
