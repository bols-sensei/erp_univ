/* Administration : catalogue des frais (nom, modalités, niveaux, périodicité, tranches de montant fixé). */
import { api } from '../api.js';
import { BTN_DANGER, BTN_PRIMAIRE, champ, chip, entetesFeuille, fermerFeuille, html, icon, monter, occupe, ouvrirFeuille, selectNatif, toast } from '../ui.js';
import { PERIODICITES, usd } from '../argent.js';
import { dateFr, etatVide, squelette } from '../widgets.js';

const erreur = (e) => toast(e.horsLigne ? 'Action impossible hors ligne' : e.message, 'erreur');
const MAX_TRANCHES = 4;

export async function rendre(racine) {
  monter(racine, squelette(3));
  let liste = [];

  const dessiner = () => monter(racine, html`<div class="space-y-4">
    <button type="button" data-nouveau class="${BTN_PRIMAIRE} w-full">${icon('plus', 'h-5 w-5')}Créer un frais</button>
    ${liste.length ? liste.map((f, i) => html`<button type="button" data-frais="${i}" class="block w-full rounded-3xl bg-white p-5 text-left shadow-sm transition-all hover:shadow-md active:scale-[.99] md:p-6">
      <div class="flex flex-wrap items-center gap-2"><span class="font-bold tracking-tight">${f.nom}</span>${f.est_actif ? '' : chip('Désactivé', 'gris')}${f.utilise ? chip('Utilisé', 'bleu') : ''}</div>
      <p class="mt-1 text-sm text-slate-500">${f.niveaux.length ? f.niveaux.join(', ') : 'Tous les niveaux'}, ${f.periodicite === 'semestre' ? 'à chaque semestre' : 'une fois par année'}</p>
      <p class="num mt-2 font-bold">${f.montant_libre ? 'Montant libre' : `${f.tranches.map((t) => usd(t.montant)).join(' + ')}${f.tranches.length > 1 ? ` = ${usd(f.total)}` : ''}`}</p>
      ${f.modalites ? html`<p class="mt-2 line-clamp-2 whitespace-pre-line text-sm text-slate-500">${f.modalites}</p>` : ''}</button>`)
      : html`<section class="rounded-3xl bg-white shadow-sm">${etatVide('billet', "Aucun frais : créez le premier pour que le caissier puisse encaisser")}</section>`}</div>`);

  const charger = async () => {
    try { liste = await api.get('/paiements/frais', { tous: true }); dessiner(); }
    catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.horsLigne ? 'Frais indisponibles hors ligne' : e.message}</p></div>`); }
  };

  const ligneTranche = (t = {}, verrouille = false) => html`<div data-tranche class="flex items-end gap-2">
    <div class="min-w-0 flex-1"><label class="mb-1.5 block text-sm font-medium text-slate-700">Montant ($)</label>
      <input data-montant inputmode="decimal" value="${t.montant ? String(Number(t.montant)) : ''}" ${verrouille ? 'disabled' : ''} placeholder="0.00" class="block w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-base focus:border-blue-600 focus:outline-none focus:ring-4 focus:ring-blue-600/15 disabled:bg-slate-50"></div>
    <div class="min-w-0 flex-1"><label class="mb-1.5 block text-sm font-medium text-slate-700">Date limite</label>
      <input data-date type="date" value="${t.date_limite || ''}" class="block w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-base focus:border-blue-600 focus:outline-none focus:ring-4 focus:ring-blue-600/15"></div>
    ${verrouille ? '' : html`<button type="button" data-retirer class="mb-0.5 flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl text-slate-400 transition-all hover:bg-red-50 hover:text-red-600 active:scale-95" aria-label="Retirer la tranche">✕</button>`}</div>`;

  function editeur(f = null) {
    const verrou = Boolean(f?.utilise);   // des reçus existent : montants, tranches et périodicité sont figés
    const niveaux = ['L1', 'L2', 'L3'];
    const feuille = ouvrirFeuille(html`${entetesFeuille(f ? 'Modifier le frais' : 'Créer un frais')}<form id="f" class="space-y-4" novalidate>
      ${verrou ? html`<p class="rounded-2xl bg-blue-50 px-4 py-3 text-sm text-blue-700">Des reçus existent pour ce frais : les montants, les tranches et la périodicité sont figés. Pour les changer, désactivez ce frais et créez-en un nouveau.</p>` : ''}
      ${champ({ id: 'nom', label: 'Nom du frais', valeur: f?.nom || '', requis: true, placeholder: 'Frais académiques L2' })}
      <div><label for="modalites" class="mb-1.5 block text-sm font-medium text-slate-700">Modalités</label>
        <textarea id="modalites" name="modalites" rows="5" placeholder="Toutes les conditions : tranches, échéances, pénalités, pièces à fournir…" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-base outline-none focus:border-blue-600 focus:ring-4 focus:ring-blue-600/15">${f?.modalites || ''}</textarea></div>
      <fieldset><legend class="mb-1.5 text-sm font-medium text-slate-700">Niveaux concernés <span class="font-normal text-slate-400">(aucun coché = tous)</span></legend>
        <div class="flex gap-2">${niveaux.map((n) => html`<label class="flex flex-1 cursor-pointer items-center justify-center gap-2 rounded-2xl border border-slate-200 px-3 py-3 font-semibold has-[:checked]:border-blue-600 has-[:checked]:bg-blue-50 has-[:checked]:text-blue-700">
          <input type="checkbox" name="niveaux" value="${n}" ${f?.niveaux.includes(n) ? 'checked' : ''} class="h-4 w-4 accent-blue-600">${n}</label>`)}</div></fieldset>
      ${selectNatif({ id: 'periodicite', label: 'Périodicité', valeur: f?.periodicite || 'annee', options: Object.entries(PERIODICITES).map(([valeur, libelle]) => ({ valeur, libelle })) })}
      <label class="flex items-center gap-3 rounded-2xl border border-slate-200 px-4 py-3"><input type="checkbox" id="libre" ${f?.montant_libre ? 'checked' : ''} class="h-5 w-5 accent-blue-600">
        <span><span class="block font-semibold">Montant libre</span><span class="block text-xs text-slate-500">Le caissier saisit le montant (autres frais). Pas de tranches.</span></span></label>
      <div id="bloc-tranches" class="space-y-3"><p class="text-sm font-medium text-slate-700">Tranches (dans l'ordre de paiement)</p>
        <div id="tranches" class="space-y-3">${(f?.tranches?.length ? f.tranches : [{}]).map((t) => ligneTranche(t, verrou))}</div>
        ${verrou ? '' : html`<button type="button" data-ajouter class="rounded-2xl border border-dashed border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-600 transition-all hover:bg-slate-50 active:scale-95">+ Ajouter une tranche</button>`}</div>
      <label class="flex items-center gap-3 rounded-2xl border border-slate-200 px-4 py-3"><input type="checkbox" id="actif" ${!f || f.est_actif ? 'checked' : ''} class="h-5 w-5 accent-blue-600"><span class="font-semibold">Frais actif (proposé à la caisse)</span></label>
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Enregistrer</button>
      ${f && !f.utilise ? html`<button type="button" data-supprimer class="${BTN_DANGER} w-full">Supprimer ce frais</button>` : ''}</form>`);

    const libre = feuille.querySelector('#libre'); const bloc = feuille.querySelector('#bloc-tranches'); const zone = feuille.querySelector('#tranches');
    if (verrou) { libre.disabled = true; feuille.querySelector('#periodicite').disabled = true; }
    const majLibre = () => bloc.classList.toggle('hidden', libre.checked); libre.addEventListener('change', majLibre); majLibre();
    feuille.addEventListener('click', (e) => {
      if (e.target.closest('[data-ajouter]')) {
        if (zone.children.length >= MAX_TRANCHES) return toast(`${MAX_TRANCHES} tranches au plus`, 'alerte');
        const tmp = document.createElement('div'); tmp.innerHTML = String(ligneTranche()); zone.append(tmp.firstElementChild);
      }
      const retirer = e.target.closest('[data-retirer]');
      if (retirer) { if (zone.children.length > 1) retirer.closest('[data-tranche]').remove(); else toast('Gardez au moins une tranche', 'alerte'); }
      if (e.target.closest('[data-supprimer]') && window.confirm(`Supprimer le frais « ${f.nom} » ?`)) {
        occupe(e.target.closest('[data-supprimer]'), async () => { try { await api.delete(`/paiements/frais/${f.id}`); fermerFeuille(); toast('Frais supprimé'); await charger(); } catch (err) { erreur(err); } });
      }
    });
    feuille.querySelector('#f').addEventListener('submit', async (e) => {
      e.preventDefault();
      const v = new FormData(e.target);
      const nom = String(v.get('nom')).trim();
      if (nom.length < 3) return toast('Donnez un nom au frais (3 caractères au moins)', 'alerte');
      const tranches = [];
      if (!libre.checked) {
        for (const ligne of zone.querySelectorAll('[data-tranche]')) {
          const montant = Number(String(ligne.querySelector('[data-montant]').value).replace(',', '.'));
          if (!(montant > 0)) return toast('Chaque tranche doit avoir un montant', 'alerte');
          tranches.push({ montant: montant.toFixed(2), date_limite: ligne.querySelector('[data-date]').value || null });
        }
      }
      const corps = { nom, modalites: String(v.get('modalites')).trim(), niveaux: v.getAll('niveaux'), periodicite: feuille.querySelector('#periodicite').value,
        montant_libre: libre.checked, tranches, est_actif: feuille.querySelector('#actif').checked };
      await occupe(e.submitter, async () => {
        try { await (f ? api.put(`/paiements/frais/${f.id}`, corps) : api.post('/paiements/frais', corps)); fermerFeuille(); toast(f ? 'Frais modifié' : 'Frais créé'); await charger(); }
        catch (err) { erreur(err); }
      });
    });
  }

  racine.addEventListener('click', (e) => {
    if (e.target.closest('[data-nouveau]')) return editeur();
    const b = e.target.closest('[data-frais]');
    if (b) editeur(liste[Number(b.dataset.frais)]);
  });
  await charger();
}
