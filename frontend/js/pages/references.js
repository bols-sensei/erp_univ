/* Base des étudiants : source de la vérification d'identité à l'inscription. Ajout unitaire ou import Excel. */
import { api, lireAvecCache } from '../api.js';
import { ouvrirNouvelleReference } from '../sheets-gestion.js';
import { BTN_PETIT, BTN_PRIMAIRE, BTN_SECONDAIRE, dateCourte, html, icon, monter, nomComplet, occupe, pluriel, toast } from '../ui.js';
import { bandeauHorsLigne, etatVide, squelette } from '../widgets.js';
import { estAdmin } from '../auth.js';
import { selectNatif } from '../ui.js';

const PAGE = 50;

export async function rendre(racine, { utilisateur }) {
  const admin = estAdmin(utilisateur);
  let sections = [];
  try { sections = (await lireAvecCache('/presence/sections')).data; } catch { /* sélecteur vide */ }
  const etat = { q: '', section: sections.length === 1 || !admin ? (sections[0]?.id || '') : '', items: [], total: 0, depuisCache: false, date: null, requete: 0 };
  monter(racine, html`<div class="space-y-4">
    <div class="rounded-3xl bg-white p-4 shadow-sm md:p-5">
      <div class="flex gap-3"><div class="relative min-w-0 flex-1"><span class="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400">${icon('loupe', 'h-5 w-5')}</span>
        <input id="recherche" type="search" placeholder="Rechercher un nom ou un matricule" autocomplete="off" class="block w-full rounded-2xl border border-slate-200 bg-white py-3 pl-12 pr-4 text-base placeholder:text-slate-400 transition-all focus:border-blue-600 focus:outline-none focus:ring-4 focus:ring-blue-600/15"></div>
        <button type="button" data-action="ajouter" class="${BTN_PRIMAIRE} shrink-0 px-4">${icon('plus', 'h-5 w-5')}<span class="hidden sm:inline">Ajouter</span></button></div>
      ${sections.length > 1 || admin ? html`<div class="mt-3">${selectNatif({ id: 'section', options: [...(admin ? [{ valeur: '', libelle: 'Toutes les sections et base globale' }] : []), ...sections.map((x) => ({ valeur: x.id, libelle: `${x.code}, ${x.nom}` }))], valeur: etat.section })}</div>` : ''}
      <div class="mt-3 flex gap-3"><label for="fichier" class="${BTN_SECONDAIRE} flex-1 cursor-pointer">${icon('upload', 'h-5 w-5')}Importer un fichier Excel<input id="fichier" type="file" accept=".xlsx" class="sr-only"></label>
        <button type="button" data-action="modele" class="${BTN_SECONDAIRE} shrink-0 px-4" aria-label="Télécharger le modèle">${icon('document', 'h-5 w-5')}</button></div>
      <p id="retour" role="status" class="mt-3 hidden rounded-2xl px-4 py-3 text-sm font-semibold"></p></div>
    <div id="liste">${squelette(3)}</div></div>`);
  const zone = racine.querySelector('#liste'); const retour = racine.querySelector('#retour');

  const dessiner = () => monter(zone, html`<div class="space-y-3">${bandeauHorsLigne(etat.date, dateCourte)}
    <section class="overflow-hidden rounded-3xl bg-white shadow-sm"><p class="num px-5 pb-1 pt-4 text-sm font-semibold text-slate-500 md:px-6">${pluriel(etat.total, 'étudiant référencé', 'étudiants référencés')}</p>
      ${etat.items.length ? html`<ul class="divide-y divide-slate-100">${etat.items.map((r) => html`<li class="flex items-center gap-3 px-5 py-3 md:px-6"><span class="min-w-0 flex-1"><span class="block truncate font-semibold">${nomComplet(r)}</span>
        <span class="block truncate text-sm text-slate-500">${r.matricule || 'Sans matricule'}</span></span>
        <button type="button" data-action="supprimer" data-id="${r.id}" aria-label="Supprimer" class="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-slate-400 transition-all hover:bg-red-50 hover:text-red-600 active:scale-95">${icon('corbeille', 'h-5 w-5')}</button></li>`)}</ul>` : etatVide('users', 'Aucun étudiant dans la base')}
      ${etat.items.length < etat.total ? html`<div class="p-4"><button type="button" data-action="plus" class="${BTN_PETIT} w-full bg-slate-100 py-3 text-slate-700 hover:bg-slate-200">Afficher plus</button></div>` : ''}</section></div>`);

  const charger = async (ajouter = false) => {
    const mon = ++etat.requete;
    try {
      const r = await lireAvecCache('/presence/references', { q: etat.q, section_id: etat.section, limit: PAGE, offset: ajouter ? etat.items.length : 0 });
      if (mon !== etat.requete) return;
      etat.items = ajouter ? [...etat.items, ...r.data.items] : r.data.items; Object.assign(etat, { total: r.data.total, depuisCache: r.depuisCache, date: r.date });
      dessiner();
    } catch (e) { if (mon === etat.requete) monter(zone, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`); }
  };
  const message = (texte, ton) => { retour.className = `mt-3 rounded-2xl px-4 py-3 text-sm font-semibold ${{ vert: 'bg-green-50 text-green-700', orange: 'bg-orange-50 text-orange-700', rouge: 'bg-red-50 text-red-700' }[ton]}`; retour.textContent = texte; };

  let minuteur;
  racine.querySelector('#recherche').addEventListener('input', (e) => { clearTimeout(minuteur); minuteur = setTimeout(() => { etat.q = e.target.value; charger(); }, 300); });
  racine.querySelector('#section')?.addEventListener('change', (e) => { etat.section = e.target.value; charger(); });
  racine.querySelector('#fichier').addEventListener('change', async (e) => {
    const f = e.target.files[0]; e.target.value = ''; retour.className = 'hidden';
    if (!f) return;
    if (!/\.xlsx$/i.test(f.name)) return message('Ce fichier n\'est pas un classeur Excel (.xlsx)', 'rouge');
    if (f.size > 5 * 1024 * 1024) return message('Le fichier dépasse 5 Mo', 'rouge');
    const corps = new FormData(); if (etat.section) corps.append('section_id', etat.section); corps.append('fichier', f);
    try {
      const r = await api.post('/presence/references/import', corps);
      message(`${r.ajoutes} ajoutés, ${r.ignores} déjà présents${r.erreurs.length ? `, ${r.erreurs.length} lignes en erreur` : ''}`, r.erreurs.length ? 'orange' : 'vert');
      charger();
    } catch (err) { message(err.horsLigne ? 'Import impossible hors ligne' : err.message, 'rouge'); }
  });
  racine.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-action]'); if (!b) return;
    const { action, id } = b.dataset;
    if (action === 'ajouter') ouvrirNouvelleReference({ onChange: charger, sectionId: etat.section });
    else if (action === 'plus') occupe(b, () => charger(true));
    else if (action === 'modele') {
      try {
        const lien = Object.assign(document.createElement('a'), { href: URL.createObjectURL(await api.blob('/presence/references/modele')), download: 'modele-etudiants.xlsx' });
        lien.click(); URL.revokeObjectURL(lien.href);
      } catch (err) { toast(err.horsLigne ? 'Téléchargement impossible hors ligne' : err.message, 'erreur'); }
    } else if (action === 'supprimer') {
      await occupe(b, async () => { try { await api.delete(`/presence/references/${id}`); toast('Étudiant retiré de la base'); await charger(); } catch (err) { toast(err.message, 'erreur'); } });
    }
  });
  await charger();
}
