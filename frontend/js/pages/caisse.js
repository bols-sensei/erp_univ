/* Caissier : rechercher un étudiant, enregistrer la prochaine tranche d'un frais, voir la caisse du jour. */
import { api } from '../api.js';
import { naviguer } from '../router.js';
import { BTN_PRIMAIRE, champ, chip, entetesFeuille, fermerFeuille, html, icon, monter, occupe, ouvrirFeuille, remplacerFeuille, toast } from '../ui.js';
import { aujourdhuiIso, titreLigne, usd } from '../argent.js';
import { dateFr, etatVide, squelette } from '../widgets.js';

const erreur = (e) => toast(e.horsLigne ? 'Action impossible hors ligne' : e.message, 'erreur');

export async function rendre(racine) {
  monter(racine, squelette(2));
  let resultats = null; let jour = { total: 0, total_valide: '0', items: [] };

  const dessiner = () => {
    const garde = racine.querySelector('#q')?.value ?? '';
    monter(racine, html`<div class="space-y-4">
      <section class="space-y-3 rounded-3xl bg-white p-5 shadow-sm md:p-6"><h2 class="text-lg font-bold tracking-tight">Nouveau paiement</h2>
        <div class="relative"><input id="q" type="search" value="${garde}" placeholder="Nom ou e-mail de l'étudiant" autocomplete="off" aria-label="Rechercher un étudiant"
          class="block w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 pl-11 text-base placeholder:text-slate-400 focus:border-blue-600 focus:outline-none focus:ring-4 focus:ring-blue-600/15">
          <span class="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">${icon('users', 'h-5 w-5')}</span></div>
        ${resultats === null ? '' : (resultats.length ? html`<ul class="divide-y divide-slate-100 overflow-hidden rounded-2xl border border-slate-100">${resultats.map((e, i) => html`<li><button type="button" data-etu="${i}" class="flex w-full items-center gap-3 px-4 py-3 text-left transition-all hover:bg-slate-50 active:scale-[.99]">
          <span class="min-w-0 flex-1"><span class="block truncate font-bold tracking-tight">${e.nom_complet}</span><span class="block truncate text-sm text-slate-500">${e.classe_nom || 'Sans classe cette année'}${e.section_code ? `, ${e.section_code}` : ''}</span></span>
          ${e.niveau ? chip(e.niveau, 'bleu') : chip('Sans niveau', 'gris')}<span class="text-slate-300">${icon('chevron', 'h-5 w-5')}</span></button></li>`)}</ul>`
          : html`<p class="px-1 text-sm text-slate-500">Aucun étudiant trouvé.</p>`)}</section>
      <section class="overflow-hidden rounded-3xl bg-white shadow-sm"><div class="flex items-baseline justify-between px-5 pb-2 pt-4 md:px-6"><h2 class="text-lg font-bold tracking-tight">Caisse du jour</h2>
        <span class="num text-xl font-extrabold tracking-tight">${usd(jour.total_valide)}</span></div>
        ${jour.items.length ? html`<ul class="divide-y divide-slate-100">${jour.items.map((p) => html`<li><a href="#/recu/${p.id}" class="flex items-center gap-3 px-5 py-3 transition-all hover:bg-slate-50 md:px-6">
          <span class="min-w-0 flex-1"><span class="block truncate font-semibold ${p.statut === 'annule' ? 'text-slate-400 line-through' : ''}">${p.etudiant_nom}</span><span class="block truncate text-sm text-slate-500">${p.numero_recu}, ${p.description}</span></span>
          <span class="num shrink-0 font-bold ${p.statut === 'annule' ? 'text-slate-400' : ''}">${usd(p.montant)}</span></a></li>`)}</ul>` : etatVide('billet', "Aucun paiement aujourd'hui")}</section></div>`);
    const q = racine.querySelector('#q'); if (garde) { q.focus(); q.setSelectionRange(garde.length, garde.length); }
  };

  const chargerJour = async () => {
    try { jour = await api.get('/paiements', { du: aujourdhuiIso(), au: aujourdhuiIso(), limit: 8 }); } catch (e) { if (!e.horsLigne) erreur(e); }
    dessiner();
  };

  let minuteur = null;
  racine.addEventListener('input', (e) => {
    if (e.target.id !== 'q') return;
    clearTimeout(minuteur);
    const texte = e.target.value.trim();
    if (texte.length < 2) { resultats = null; dessiner(); return; }
    minuteur = setTimeout(async () => { try { resultats = await api.get('/paiements/etudiants', { q: texte }); dessiner(); } catch (err) { erreur(err); } }, 300);
  });
  racine.addEventListener('click', (e) => { const b = e.target.closest('[data-etu]'); if (b) ouvrirSituation(resultats[Number(b.dataset.etu)]); });

  // --- 1) les frais de l'étudiant et l'état de chaque tranche
  async function ouvrirSituation(e) {
    let sit;
    try { sit = await api.get(`/paiements/etudiants/${e.utilisateur_id}/situation`); } catch (err) { return erreur(err); }
    const entete = html`<p class="rounded-2xl bg-slate-50 px-4 py-3 text-sm"><span class="font-bold">${sit.nom_complet}</span><br><span class="text-slate-500">${sit.classe_nom || 'Sans classe'}${sit.niveau ? `, ${sit.niveau}` : ''}${sit.annee_academique ? `, ${sit.annee_academique}` : ''}</span></p>`;
    const contenu = html`${entetesFeuille('Choisir le frais')}<div class="space-y-3">${entete}
      ${sit.lignes.length ? html`<ul class="space-y-2">${sit.lignes.map((l, i) => html`<li><button type="button" data-ligne="${i}" ${l.solde ? 'disabled' : ''}
        class="flex w-full items-center gap-3 rounded-2xl border border-slate-200 px-4 py-3 text-left transition-all hover:bg-slate-50 active:scale-[.99] disabled:opacity-50">
        <span class="min-w-0 flex-1"><span class="block font-bold tracking-tight">${titreLigne(l)}</span>
          <span class="block text-sm text-slate-500">${l.montant_libre ? 'Montant libre' : (l.solde ? 'Soldé' : `${l.tranches.length > 1 ? `Tranche ${l.prochaine_tranche}/${l.tranches.length}, ` : ''}${usd(l.tranches.find((t) => t.numero === l.prochaine_tranche).montant)}`)}</span></span>
        ${l.solde ? chip('Soldé', 'vert') : (l.tranches.some((t) => t.en_retard) ? chip('En retard', 'rouge') : (l.montant_libre ? chip('Libre', 'gris') : chip(`Reste ${usd(l.reste)}`, 'orange')))}</button></li>`)}</ul>`
        : html`<p class="text-sm text-slate-500">Aucun frais ne concerne cet étudiant. L'administration doit d'abord créer les frais de son niveau.</p>`}</div>`;
    const f = ouvrirFeuille(contenu);
    f.addEventListener('click', (ev) => { const b = ev.target.closest('[data-ligne]'); if (b) confirmer(sit, sit.lignes[Number(b.dataset.ligne)], entete); });
  }

  // --- 2) confirmation : montant imposé (ou libre), date, référence
  function confirmer(sit, l, entete) {
    const tranche = l.montant_libre ? null : l.tranches.find((t) => t.numero === l.prochaine_tranche);
    remplacerFeuille(html`${entetesFeuille('Enregistrer le paiement')}<form id="f" class="space-y-4" novalidate>${entete}
      <div class="rounded-2xl bg-blue-50 px-4 py-3"><p class="font-bold tracking-tight">${titreLigne(l)}</p>
        <p class="text-sm text-slate-600">${tranche ? `${l.tranches.length > 1 ? `Tranche ${tranche.numero} sur ${l.tranches.length}, ` : ''}${usd(tranche.montant)}${tranche.date_limite ? `, avant le ${dateFr(tranche.date_limite)}` : ''}` : 'Montant à saisir'}</p></div>
      ${l.modalites ? html`<p class="whitespace-pre-line text-xs text-slate-500">${l.modalites}</p>` : ''}
      ${l.montant_libre ? html`${champ({ id: 'montant', label: 'Montant payé ($)', inputmode: 'decimal', placeholder: '0.00' })}${champ({ id: 'note', label: 'Précision (facultative)', placeholder: 'Ex. badge' })}` : ''}
      ${champ({ id: 'annee_academique', label: 'Année universitaire', valeur: sit.annee_academique || '', placeholder: '2026-2027' })}
      ${champ({ id: 'date_paiement', label: 'Date du paiement', type: 'date', valeur: aujourdhuiIso(), requis: true })}
      ${champ({ id: 'reference_transaction', label: 'Référence de transaction (facultative)', placeholder: 'Facultatif' })}
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Enregistrer et créer le reçu</button></form>`, (f) => {
      f.querySelector('#date_paiement').max = aujourdhuiIso();
      f.querySelector('#f').addEventListener('submit', async (ev) => {
        ev.preventDefault();
        const v = Object.fromEntries(new FormData(ev.target).entries());
        const corps = { etudiant_id: sit.etudiant_id, frais_id: l.frais_id, session: l.session || null, date_paiement: v.date_paiement,
          annee_academique: v.annee_academique.trim() || null, reference_transaction: v.reference_transaction.trim() || null };
        if (l.montant_libre) {
          const m = Number(String(v.montant).replace(',', '.'));
          if (!(m > 0)) return toast('Indiquez un montant valide', 'alerte');
          corps.montant = m.toFixed(2); corps.note = (v.note || '').trim() || null;
        }
        await occupe(ev.submitter, async () => {
          try { const p = await api.post('/paiements', corps); fermerFeuille(); toast(`Paiement enregistré, reçu ${p.numero_recu}`); naviguer(`#/recu/${p.id}`); }
          catch (err) { erreur(err); }
        });
      });
    });
  }
  await chargerJour();
}
