/* Gestion des étudiants : recherche, filtres (classe, statut), confirmation d'identité. */
import { api, lireAvecCache } from '../api.js';
import {
  BTN_PETIT, chip, dateCourte, html, icon, initiales, monter, nomComplet, occupe, pluriel, selectNatif, toast,
} from '../ui.js';
import { bandeauHorsLigne, squelette } from '../widgets.js';

const PAGE = 30;
const STATUTS = [
  { valeur: '', libelle: 'Tous les statuts' },
  { valeur: 'a_verifier', libelle: 'À vérifier' },
  { valeur: 'verifie', libelle: 'Vérifiés' },
];

export async function rendre(racine) {
  const etat = { q: '', classe: '', statut: '', items: [], total: 0, depuisCache: false, date: null, requete: 0 };

  let classes = [];
  try { classes = (await lireAvecCache('/presence/classes')).data; } catch { /* filtres limités si hors ligne sans copie */ }

  monter(racine, html`<div class="space-y-4">
    <div class="rounded-3xl bg-white p-4 shadow-sm md:p-5">
      <div class="relative">
        <span class="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400">${icon('loupe', 'h-5 w-5')}</span>
        <input id="recherche" type="search" placeholder="Rechercher un nom ou un e-mail" autocomplete="off"
          class="block w-full rounded-2xl border border-slate-200 bg-white py-3 pl-12 pr-4 text-base placeholder:text-slate-400 transition-all focus:border-blue-600 focus:outline-none focus:ring-4 focus:ring-blue-600/15">
      </div>
      <div class="mt-3 grid gap-3 sm:grid-cols-2">
        ${selectNatif({ id: 'classe', options: [{ valeur: '', libelle: 'Toutes les classes' }, ...classes.map((c) => ({ valeur: c.classe_salle_id, libelle: c.nom }))] })}
        ${selectNatif({ id: 'statut', options: STATUTS })}
      </div>
    </div>
    <div id="resultats">${squelette(3)}</div></div>`);

  const zone = racine.querySelector('#resultats');

  const dessiner = () => {
    monter(zone, html`<div class="space-y-3">
      ${bandeauHorsLigne(etat.date, dateCourte)}
      <section class="overflow-hidden rounded-3xl bg-white shadow-sm" aria-live="polite">
        <p class="num px-5 pb-1 pt-4 text-sm font-semibold text-slate-500 md:px-6">${pluriel(etat.total, 'étudiant', 'étudiants')}</p>
        ${etat.items.length ? html`<ul class="divide-y divide-slate-100">${etat.items.map(ligne)}</ul>` : html`
          <div class="flex flex-col items-center gap-2 px-6 pb-10 pt-6 text-center">
            <span class="flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-500">${icon('users', 'h-7 w-7')}</span>
            <p class="font-semibold text-slate-700">Aucun étudiant trouvé</p></div>`}
        ${etat.items.length < etat.total ? html`<div class="p-4"><button type="button" data-action="plus" class="${BTN_PETIT} w-full bg-slate-100 py-3 text-slate-700 hover:bg-slate-200">Afficher plus</button></div>` : ''}
      </section></div>`);
  };

  const ligne = (e) => html`<li class="flex items-center gap-3.5 px-5 py-3.5 md:px-6">
    <span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-blue-50 text-sm font-bold text-blue-700">${initiales(e.nom, e.prenom)}</span>
    <div class="min-w-0 flex-1">
      <p class="truncate font-semibold">${nomComplet(e)}</p>
      <p class="truncate text-sm text-slate-500">${e.classe_nom || 'Sans classe'}</p>
      <p class="hidden truncate text-sm text-slate-400 md:block">${e.email}</p>
    </div>
    ${e.est_verifie ? chip('Vérifié', 'vert') : html`
      <div class="flex flex-col items-end gap-2 sm:flex-row sm:items-center">${chip('À vérifier', 'orange')}
        <button type="button" data-action="confirmer" data-id="${e.id}" class="${BTN_PETIT} bg-blue-600 text-white hover:bg-blue-700">Confirmer</button></div>`}
  </li>`;

  const charger = async (ajouter = false) => {
    const mon = ++etat.requete;
    try {
      const r = await lireAvecCache('/etudiants', {
        q: etat.q, classe_id: etat.classe, statut: etat.statut, limit: PAGE, offset: ajouter ? etat.items.length : 0,
      });
      if (mon !== etat.requete) return; // une recherche plus récente est en cours
      etat.items = ajouter ? [...etat.items, ...r.data.items] : r.data.items;
      etat.total = r.data.total; etat.depuisCache = r.depuisCache; etat.date = r.date;
      dessiner();
    } catch (e) {
      if (mon !== etat.requete) return;
      monter(zone, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.horsLigne ? 'Aucune copie hors ligne pour cette recherche' : e.message}</p></div>`);
    }
  };

  let minuteur;
  racine.querySelector('#recherche').addEventListener('input', (e) => {
    clearTimeout(minuteur);
    minuteur = setTimeout(() => { etat.q = e.target.value; charger(); }, 300);
  });
  racine.querySelector('#classe').addEventListener('change', (e) => { etat.classe = e.target.value; charger(); });
  racine.querySelector('#statut').addEventListener('change', (e) => { etat.statut = e.target.value; charger(); });

  zone.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-action]');
    if (!b) return;
    if (b.dataset.action === 'plus') return occupe(b, () => charger(true));
    await occupe(b, async () => {
      try { await api.post(`/etudiants/${b.dataset.id}/verifier`); toast('Identité confirmée'); await charger(); }
      catch (err) { toast(err.horsLigne ? 'Action impossible hors ligne' : err.message, 'erreur'); }
    });
  });

  await charger();
}
