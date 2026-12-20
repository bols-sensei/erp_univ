/* Historique des paiements (caissier, section, administrateur), filtres, export Excel ; l'administrateur gère le catalogue des frais. */
import { api } from '../api.js';
import { BTN_PRIMAIRE, BTN_SECONDAIRE, champ, html, icon, monter, occupe, pluriel, selectNatif, toast } from '../ui.js';
import { aRole, chipRecu, usd } from '../argent.js';
import { naviguer } from '../router.js';
import { etatVide, squelette, dateFr } from '../widgets.js';

const erreur = (e) => toast(e.horsLigne ? 'Action impossible hors ligne' : e.message, 'erreur');

export async function rendre(racine, { utilisateur }) {
  monter(racine, squelette(2));
  const admin = aRole(utilisateur, 'admin');
  const filtres = { q: '', du: '', au: '', frais_id: '', statut: '' };
  let catalogue = [];
  try { catalogue = await api.get('/paiements/frais'); } catch { /* le filtre par frais sera simplement vide */ }
  let liste = { total: 0, total_valide: '0', items: [] };

  const requete = (offset = 0) => Object.fromEntries(Object.entries({ ...filtres, limit: 50, offset }).filter(([, v]) => v !== ''));
  const dessiner = () => monter(racine, html`<div class="space-y-4">
    <form id="f-filtres" class="space-y-3 rounded-3xl bg-white p-5 shadow-sm md:p-6" novalidate>
      ${champ({ id: 'q', label: 'Recherche', valeur: filtres.q, placeholder: 'Reçu, nom ou référence' })}
      <div class="grid grid-cols-2 gap-3">${champ({ id: 'du', label: 'Du', type: 'date', valeur: filtres.du })}${champ({ id: 'au', label: 'Au', type: 'date', valeur: filtres.au })}</div>
      <div class="grid grid-cols-2 gap-3">${selectNatif({ id: 'frais_id', label: 'Frais', valeur: filtres.frais_id, options: [{ valeur: '', libelle: 'Tous' }, ...catalogue.map((f) => ({ valeur: f.id, libelle: f.nom }))] })}
        ${selectNatif({ id: 'statut', label: 'Statut', valeur: filtres.statut, options: [{ valeur: '', libelle: 'Tous' }, { valeur: 'valide', libelle: 'Valides' }, { valeur: 'annule', libelle: 'Annulés' }] })}</div>
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Filtrer</button></form>
    <section class="overflow-hidden rounded-3xl bg-white shadow-sm">
      <div class="flex flex-wrap items-center justify-between gap-3 px-5 py-4 md:px-6"><div><p class="text-sm font-medium text-slate-500">${pluriel(liste.total, 'reçu', 'reçus')}, valides</p><p class="num text-3xl font-extrabold tracking-tight">${usd(liste.total_valide)}</p></div>
        <div class="flex gap-2"><button type="button" data-export class="${BTN_SECONDAIRE} px-4 py-2.5 text-sm">${icon('document', 'h-5 w-5')}Excel</button>
          ${admin ? html`<button type="button" data-frais class="${BTN_SECONDAIRE} px-4 py-2.5 text-sm">Frais</button>` : ''}</div></div>
      ${liste.items.length ? html`<ul class="divide-y divide-slate-100 border-t border-slate-100">${liste.items.map((p) => html`<li><a href="#/recu/${p.id}" class="flex items-center gap-3 px-5 py-3.5 transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
        <span class="min-w-0 flex-1"><span class="flex flex-wrap items-center gap-2"><span class="truncate font-bold tracking-tight ${p.statut === 'annule' ? 'text-slate-400 line-through' : ''}">${p.etudiant_nom}</span>${p.statut === 'annule' ? chipRecu(p.statut) : ''}</span>
          <span class="block truncate text-sm text-slate-500">${p.numero_recu}, ${p.description}, ${dateFr(p.date_paiement)}</span></span>
        <span class="num shrink-0 font-bold ${p.statut === 'annule' ? 'text-slate-400' : ''}">${usd(p.montant)}</span></a></li>`)}</ul>
        ${liste.items.length < liste.total ? html`<div class="border-t border-slate-100 p-4"><button type="button" data-plus class="${BTN_SECONDAIRE} w-full">Voir plus</button></div>` : ''}`
        : etatVide('billet', 'Aucun paiement')}</section></div>`);

  const charger = async (ajouter = false) => {
    try {
      const r = await api.get('/paiements', requete(ajouter ? liste.items.length : 0));
      liste = ajouter ? { ...r, items: [...liste.items, ...r.items] } : r;
      dessiner();
    } catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.horsLigne ? 'Historique indisponible hors ligne' : e.message}</p></div>`); }
  };

  racine.addEventListener('submit', async (e) => {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(e.target).entries());
    if (v.du && v.au && v.du > v.au) return toast('La date de début suit la date de fin', 'alerte');
    Object.assign(filtres, { q: v.q.trim(), du: v.du, au: v.au, frais_id: v.frais_id, statut: v.statut });
    await occupe(e.submitter, () => charger());
  });
  racine.addEventListener('click', async (e) => {
    if (e.target.closest('[data-plus]')) return charger(true);
    const ex = e.target.closest('[data-export]');
    if (ex) {
      return occupe(ex, async () => {
        try {
          const { limit, offset, ...sans } = requete();
          const fichier = await api.blob('/paiements/export', sans);
          const lien = document.createElement('a'); lien.href = URL.createObjectURL(fichier); lien.download = 'paiements.xlsx';
          document.body.append(lien); lien.click(); lien.remove(); setTimeout(() => URL.revokeObjectURL(lien.href), 10000);
        } catch (err) { erreur(err); }
      });
    }
    if (e.target.closest('[data-frais]')) naviguer('#/frais');
  });

  await charger();
}
