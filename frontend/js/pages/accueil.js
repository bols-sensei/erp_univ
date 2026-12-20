/* Tableau de bord Section : places occupées, alertes d'inscription, quotas par classe. */
import { api, lireAvecCache } from '../api.js';
import { ouvrirNouvelleClasse, ouvrirQuota } from '../sheets.js';
import {
  BTN_PETIT, BTN_PRIMAIRE, chip, dateCourte, html, icon, monter, nomComplet, occupe, pluriel, tempsRelatif, toast,
} from '../ui.js';
import { bandeauHorsLigne, estComplete, rail, squelette } from '../widgets.js';

let premierAffichage = true; // le remplissage des rails ne s'anime qu'une fois par session

const TYPES = {
  NOM_INCOHERENT: { titre: 'Identité non reconnue', action: 'confirmer', libelle: "Confirmer l'identité" },
  QUOTA_DEPASSE: { titre: 'Quota atteint', action: 'debloquer', libelle: 'Débloquer la classe' },
};

export async function rendre(racine) {
  monter(racine, squelette(3));
  let donnees = { classes: [], alertes: [], depuisCache: false, date: null };

  const charger = async () => {
    try {
      const [c, a] = await Promise.all([
        lireAvecCache('/presence/classes'),
        lireAvecCache('/alertes', { statut: 'en_attente', limit: 100 }),
      ]);
      donnees = { classes: c.data, alertes: a.data, depuisCache: c.depuisCache || a.depuisCache, date: c.date || a.date };
      dessiner();
      premierAffichage = false;
    } catch (e) {
      monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`);
    }
  };

  const dessiner = () => {
    const { classes, alertes } = donnees;
    const occupees = classes.reduce((s, c) => s + c.quota_actuel, 0);
    const places = classes.reduce((s, c) => s + c.quota_max, 0);
    const completes = classes.filter(estComplete).length;
    const global = { quota_actuel: occupees, quota_max: places, quota_debloque: false };

    monter(racine, html`<div class="space-y-4">
      ${bandeauHorsLigne(donnees.date, dateCourte)}
      <section class="rounded-3xl bg-white p-5 shadow-sm md:p-6">
        <div class="flex items-end justify-between gap-4">
          <div><p class="text-sm font-medium text-slate-500">Places occupées</p>
            <p class="num mt-1 text-4xl font-extrabold tracking-tight">${occupees}<span class="ml-1.5 text-xl font-semibold text-slate-400">sur ${places}</span></p></div>
          ${completes ? chip(pluriel(completes, 'classe complète', 'classes complètes'), 'rouge') : ''}
        </div>
        <div class="mt-5">${rail(global, { grand: true, entree: premierAffichage })}</div>
      </section>

      <div class="grid gap-4 lg:grid-cols-2 lg:items-start">
        <section class="rounded-3xl bg-white shadow-sm" aria-labelledby="t-alertes">
          <div class="flex items-center justify-between px-5 pb-2 pt-5 md:px-6">
            <h2 id="t-alertes" class="text-lg font-bold tracking-tight">Alertes</h2>
            ${alertes.length ? chip(String(alertes.length), 'orange') : ''}
          </div>
          ${alertes.length ? html`<ul class="divide-y divide-slate-100">${alertes.map((a) => carteAlerte(a, classes))}</ul>` : html`
            <div class="flex flex-col items-center gap-2 px-6 pb-8 pt-4 text-center text-slate-500">
              <span class="flex h-12 w-12 items-center justify-center rounded-full bg-green-50 text-green-600">${icon('check', 'h-7 w-7')}</span>
              <p class="font-semibold text-slate-700">Aucune alerte en attente</p></div>`}
        </section>

        <section class="rounded-3xl bg-white shadow-sm" aria-labelledby="t-classes">
          <div class="flex items-center justify-between px-5 pb-2 pt-5 md:px-6">
            <h2 id="t-classes" class="text-lg font-bold tracking-tight">Classes</h2>
            <button type="button" data-action="classe" aria-label="Créer une classe" class="flex h-10 w-10 items-center justify-center rounded-full bg-blue-50 text-blue-600 transition-all active:scale-95">${icon('plus', 'h-5 w-5')}</button>
          </div>
          ${classes.length ? html`<ul class="divide-y divide-slate-100">${classes.map((c) => ligneClasse(c))}</ul>` : html`
            <div class="flex flex-col items-center gap-3 px-6 pb-8 pt-4 text-center">
              <span class="flex h-12 w-12 items-center justify-center rounded-full bg-blue-50 text-blue-600">${icon('batiment', 'h-7 w-7')}</span>
              <p class="font-semibold text-slate-700">Aucune classe</p>
              <button type="button" data-action="classe" class="${BTN_PRIMAIRE}">Créer une classe</button></div>`}
        </section>
      </div>

      <!-- Module non développé : il suffit de laisser la classe "hidden" (ou de la basculer via config.js) -->
      <a id="module-caisse" href="#/caisse" class="hidden flex items-center gap-4 rounded-3xl bg-white p-5 shadow-sm transition-all active:scale-[.99]">
        <span class="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-50 text-blue-600">${icon('caisse', 'h-6 w-6')}</span>
        <span class="text-base font-semibold">Caisse</span></a>
    </div>`);
  };

  // ------- actions (délégation d'événements sur la racine de la page)
  racine.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-action]');
    if (!b) return;
    const { action, alerte, classe, utilisateur } = b.dataset;
    if (action === 'classe') return ouvrirNouvelleClasse({ onChange: charger });
    if (action === 'quota') return ouvrirQuota(donnees.classes.find((c) => c.id === classe), { onChange: charger });

    await occupe(b, async () => {
      try {
        if (action === 'confirmer') { await api.post(`/etudiants/${utilisateur}/verifier`); toast('Identité confirmée'); }
        else if (action === 'debloquer') {
          await api.patch(`/classes/${classe}/quota`, { quota_debloque: true });
          await api.post(`/alertes/${alerte}/resoudre`); toast('Classe débloquée');
        } else if (action === 'resoudre') { await api.post(`/alertes/${alerte}/resoudre`); toast('Alerte résolue'); }
        await charger();
      } catch (err) { toast(err.horsLigne ? 'Action impossible hors ligne' : err.message, 'erreur'); }
    });
  });

  const surChangement = () => { if (racine.isConnected) charger(); else window.removeEventListener('donnees-modifiees', surChangement); };
  window.addEventListener('donnees-modifiees', surChangement);

  await charger();

  function carteAlerte(a, classes) {
    const t = TYPES[a.type];
    const d = a.donnees || {};
    const classe = classes.find((c) => c.classe_salle_id === a.classe_salle_id);
    return html`<li class="flex gap-3.5 px-5 py-4 md:px-6">
      <span class="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-orange-50 text-orange-600">${icon('alerte', 'h-6 w-6')}</span>
      <div class="min-w-0 flex-1">
        <p class="font-semibold">${t.titre}</p>
        <p class="truncate text-sm text-slate-600">${nomComplet(d) || d.email}</p>
        <p class="truncate text-sm text-slate-500">${classe ? `${classe.nom}, ` : ''}${tempsRelatif(a.created_at)}</p>
        <div class="mt-3 flex flex-wrap gap-2">
          <button type="button" data-action="${t.action}" data-alerte="${a.id}" data-classe="${a.classe_salle_id || ''}" data-utilisateur="${a.utilisateur_id || ''}"
            class="${BTN_PETIT} bg-blue-600 text-white hover:bg-blue-700">${t.libelle}</button>
          <button type="button" data-action="resoudre" data-alerte="${a.id}" class="${BTN_PETIT} bg-slate-100 text-slate-700 hover:bg-slate-200">Résoudre</button>
        </div>
      </div></li>`;
  }

  function ligneClasse(c) {
    const etat = estComplete(c) ? chip('Complète', 'rouge') : (c.quota_debloque && c.quota_actuel >= c.quota_max ? chip('Débloquée', 'orange') : '');
    return html`<li><button type="button" data-action="quota" data-classe="${c.id}"
      class="block w-full px-5 py-4 text-left transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
      <div class="mb-2.5 flex items-center justify-between gap-3">
        <span class="truncate font-semibold">${c.nom}</span>
        <span class="flex items-center gap-2">${etat}<span class="num text-sm font-semibold text-slate-500">${c.quota_actuel} / ${c.quota_max}</span></span>
      </div>${rail(c)}</button></li>`;
  }
}
