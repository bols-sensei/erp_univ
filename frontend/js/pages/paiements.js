/* Étudiant : mes frais (tranches payées ou à payer, modalités) et mes reçus. */
import { lireAvecCache } from '../api.js';
import { chip, dateCourte, html, icon, monter } from '../ui.js';
import { bandeauHorsLigne, dateFr, etatVide, squelette } from '../widgets.js';
import { chipRecu, titreLigne, usd } from '../argent.js';

const etatTranche = (t) => (t.statut === 'paye' ? chip('Payée', 'vert') : t.statut === 'bloque' ? chip(`Après la tranche ${t.numero - 1}`, 'gris') : (t.en_retard ? chip('En retard', 'rouge') : chip('À payer', 'orange')));

export async function rendre(racine) {
  monter(racine, squelette(3));
  const r = await lireAvecCache('/paiements/moi');
  const m = r.data;
  const carte = (l) => html`<section class="space-y-3 rounded-3xl bg-white p-5 shadow-sm md:p-6">
    <div class="flex items-start justify-between gap-3"><h3 class="font-bold tracking-tight">${titreLigne(l)}</h3>${l.montant_libre ? '' : (l.solde ? chip('Soldé', 'vert') : chip(`Reste ${usd(l.reste)}`, 'orange'))}</div>
    ${l.modalites ? html`<p class="whitespace-pre-line text-sm text-slate-500">${l.modalites}</p>` : ''}
    ${l.montant_libre ? html`<p class="text-sm text-slate-600">Montant variable, à régler à la caisse.${Number(l.paye) ? ` Déjà payé : ${usd(l.paye)}.` : ''}</p>`
      : html`<ul class="divide-y divide-slate-100 rounded-2xl border border-slate-100">${l.tranches.map((t) => html`<li class="flex items-center gap-3 px-4 py-3">
        <span class="min-w-0 flex-1"><span class="block font-semibold">${l.tranches.length > 1 ? `Tranche ${t.numero}` : 'Paiement unique'}</span>
          <span class="block text-xs text-slate-500">${t.date_limite ? `Avant le ${dateFr(t.date_limite)}` : 'Sans date limite'}</span></span>
        <span class="num font-bold">${usd(t.montant)}</span>${etatTranche(t)}</li>`)}</ul>`}</section>`;

  monter(racine, html`<div class="space-y-4">${bandeauHorsLigne(r.date, dateCourte)}
    <section class="space-y-3 rounded-3xl bg-white p-5 shadow-sm md:p-6">
      <div class="flex flex-wrap items-center gap-2"><span class="font-bold tracking-tight">${m.nom_complet}</span>${m.classe_nom ? chip(m.classe_nom, 'bleu') : ''}${m.annee_academique ? chip(m.annee_academique, 'gris') : ''}</div>
      <div class="grid grid-cols-2 gap-3"><div class="rounded-2xl bg-slate-50 px-4 py-3"><p class="text-xs font-medium text-slate-500">Déjà payé</p><p class="num text-xl font-extrabold tracking-tight">${usd(m.total_paye)}</p></div>
        <div class="rounded-2xl ${Number(m.reste) ? 'bg-orange-50' : 'bg-green-50'} px-4 py-3"><p class="text-xs font-medium text-slate-500">Reste à payer</p><p class="num text-xl font-extrabold tracking-tight">${usd(m.reste)}</p></div></div>
      ${m.niveau ? '' : html`<p class="text-sm text-slate-500">Votre classe n'est pas encore rattachée à l'année en cours : les frais n'apparaissent pas encore.</p>`}</section>
    ${m.lignes.map(carte)}
    <section class="overflow-hidden rounded-3xl bg-white shadow-sm"><div class="px-5 pb-2 pt-4 md:px-6"><h2 class="text-lg font-bold tracking-tight">Mes reçus</h2></div>
      ${m.paiements.length ? html`<ul class="divide-y divide-slate-100">${m.paiements.map((p) => html`<li><a href="#/recu/${p.id}" class="flex items-center gap-3.5 px-5 py-3.5 transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
        <span class="min-w-0 flex-1"><span class="flex flex-wrap items-center gap-2"><span class="font-bold tracking-tight ${p.statut === 'annule' ? 'text-slate-400 line-through' : ''}">${p.description}</span>${p.statut === 'annule' ? chipRecu(p.statut) : ''}</span>
          <span class="block truncate text-sm text-slate-500">${p.numero_recu}, ${dateFr(p.date_paiement)}</span></span>
        <span class="num shrink-0 font-bold ${p.statut === 'annule' ? 'text-slate-400' : ''}">${usd(p.montant)}</span><span class="text-slate-300">${icon('chevron', 'h-5 w-5')}</span></a></li>`)}</ul>`
        : etatVide('billet', 'Aucun paiement enregistré')}</section></div>`);
}
