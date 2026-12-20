/* Reçu de paiement imprimable, avec QR de vérification. Visible par l'étudiant, la caisse, l'administrateur, la section. */
import { api } from '../api.js';
import { API_BASE } from '../config.js';
import { BTN_DANGER, BTN_PRIMAIRE, BTN_SECONDAIRE, champ, chip, dateCourte, entetesFeuille, fermerFeuille, html, icon, monter, occupe, ouvrirFeuille, toast } from '../ui.js';
import { aRole, chipRecu, usd } from '../argent.js';
import { squelette, dateFr } from '../widgets.js';

const couleurs = (p) => (p.session_code ? ['border-green-600', 'text-green-700'] : (p.tranche_numero ? ['border-blue-600', 'text-blue-700'] : ['border-amber-500', 'text-amber-700']));

export async function rendre(racine, { param, utilisateur }) {
  monter(racine, squelette(2));
  const p = await api.get(`/paiements/${param}`);
  const [bord, texte] = couleurs(p);
  const peutAnnuler = p.statut === 'valide' && aRole(utilisateur, 'caissier');   // seul le caissier annule un reçu
  const ligne = (t, v) => (v ? html`<div class="flex justify-between gap-4 py-2.5"><dt class="text-sm text-slate-500">${t}</dt><dd class="text-right font-semibold">${v}</dd></div>` : '');
  monter(racine, html`<div class="space-y-4">
    <div class="no-print flex items-center justify-between gap-2"><button type="button" data-retour class="${BTN_SECONDAIRE} px-4 py-2.5 text-sm"><span class="rotate-180">${icon('chevron', 'h-5 w-5')}</span>Retour</button>
      <button type="button" data-imprimer class="${BTN_PRIMAIRE} px-4 py-2.5 text-sm">${icon('document', 'h-5 w-5')}Imprimer</button></div>
    <article class="recu-feuille relative mx-auto max-w-lg overflow-hidden rounded-3xl border-t-8 ${bord} bg-white p-6 shadow-sm md:p-8">
      ${p.statut === 'annule' ? html`<p class="mb-4 rounded-2xl bg-red-50 px-4 py-3 text-center text-sm font-bold uppercase tracking-wide text-red-700">Reçu annulé${p.motif_annulation ? `, ${p.motif_annulation}` : ''}</p>` : ''}
      <header class="flex items-start justify-between gap-4"><div><p class="text-xs font-bold uppercase tracking-wide text-slate-500">Frais universitaires</p><h2 class="text-2xl font-extrabold tracking-tight">Reçu de paiement</h2></div>
        <div class="text-right"><p class="text-xs text-slate-500">N° de reçu</p><p class="num whitespace-nowrap font-bold">${p.numero_recu}</p></div></header>
      <p class="num mt-6 text-4xl font-extrabold tracking-tight ${texte} ${p.statut === 'annule' ? 'line-through opacity-50' : ''}">${usd(p.montant)}</p>
      <p class="text-slate-600">${p.description}</p>
      <dl class="mt-5 divide-y divide-slate-100 border-t border-slate-100">
        ${ligne('Étudiant', p.etudiant_nom)}${ligne('Classe', p.classe_nom)}${ligne('Frais', p.frais_nom)}${ligne('Session', p.session_code ? (p.session_code === 'S1' ? 'Semestre 1' : 'Semestre 2') : '')}${ligne('Tranche', p.tranche_numero && p.nb_tranches > 1 ? `${p.tranche_numero} sur ${p.nb_tranches}` : '')}${ligne('Année académique', p.annee_academique)}${ligne('Date du paiement', dateFr(p.date_paiement))}
        ${ligne('Référence de transaction', p.reference_transaction)}${ligne('Enregistré par', p.enregistre_par_nom)}</dl>
      <div class="mt-6 flex items-center gap-4 border-t border-slate-100 pt-5"><img src="${API_BASE}/paiements/verification/${p.id}/qr.svg" alt="QR de vérification du reçu" class="h-28 w-28 shrink-0">
        <p class="text-sm text-slate-500">Scanner pour vérifier le reçu.<br><span class="text-xs">Le QR ouvre une page publique qui confirme que ce reçu existe et qu'il est valide.</span></p></div>
    </article>
    ${peutAnnuler ? html`<div class="no-print mx-auto max-w-lg"><button type="button" data-annuler class="${BTN_DANGER} w-full">Annuler ce reçu</button></div>` : ''}</div>`);

  racine.querySelector('[data-retour]').addEventListener('click', () => (history.length > 1 ? history.back() : (location.hash = '#/modules')));
  racine.querySelector('[data-imprimer]').addEventListener('click', () => window.print());
  racine.querySelector('[data-annuler]')?.addEventListener('click', () => {
    const f = ouvrirFeuille(html`${entetesFeuille('Annuler le reçu')}<form id="f" class="space-y-4" novalidate>
      <p class="text-sm text-slate-600">Le reçu ${p.numero_recu} (${usd(p.montant)}) sera marqué « annulé » : il reste visible, mais n'est plus compté. L'étudiant est prévenu.</p>
      ${champ({ id: 'motif', label: 'Motif', requis: true, placeholder: 'Erreur de saisie' })}<button type="submit" class="${BTN_DANGER} w-full">Confirmer l'annulation</button></form>`);
    f.querySelector('#f').addEventListener('submit', async (e) => {
      e.preventDefault();
      const motif = e.target.motif.value.trim();
      if (motif.length < 3) return toast('Indiquez le motif', 'alerte');
      await occupe(e.submitter, async () => {
        try { await api.post(`/paiements/${p.id}/annuler`, { motif }); fermerFeuille(); toast('Reçu annulé'); await rendre(racine, { param, utilisateur }); }
        catch (err) { toast(err.horsLigne ? 'Action impossible hors ligne' : err.message, 'erreur'); }
      });
    });
  });
}
