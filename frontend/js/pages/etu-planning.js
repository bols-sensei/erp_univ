/* Étudiant : séances des 14 prochains jours de ma classe (annulations, rattrapages et remplaçants visibles). */
import { lireAvecCache } from '../api.js';
import { blocAgenda } from '../agenda.js';
import { dateCourte, html, monter } from '../ui.js';
import { bandeauHorsLigne, squelette } from '../widgets.js';

export async function rendre(racine) {
  monter(racine, squelette(3));
  try {
    const r = await lireAvecCache('/presence/etudiant/agenda');
    monter(racine, html`<div class="space-y-4">${bandeauHorsLigne(r.date, dateCourte)}${blocAgenda(r.data, "Aucune séance prévue pour votre classe dans les 14 prochains jours")}</div>`);
  } catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`); }
}
