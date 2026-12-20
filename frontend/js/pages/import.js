/* Import Excel d'un planning (cours et horaires d'un semestre pour une classe). */
import { ErreurApi, api, lireAvecCache } from '../api.js';
import { BTN_PETIT, BTN_PRIMAIRE, chip, html, icon, monter, occupe, selectNatif, toast } from '../ui.js';

const TAILLE_MAX = 5 * 1024 * 1024;
const COLONNES = ['Code du cours', 'Intitulé', 'Professeur (e-mail)', 'Jour', 'Début', 'Fin'];

const taille = (o) => (o < 1024 * 1024 ? `${Math.max(1, Math.round(o / 1024))} Ko` : `${(o / 1048576).toFixed(1)} Mo`);

export async function rendre(racine) {
  let classes = [];
  try { classes = (await lireAvecCache('/presence/classes')).data; } catch { /* sélecteur vide */ }
  let fichier = null;

  monter(racine, html`<div class="mx-auto max-w-2xl space-y-4">
    <form id="f-import" class="space-y-5 rounded-3xl bg-white p-5 shadow-sm md:p-6" novalidate>
      <div class="grid gap-4 sm:grid-cols-2">
        ${selectNatif({ id: 'classe', label: 'Classe', options: classes.length ? classes.map((c) => ({ valeur: c.classe_salle_id, libelle: c.nom })) : [{ valeur: '', libelle: 'Aucune classe' }] })}
        ${selectNatif({ id: 'semestre', label: 'Semestre', options: [{ valeur: '1', libelle: 'Semestre 1' }, { valeur: '2', libelle: 'Semestre 2' }] })}
      </div>

      <label for="fichier" id="zone" class="flex cursor-pointer flex-col items-center gap-3 rounded-3xl border-2 border-dashed border-slate-200 bg-slate-50 px-6 py-10 text-center transition-all hover:border-blue-400 hover:bg-blue-50/40 active:scale-[.99]">
        <span class="flex h-14 w-14 items-center justify-center rounded-2xl bg-blue-600 text-white">${icon('upload', 'h-7 w-7')}</span>
        <span id="nom-fichier" class="font-semibold text-slate-700">Choisir un fichier Excel</span>
        <span id="detail-fichier" class="text-sm text-slate-500">.xlsx, 5 Mo maximum</span>
        <input id="fichier" type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" class="sr-only">
      </label>

      <div><div class="mb-2 flex items-center justify-between gap-3"><p class="text-sm font-medium text-slate-700">Colonnes du fichier</p>
          <button type="button" id="modele" class="${BTN_PETIT} bg-slate-100 text-slate-700 hover:bg-slate-200">${icon('document', 'h-4 w-4')}Télécharger le modèle</button></div>
        <div class="flex flex-wrap gap-2">${COLONNES.map((c) => chip(c, 'gris'))}</div></div>

      <p id="retour" role="status" class="hidden rounded-2xl px-4 py-3 text-sm font-semibold"></p>
      <ul id="erreurs" class="hidden space-y-1.5 rounded-2xl bg-slate-50 px-4 py-3 text-sm text-slate-600"></ul>
      <button id="envoyer" type="submit" class="${BTN_PRIMAIRE} w-full" disabled>Importer le planning</button>
    </form></div>`);

  const entree = racine.querySelector('#fichier');
  const envoyer = racine.querySelector('#envoyer');
  const liste = racine.querySelector('#erreurs');
  const retour = racine.querySelector('#retour');
  const montrer = (texte, ton) => {
    const tons = { vert: 'bg-green-50 text-green-700', rouge: 'bg-red-50 text-red-700', orange: 'bg-orange-50 text-orange-700' };
    retour.className = `rounded-2xl px-4 py-3 text-sm font-semibold ${tons[ton]}`;
    retour.textContent = texte;
  };
  const maj = () => { envoyer.disabled = !fichier || !racine.querySelector('#classe').value; };

  entree.addEventListener('change', () => {
    retour.className = 'hidden';
    liste.className = 'hidden';
    const f = entree.files[0];
    fichier = null;
    if (f) {
      if (!/\.xlsx$/i.test(f.name)) montrer('Ce fichier n\'est pas un classeur Excel (.xlsx)', 'rouge');
      else if (f.size > TAILLE_MAX) montrer('Le fichier dépasse 5 Mo', 'rouge');
      else fichier = f;
    }
    racine.querySelector('#nom-fichier').textContent = fichier ? fichier.name : 'Choisir un fichier Excel';
    racine.querySelector('#detail-fichier').textContent = fichier ? taille(fichier.size) : '.xlsx, 5 Mo maximum';
    maj();
  });
  racine.querySelector('#classe').addEventListener('change', maj);

  racine.querySelector('#modele').addEventListener('click', async (e) => {
    await occupe(e.currentTarget, async () => {
      try {
        const lien = Object.assign(document.createElement('a'), { href: URL.createObjectURL(await api.blob('/presence/import-planning/modele')), download: 'modele-planning.xlsx' });
        lien.click(); URL.revokeObjectURL(lien.href);
      } catch (err) { toast(err.horsLigne ? 'Téléchargement impossible hors ligne' : err.message, 'erreur'); }
    });
  });

  racine.querySelector('#f-import').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!fichier) return;
    const corps = new FormData();
    corps.append('classe_salle_id', racine.querySelector('#classe').value);
    corps.append('semestre', racine.querySelector('#semestre').value);
    corps.append('fichier', fichier);
    await occupe(envoyer, async () => {
      try {
        const r = await api.post('/presence/import-planning', corps);
        const ok = r?.nb_lignes_ok ?? 0, ko = r?.nb_lignes_erreur ?? 0;
        montrer(ko ? `${ok} lignes importées, ${ko} en erreur` : `${ok} lignes importées`, ko ? 'orange' : 'vert');
        toast('Import terminé');
        const details = r?.rapport?.erreurs ?? [];
        liste.replaceChildren(...details.slice(0, 8).map((d) => Object.assign(document.createElement('li'), { textContent: `Ligne ${d.ligne} : ${d.message}` })));
        liste.className = details.length ? 'space-y-1.5 rounded-2xl bg-slate-50 px-4 py-3 text-sm text-slate-600' : 'hidden';
      } catch (err) {
        if (err instanceof ErreurApi && (err.statut === 404 || err.statut === 405)) montrer("L'import Excel n'est pas encore disponible sur ce serveur", 'orange');
        else montrer(err.horsLigne ? 'Import impossible hors ligne' : err.message, 'rouge');
      }
    });
  });
}
