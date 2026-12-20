/* Système (administrateur) : paramètres dont le périmètre GPS, sessions actives, journal d'audit, compte. */
import { api, lireAvecCache } from '../api.js';
import { BTN_DANGER, BTN_PETIT, BTN_PRIMAIRE, BTN_SECONDAIRE, chip, champ, dateCourte, html, icon, monter, nomComplet, occupe, pluriel, selectNatif, tempsRelatif, toast } from '../ui.js';
import { avatar, carte, etatVide, squelette } from '../widgets.js';

const ONGLETS = [['parametres', 'Paramètres'], ['sessions', 'Sessions'], ['journal', 'Journal']];
const ACTIONS = [
  { valeur: '', libelle: 'Toutes les actions' }, { valeur: 'compte.', libelle: 'Comptes' }, { valeur: 'section.', libelle: 'Sections' },
  { valeur: 'responsable.', libelle: 'Responsables' }, { valeur: 'annee.', libelle: 'Années' }, { valeur: 'classe.', libelle: 'Classes' },
  { valeur: 'professeur.', libelle: 'Professeurs' }, { valeur: 'parametres.', libelle: 'Paramètres' }, { valeur: 'session.', libelle: 'Sessions' },
];
const LIBELLES = {
  'compte.cree': 'Compte créé', 'compte.desactive': 'Compte désactivé', 'compte.active': 'Compte réactivé', 'compte.modifie': 'Compte modifié',
  'compte.mot_de_passe': 'Mot de passe changé', 'section.creee': 'Section créée', 'responsable.ajoute': 'Responsable ajouté', 'responsable.retire': 'Responsable retiré',
  'annee.creee': 'Année créée', 'annee.courante': 'Année courante changée', 'classe.creee': 'Classe créée', 'quota.modifie': 'Quota modifié',
  'professeur.invite': 'Professeur invité', 'professeur.affecte': 'Professeur affecté', 'professeur.desaffecte': 'Professeur retiré',
  'invitation.renvoyee': 'Invitation renvoyée', 'parametres.modifies': 'Paramètres modifiés', 'session.revoquee': 'Session révoquée',
  'cours.cree': 'Cours créé', 'cours.supprime': 'Cours supprimé', 'identite.confirmee': 'Identité confirmée',
};

export async function rendre(racine, { utilisateur }) {
  let onglet = 'parametres';
  const zone = () => racine.querySelector('#contenu');
  monter(racine, html`<div class="space-y-4">
    <div class="flex items-center gap-3.5 rounded-3xl bg-white p-4 shadow-sm md:p-5">${avatar(utilisateur.nom, utilisateur.prenom)}
      <div class="min-w-0 flex-1"><p class="truncate font-bold">${nomComplet(utilisateur)}</p><p class="truncate text-sm text-slate-500">${utilisateur.email}</p></div>
      <button id="sortir" type="button" class="${BTN_DANGER} px-4" aria-label="Se déconnecter">${icon('sortie', 'h-5 w-5')}<span class="hidden sm:inline">Se déconnecter</span></button></div>
    <div role="tablist" class="grid grid-cols-3 gap-1 rounded-2xl bg-slate-200/70 p-1">${ONGLETS.map(([id, l]) => html`<button type="button" role="tab" data-onglet="${id}" aria-selected="${String(id === onglet)}"
      class="rounded-xl px-3 py-2.5 text-sm font-semibold transition-all active:scale-95 ${id === onglet ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'}">${l}</button>`)}</div>
    <div id="contenu">${squelette(2)}</div></div>`);
  racine.querySelector('#sortir').addEventListener('click', () => window.dispatchEvent(new Event('deconnexion')));

  const marquer = () => racine.querySelectorAll('[data-onglet]').forEach((b) => {
    const actif = b.dataset.onglet === onglet;
    b.setAttribute('aria-selected', String(actif));
    b.className = `rounded-xl px-3 py-2.5 text-sm font-semibold transition-all active:scale-95 ${actif ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'}`;
  });
  racine.addEventListener('click', (e) => { const b = e.target.closest('[data-onglet]'); if (b) { onglet = b.dataset.onglet; marquer(); afficher(); } });

  // ------------------------------------------------------------ Paramètres (dont le périmètre GPS)
  async function parametres() {
    let p;
    try { p = await api.get('/admin/parametres'); } catch (e) { return monter(zone(), html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`); }
    monter(zone(), html`<form id="f-params" class="space-y-4" novalidate>
      ${carte('Périmètre GPS', html`<div class="space-y-4 px-5 pb-5 md:px-6">
        <div class="grid grid-cols-2 gap-3">${champ({ id: 'gps_latitude', label: 'Latitude', type: 'number', valeur: String(p.gps_latitude), inputmode: 'decimal' })}${champ({ id: 'gps_longitude', label: 'Longitude', type: 'number', valeur: String(p.gps_longitude), inputmode: 'decimal' })}</div>
        ${champ({ id: 'gps_rayon_metres', label: 'Rayon autorisé (mètres)', type: 'number', valeur: String(p.gps_rayon_metres), inputmode: 'numeric', min: '10' })}
        <button type="button" id="position" class="${BTN_SECONDAIRE} w-full">${icon('batiment', 'h-5 w-5')}Utiliser ma position actuelle</button></div>`)}
      ${carte('Séances', html`<div class="space-y-3 px-5 pb-5 md:px-6">
        ${champ({ id: 'ouverture_avant_minutes', label: 'Ouverture avant (min)', type: 'number', valeur: String(p.ouverture_avant_minutes), inputmode: 'numeric', min: '0' })}</div>`)}
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Enregistrer les paramètres</button></form>`);
    const f = zone().querySelector('#f-params');
    f.querySelector('#position').addEventListener('click', (e) => {
      if (!navigator.geolocation) return toast('La géolocalisation n\'est pas disponible', 'alerte');
      occupe(e.currentTarget, () => new Promise((res) => navigator.geolocation.getCurrentPosition((pos) => {
        f.querySelector('#gps_latitude').value = pos.coords.latitude.toFixed(6); f.querySelector('#gps_longitude').value = pos.coords.longitude.toFixed(6); toast('Position renseignée'); res();
      }, () => { toast('Position refusée ou indisponible', 'erreur'); res(); }, { enableHighAccuracy: true, timeout: 10000 })));
    });
    f.addEventListener('submit', async (e) => {
      e.preventDefault();
      const n = (id) => Number(f.querySelector(`#${id}`).value);
      const corps = { gps_latitude: n('gps_latitude'), gps_longitude: n('gps_longitude'), gps_rayon_metres: Math.round(n('gps_rayon_metres')), ouverture_avant_minutes: Math.round(n('ouverture_avant_minutes')) };
      if (Object.values(corps).some((v) => !Number.isFinite(v))) return toast('Renseignez toutes les valeurs', 'alerte');
      await occupe(e.submitter, async () => {
        try { await api.put('/admin/parametres', corps); toast('Paramètres enregistrés'); } catch (err) { toast(err.horsLigne ? 'Action impossible hors ligne' : err.message, 'erreur'); }
      });
    });
  }

  // ------------------------------------------------------------ Sessions actives
  async function sessions() {
    const charger = async () => {
      try {
        const liste = await api.get('/admin/sessions');
        monter(zone(), carte('Appareils connectés', liste.length ? html`<ul class="divide-y divide-slate-100">${liste.map((s) => html`<li class="flex items-center gap-3 px-5 py-3.5 md:px-6">
          <span class="min-w-0 flex-1"><span class="block truncate font-semibold">${s.nom}</span>
            <span class="block truncate text-sm text-slate-500">${s.roles.join(', ')}, ${tempsRelatif(s.cree_le)}</span>
            <span class="block truncate text-xs text-slate-400">${s.adresse_ip || ''} ${(s.user_agent || '').slice(0, 60)}</span></span>
          <button type="button" data-session="${s.id}" class="${BTN_PETIT} bg-slate-100 text-slate-700 hover:bg-slate-200">Déconnecter</button></li>`)}</ul>` : etatVide('user', 'Aucune session active')));
      } catch (e) { monter(zone(), html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`); }
    };
    zone().onclick = async (e) => {
      const b = e.target.closest('[data-session]'); if (!b) return;
      await occupe(b, async () => { try { await api.delete(`/admin/sessions/${b.dataset.session}`); toast('Session déconnectée'); await charger(); } catch (err) { toast(err.message, 'erreur'); } });
    };
    await charger();
  }

  // ------------------------------------------------------------ Journal d'audit
  async function journal() {
    const etat = { action: '', items: [], total: 0 };
    monter(zone(), html`<div class="space-y-3"><div class="rounded-3xl bg-white p-4 shadow-sm md:p-5">${selectNatif({ id: 'action', options: ACTIONS })}</div><div id="entrees">${squelette(2)}</div></div>`);
    const entrees = zone().querySelector('#entrees');
    const dessiner = () => monter(entrees, html`<section class="overflow-hidden rounded-3xl bg-white shadow-sm"><p class="num px-5 pb-1 pt-4 text-sm font-semibold text-slate-500 md:px-6">${pluriel(etat.total, 'entrée', 'entrées')}</p>
      ${etat.items.length ? html`<ul class="divide-y divide-slate-100">${etat.items.map((j) => html`<li class="px-5 py-3.5 md:px-6"><div class="flex items-start justify-between gap-3">
        <p class="font-semibold">${LIBELLES[j.action] || j.action}</p><span class="shrink-0 text-xs text-slate-400">${dateCourte(j.created_at)}</span></div>
        <p class="mt-0.5 truncate text-sm text-slate-500">${j.acteur_nom || 'Système'}${j.details ? `, ${Object.values(j.details).map(String).join(' ').slice(0, 80)}` : ''}</p></li>`)}</ul>` : etatVide('document', 'Aucune entrée')}
      ${etat.items.length < etat.total ? html`<div class="p-4"><button type="button" data-plus class="${BTN_PETIT} w-full bg-slate-100 py-3 text-slate-700 hover:bg-slate-200">Afficher plus</button></div>` : ''}</section>`);
    const charger = async (ajouter = false) => {
      try {
        const r = await api.get('/admin/journal', { action: etat.action, limit: 50, offset: ajouter ? etat.items.length : 0 });
        etat.items = ajouter ? [...etat.items, ...r.items] : r.items; etat.total = r.total; dessiner();
      } catch (e) { monter(entrees, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.message}</p></div>`); }
    };
    zone().querySelector('#action').addEventListener('change', (e) => { etat.action = e.target.value; charger(); });
    zone().onclick = (e) => { const b = e.target.closest('[data-plus]'); if (b) occupe(b, () => charger(true)); };
    await charger();
  }

  const afficher = () => { zone().onclick = null; return { parametres, sessions, journal }[onglet](); };
  await afficher();
}
