/* Professeur : une séance. À lancer → QR + code → compteur en direct, appel manuel → validation de la liste. */
import { api } from '../api.js';
import { naviguer } from '../router.js';
import { deuxEtapes } from '../sheets-gestion.js';
import { STATUTS_PRESENCE, chipPresence, chipSeance } from '../prof.js';
import { BTN_DANGER, BTN_PETIT, BTN_PRIMAIRE, BTN_SECONDAIRE, entetesFeuille, fermerFeuille, html, icon, monter, nomComplet, occupe, ouvrirFeuille, pluriel, raw, toast } from '../ui.js';
import { avatar, barrePresence, codeLisible, couleurSure, etatVide, heure, jourCourt, squelette } from '../widgets.js';

const POLL_MS = 5000;

export async function rendre(racine, { param: id }) {
  if (!id) return naviguer('#/prof');
  const base = `/presence/professeur/seances/${id}`;
  let s = null; let roster = null; let qr = null; let montrerQr = true; let enVol = false;
  monter(racine, squelette(3));
  const erreur = (e) => toast(e.horsLigne ? 'Action impossible hors ligne' : e.message, 'erreur');

  // ------------------------------------------------------------ vues
  const entete = () => html`<section class="rounded-3xl bg-white p-5 shadow-sm md:p-6"><div class="flex items-stretch gap-3.5">
    <span class="w-1.5 shrink-0 rounded-full" style="background:${couleurSure(s.couleur)}"></span>
    <div class="min-w-0 flex-1"><div class="flex items-start justify-between gap-3"><h2 class="text-xl font-extrabold tracking-tight">${s.intitule}</h2>${chipSeance(s.statut)}</div>
      <p class="mt-1 text-sm text-slate-500">${s.code_cours}, ${s.classe_nom}, ${s.section_code}</p>
      <p class="num mt-0.5 text-sm text-slate-500">${jourCourt(s.date_seance)}, de ${heure(s.heure_debut_prevue)} à ${heure(s.heure_fin_prevue)}</p></div></div></section>`;

  const blocQr = () => (s.statut !== 'ouverte' ? '' : (montrerQr && qr
    ? html`<section class="rounded-3xl bg-white p-5 text-center shadow-sm md:p-6">
        <div class="mx-auto w-full max-w-[17rem] [&>svg]:h-auto [&>svg]:w-full" aria-label="QR code de la séance">${raw(qr)}</div>
        <p class="mt-4 text-sm font-medium text-slate-500">Code de la séance</p>
        <p class="num text-4xl font-extrabold tracking-[.18em]" aria-label="Code ${s.code_pointage}">${codeLisible(s.code_pointage)}</p>
        <button type="button" data-action="qr" class="${BTN_PETIT} mt-4 bg-slate-100 text-slate-700 hover:bg-slate-200">Masquer le QR code</button></section>`
    : html`<section class="flex items-center justify-between gap-4 rounded-3xl bg-white p-5 shadow-sm"><div><p class="text-sm font-medium text-slate-500">Code de la séance</p>
        <p class="num text-2xl font-extrabold tracking-[.18em]">${codeLisible(s.code_pointage)}</p></div>
        ${qr ? html`<button type="button" data-action="qr" class="${BTN_PETIT} bg-slate-100 text-slate-700 hover:bg-slate-200">Afficher le QR code</button>` : ''}</section>`));

  const compteur = () => (!roster ? '' : html`<section class="rounded-3xl bg-white p-5 shadow-sm md:p-6"><div class="flex items-end justify-between gap-4">
    <div><p class="text-sm font-medium text-slate-500">${s.statut === 'cloturee' ? 'Présents à la validation' : 'Présents'}</p>
      <p class="num mt-1 text-4xl font-extrabold tracking-tight">${roster.presents}<span class="ml-1.5 text-xl font-semibold text-slate-400">sur ${roster.total}</span></p></div></div>
    <div class="mt-5">${barrePresence(roster.presents, roster.total, { grand: true })}</div></section>`);

  const ligne = (l, edition) => html`<li class="flex items-center gap-3 px-4 py-3 md:px-5" data-ligne="${l.etudiant_id}">${avatar(l.nom, l.prenom)}
    <span class="min-w-0 flex-1"><span class="block truncate font-semibold">${nomComplet(l)}</span><span class="mt-1 block">${chipPresence(l.statut)}</span></span>
    ${edition ? html`<span class="flex shrink-0 gap-2">
      <button type="button" data-action="present" data-id="${l.etudiant_id}" aria-label="Marquer ${l.prenom} présent" class="flex h-10 w-10 items-center justify-center rounded-full bg-green-50 text-green-700 transition-all active:scale-90">${icon('check', 'h-5 w-5')}</button>
      <button type="button" data-action="absent" data-id="${l.etudiant_id}" aria-label="Marquer ${l.prenom} absent" class="flex h-10 w-10 items-center justify-center rounded-full bg-red-50 text-red-600 transition-all active:scale-90">${icon('x', 'h-5 w-5')}</button>
      <button type="button" data-action="autre" data-id="${l.etudiant_id}" aria-label="Autre statut pour ${l.prenom}" class="flex h-10 w-10 items-center justify-center rounded-full bg-slate-100 text-slate-600 transition-all active:scale-90">${icon('reglages', 'h-5 w-5')}</button></span>` : ''}</li>`;

  const liste = () => (!roster ? '' : html`<section class="overflow-hidden rounded-3xl bg-white shadow-sm"><p class="num px-5 pb-1 pt-4 text-sm font-semibold text-slate-500 md:px-6">${pluriel(roster.total, 'étudiant', 'étudiants')}</p>
    ${roster.lignes.length ? html`<ul class="divide-y divide-slate-100">${roster.lignes.map((l) => ligne(l, s.statut === 'ouverte'))}</ul>` : etatVide('users', 'Aucun étudiant dans cette classe')}</section>`);

  const dessiner = () => {
    const planifiee = s.statut === 'planifiee';
    monter(racine, html`<div class="space-y-4">${entete()}
      ${planifiee ? html`<div class="grid gap-3 sm:grid-cols-2">
        <button type="button" data-lancer="qr_code" class="${BTN_PRIMAIRE}">${icon('qr', 'h-5 w-5')}Lancer avec le QR code</button>
        <button type="button" data-lancer="manuel" class="${BTN_SECONDAIRE}">Faire l'appel manuel</button></div>` : ''}
      ${s.statut === 'non_lancee' ? html`<section class="flex items-center gap-3.5 rounded-3xl bg-red-50 p-5 text-red-700">${icon('alerte', 'h-6 w-6 shrink-0')}
        <p class="font-semibold">Séance non lancée à l'heure : votre absence a été enregistrée automatiquement.</p></section>` : ''}
      <div id="bloc-qr">${blocQr()}</div>
      <div id="bloc-compteur">${compteur()}</div>
      ${s.statut === 'ouverte' ? html`<button type="button" id="valider" class="${BTN_PRIMAIRE} w-full">Valider la liste</button>` : ''}
      <div id="bloc-liste">${liste()}</div></div>`);
    const v = racine.querySelector('#valider');
    if (v) deuxEtapes(v, 'Confirmer : les non pointés seront absents', valider);
  };
  const majListe = () => {
    const c = racine.querySelector('#bloc-compteur'); const l = racine.querySelector('#bloc-liste');
    if (c) monter(c, compteur()); if (l) monter(l, liste());
  };

  // ------------------------------------------------------------ actions
  async function charger() {
    s = await api.get(base);
    roster = null; qr = null;
    if (s.statut === 'ouverte' || s.statut === 'cloturee') roster = await api.get(`${base}/presences`);
    if (s.statut === 'ouverte') {
      try { qr = await api.texte(`${base}/qr`); } catch { qr = null; }
      montrerQr = s.mode_appel !== 'manuel';
    }
    dessiner();
  }
  async function marquer(etudiantId, statut) {
    try { roster = await api.put(`${base}/presences`, { presences: [{ etudiant_id: etudiantId, statut }] }); majListe(); } catch (e) { erreur(e); }
  }
  async function valider() {
    try {
      const r = await api.post(`${base}/valider`, { presences: [] });
      toast(`${pluriel(r.presents, 'présent', 'présents')}, ${pluriel(r.absents, 'absent', 'absents')}`);
      await charger();
    } catch (e) { erreur(e); }
  }
  function choisir(l) {
    ouvrirFeuille(html`${entetesFeuille(nomComplet(l))}<div class="grid grid-cols-2 gap-3">${STATUTS_PRESENCE.map(([v, libelle]) => html`<button type="button" data-statut="${v}" class="${BTN_SECONDAIRE}">${libelle}</button>`)}</div>`, {
      onMonte: (sec) => sec.querySelectorAll('[data-statut]').forEach((b) => b.addEventListener('click', () => { fermerFeuille(); marquer(l.etudiant_id, b.dataset.statut); })),
    });
  }

  racine.addEventListener('click', async (e) => {
    const lancer = e.target.closest('[data-lancer]');
    if (lancer) {
      return occupe(lancer, async () => {
        try { await api.post(`${base}/lancer`, { mode_appel: lancer.dataset.lancer }); await charger(); } catch (err) { erreur(err); }
      });
    }
    const b = e.target.closest('[data-action]'); if (!b) return;
    if (b.dataset.action === 'qr') { montrerQr = !montrerQr; monter(racine.querySelector('#bloc-qr'), blocQr()); return; }
    const l = roster?.lignes.find((x) => x.etudiant_id === b.dataset.id); if (!l) return;
    if (b.dataset.action === 'present') marquer(l.etudiant_id, 'present');
    else if (b.dataset.action === 'absent') marquer(l.etudiant_id, 'absent');
    else choisir(l);
  });

  // Compteur en direct : on relit la liste toutes les 5 secondes tant que la séance est ouverte et la page affichée
  const minuteur = setInterval(async () => {
    if (!racine.isConnected) return clearInterval(minuteur);
    if (s?.statut !== 'ouverte' || enVol) return;
    enVol = true;
    try { roster = await api.get(`${base}/presences`); majListe(); } catch { /* hors ligne : on garde l'affichage */ } finally { enVol = false; }
  }, POLL_MS);

  try { await charger(); } catch (e) {
    monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.statut === 404 ? 'Séance introuvable' : e.horsLigne ? 'Séance indisponible hors ligne' : e.message}</p></div>`);
  }
}
