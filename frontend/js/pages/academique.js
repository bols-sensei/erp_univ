/* Données académiques : année courante et semestres, sections, classes de présence. */
import { lireAvecCache, api } from '../api.js';
import { estAdmin } from '../auth.js';
import { ouvrirNouvelleAnnee, ouvrirNouvelleSection } from '../sheets-gestion.js';
import { ouvrirNouvelleClasse } from '../sheets.js';
import { BTN_PETIT, chip, dateCourte, html, icon, monter, nomComplet, toast } from '../ui.js';
import { bandeauHorsLigne, boutonRond, carte, dateFr, etatVide, squelette } from '../widgets.js';

export async function rendre(racine, { utilisateur }) {
  const admin = estAdmin(utilisateur);
  let d = { annees: [], sections: [], classes: [], depuisCache: false, date: null };
  monter(racine, squelette(3));

  const dessiner = () => {
    const courante = d.annees.find((a) => a.est_courante);
    const autres = d.annees.filter((a) => !a.est_courante);
    monter(racine, html`<div class="space-y-4">${bandeauHorsLigne(d.date, dateCourte)}
      <div class="grid gap-4 lg:grid-cols-2 lg:items-start">
        ${carte('Année académique', html`
          ${courante ? html`<div class="px-5 pb-5 md:px-6"><div class="flex items-center gap-2"><p class="text-2xl font-extrabold tracking-tight">${courante.libelle}</p>${chip('Courante', 'vert')}</div>
            <p class="mt-1 text-sm text-slate-500">Du ${dateFr(courante.date_debut)} au ${dateFr(courante.date_fin)}</p>
            <ul class="mt-4 space-y-2">${[...courante.semestres].sort((a, b) => a.numero - b.numero).map((s) => html`<li class="flex items-center justify-between gap-3 rounded-2xl bg-slate-50 px-4 py-3"><span class="font-semibold">Semestre ${s.numero}</span><span class="num text-sm text-slate-600">${dateFr(s.date_debut)} au ${dateFr(s.date_fin)}</span></li>`)}</ul></div>`
            : etatVide('calendrier', 'Aucune année courante')}
          ${autres.length ? html`<ul class="divide-y divide-slate-100 border-t border-slate-100">${autres.map((a) => html`<li class="flex items-center justify-between gap-3 px-5 py-3.5 md:px-6"><span class="font-semibold">${a.libelle}</span>
            ${admin ? html`<button type="button" data-action="courante" data-id="${a.id}" class="${BTN_PETIT} bg-slate-100 text-slate-700 hover:bg-slate-200">Définir comme courante</button>` : ''}</li>`)}</ul>` : ''}`,
          admin ? boutonRond('annee', 'Nouvelle année') : '')}
        ${carte(admin ? 'Sections' : 'Mes sections', d.sections.length ? html`<ul class="divide-y divide-slate-100">${d.sections.map((s) => html`<li class="px-5 py-3.5 md:px-6"><p class="font-semibold">${s.code} <span class="font-normal text-slate-500">${s.nom}</span></p>
          <p class="mt-0.5 text-sm text-slate-500">${s.responsables.length ? s.responsables.map(nomComplet).join(', ') : 'Aucun responsable'}</p></li>`)}</ul>` : etatVide('academique', 'Aucune section'),
          admin ? boutonRond('section', 'Nouvelle section') : '')}
      </div>
      ${carte('Classes de présence', d.classes.length ? html`<ul class="divide-y divide-slate-100">${d.classes.map((c) => html`<li class="flex items-center justify-between gap-3 px-5 py-3.5 md:px-6"><span class="font-semibold">${c.nom}</span>
        <span class="flex gap-2">${chip(d.sections.find((s) => s.id === c.section_id)?.code || '', 'bleu')}${chip(c.niveau, 'gris')}</span></li>`)}</ul>` : etatVide('batiment', 'Aucune classe rattachée'),
        admin ? '' : boutonRond('classe', 'Nouvelle classe'))}
    </div>`);
  };

  const charger = async () => {
    try {
      const [a, s, c] = await Promise.all([lireAvecCache('/presence/annees'), lireAvecCache('/presence/sections'), lireAvecCache('/presence/classes')]);
      d = { annees: a.data, sections: s.data, classes: c.data, depuisCache: a.depuisCache, date: a.date };
      dessiner();
    } catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`); }
  };
  racine.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-action]'); if (!b) return;
    const { action, id } = b.dataset;
    if (action === 'annee') ouvrirNouvelleAnnee({ onChange: charger });
    else if (action === 'section') ouvrirNouvelleSection({ onChange: charger });
    else if (action === 'classe') ouvrirNouvelleClasse({ onChange: charger });
    else if (action === 'courante') {
      b.disabled = true;
      try { await api.post(`/presence/annees/${id}/courante`); toast('Année courante modifiée'); await charger(); }
      catch (err) { toast(err.horsLigne ? 'Action impossible hors ligne' : err.message, 'erreur'); b.disabled = false; }
    }
  });
  await charger();
}
