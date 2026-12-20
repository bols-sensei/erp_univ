/* Page PUBLIQUE ouverte par le QR d'un reçu : confirme son existence et sa validité (nom de l'étudiant abrégé). */
import { api } from '../api.js';
import { dateCourte, html, icon, monter } from '../ui.js';
import { usd } from '../argent.js';
import { dateFr } from '../widgets.js';

export async function rendre(racine, { param }) {
  monter(racine, html`<p class="p-6 text-center text-slate-500">Vérification en cours…</p>`);
  try {
    const v = await api.get(`/paiements/verification/${param}`);
    const ligne = (t, x) => html`<div class="flex justify-between gap-4 py-2.5"><dt class="text-sm text-slate-500">${t}</dt><dd class="text-right font-semibold">${x}</dd></div>`;
    monter(racine, html`<div class="mx-auto mt-4 max-w-md space-y-4 md:mt-10">
      <section class="rounded-3xl bg-white p-6 text-center shadow-sm md:p-8">
        <span class="mx-auto flex h-16 w-16 items-center justify-center rounded-full ${v.valide ? 'bg-green-50 text-green-600' : 'bg-red-50 text-red-600'}">${icon(v.valide ? 'check' : 'alerte', 'h-9 w-9')}</span>
        <h2 class="mt-4 text-2xl font-extrabold tracking-tight">${v.valide ? 'Reçu authentique' : 'Reçu annulé'}</h2>
        <p class="mt-1 text-slate-500">${v.valide ? 'Ce paiement est enregistré.' : "Ce reçu a été annulé : il n'est plus valable."}</p>
        <p class="num mt-5 text-3xl font-extrabold tracking-tight ${v.valide ? '' : 'line-through opacity-50'}">${usd(v.montant)}</p></section>
      <dl class="divide-y divide-slate-100 rounded-3xl bg-white px-6 py-2 shadow-sm">${ligne('N° de reçu', v.numero_recu)}${ligne('Étudiant', v.etudiant)}${ligne('Motif', v.description)}${ligne('Année académique', v.annee_academique)}${ligne('Date', dateFr(v.date_paiement))}</dl></div>`);
  } catch (e) {
    monter(racine, html`<div class="mx-auto mt-4 max-w-md rounded-3xl bg-white p-8 text-center shadow-sm md:mt-10"><span class="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-red-50 text-red-600">${icon('alerte', 'h-9 w-9')}</span>
      <h2 class="mt-4 text-2xl font-extrabold tracking-tight">Reçu introuvable</h2><p class="mt-1 text-slate-500">${e.statut === 404 ? "Aucun reçu ne correspond à ce QR code." : (e.horsLigne ? 'Connexion indisponible.' : e.message)}</p></div>`);
  }
}
