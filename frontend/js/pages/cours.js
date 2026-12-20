/* Cours : liste par classe, création manuelle (alternative à l'import Excel), suppression. */
import { lireAvecCache } from '../api.js';
import { ouvrirCours, ouvrirNouveauCours } from '../sheets-gestion.js';
import { BTN_PRIMAIRE, BTN_SECONDAIRE, chip, dateCourte, html, icon, monter, pluriel, selectNatif } from '../ui.js';
import { JOURS, bandeauHorsLigne, etatVide, heure, squelette } from '../widgets.js';

export async function rendre(racine) {
  let d = { cours: [], classes: [], semestres: [], profs: [], classe: '', depuisCache: false, date: null };
  monter(racine, squelette(3));

  const dessiner = () => monter(racine, html`<div class="space-y-4">
    <div class="rounded-3xl bg-white p-4 shadow-sm md:p-5"><div class="flex gap-3">
      <div class="min-w-0 flex-1">${selectNatif({ id: 'classe', options: [{ valeur: '', libelle: 'Toutes les classes' }, ...d.classes.map((c) => ({ valeur: c.id, libelle: c.nom }))], valeur: d.classe })}</div>
      <button type="button" data-action="nouveau" class="${BTN_PRIMAIRE} shrink-0 px-4">${icon('plus', 'h-5 w-5')}<span class="hidden sm:inline">Nouveau</span></button></div>
      <a href="#/import" class="${BTN_SECONDAIRE} mt-3 w-full">${icon('upload', 'h-5 w-5')}Importer un fichier Excel</a></div>
    ${bandeauHorsLigne(d.date, dateCourte)}
    <section class="overflow-hidden rounded-3xl bg-white shadow-sm"><p class="num px-5 pb-1 pt-4 text-sm font-semibold text-slate-500 md:px-6">${pluriel(d.cours.length, 'cours', 'cours')}</p>
      ${d.cours.length ? html`<ul class="divide-y divide-slate-100">${d.cours.map((c) => html`<li><button type="button" data-id="${c.id}" class="block w-full px-5 py-4 text-left transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
        <span class="flex items-center justify-between gap-3"><span class="min-w-0"><span class="block truncate font-semibold">${c.code}, ${c.intitule}</span>
          <span class="block truncate text-sm text-slate-500">${c.classe_nom}, ${c.professeur_nom || 'sans professeur'}</span></span>${chip(`S${c.semestre_numero}`, 'gris')}</span>
        ${c.creneaux.length ? html`<span class="mt-2 flex flex-wrap gap-1.5">${c.creneaux.map((x) => chip(`${JOURS[x.jour_semaine].slice(0, 3)} ${heure(x.heure_debut)}-${heure(x.heure_fin)}`, 'bleu'))}</span>` : ''}</button></li>`)}</ul>` : etatVide('livre', 'Aucun cours')}</section></div>`);

  const charger = async () => {
    try {
      const [c, cl, an, pr] = await Promise.all([
        lireAvecCache('/presence/cours', { classe_id: d.classe }), lireAvecCache('/presence/classes'), lireAvecCache('/presence/annees'),
        lireAvecCache('/presence/professeurs', { statut: 'actif', limit: 200 }),
      ]);
      d = { ...d, cours: c.data, classes: cl.data, semestres: an.data.find((a) => a.est_courante)?.semestres.sort((x, y) => x.numero - y.numero) || [], profs: pr.data.items, depuisCache: c.depuisCache, date: c.date };
      dessiner();
    } catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`); }
  };
  racine.addEventListener('change', (e) => { if (e.target.id === 'classe') { d.classe = e.target.value; charger(); } });
  racine.addEventListener('click', (e) => {
    if (e.target.closest('[data-action="nouveau"]')) return ouvrirNouveauCours({ classes: d.classes, semestres: d.semestres, professeurs: d.profs, classeId: d.classe, onChange: charger });
    const b = e.target.closest('[data-id]');
    if (b) ouvrirCours(d.cours.find((c) => c.id === b.dataset.id), { onChange: charger });
  });
  await charger();
}
