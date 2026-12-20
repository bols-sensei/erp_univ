/* Routeur à base de hash (#/accueil) : aucune configuration serveur nécessaire. */
import { espaceDe, estConnecte } from './auth.js';
import { lireAvecCache } from './api.js';
import { $, appliquerModules, html, icon, monter } from './ui.js';

const routes = new Map();
let jeton = 0;
export let utilisateur = null;

export function route(chemin, definition) { routes.set(chemin, definition); }
export const naviguer = (hash) => { if (location.hash === hash) resoudre(); else location.hash = hash; };
export const rafraichirVue = () => resoudre();

export async function chargerUtilisateur() {
  const { data } = await lireAvecCache('/auth/moi');
  utilisateur = data;
  return data;
}

const NAV = {
  section: [['accueil', 'home', 'Accueil', '#/accueil'], ['etudiants', 'users', 'Étudiants', '#/etudiants'], ['gestion', 'reglages', 'Gestion', '#/gestion'], ['compte', 'user', 'Compte', '#/compte']],
  professeur: [['prof', 'home', "Aujourd'hui", '#/prof'], ['planning', 'calendrier', 'Planning', '#/planning'], ['suivi', 'users', 'Suivi', '#/suivi'], ['compte', 'user', 'Compte', '#/compte']],
  etudiant: [['etu', 'home', 'Accueil', '#/etu'], ['mon-planning', 'calendrier', 'Planning', '#/mon-planning'], ['mes-presences', 'document', 'Présences', '#/mes-presences'], ['compte', 'user', 'Compte', '#/compte']],
  caissier: [['caisse', 'billet', 'Caisse', '#/caisse'], ['caisse-historique', 'document', 'Historique', '#/caisse-historique'], ['modules', 'grille', 'Modules', '#/modules'], ['compte', 'user', 'Compte', '#/compte']],
  // Navigation propre à un module, pour un rôle : « rôle:module »
  'etudiant:paiements': [['modules', 'grille', 'Modules', '#/modules'], ['paiements', 'billet', 'Paiements', '#/paiements'], ['etu', 'home', 'Présence', '#/etu'], ['compte', 'user', 'Compte', '#/compte']],
  // Écran d'accueil « Modules » : identique pour tous les rôles
  hub: [['modules', 'grille', 'Modules', '#/modules'], ['notifications', 'cloche', 'Notifications', '#/notifications'], ['annonces', 'document', 'Annonces', '#/annonces'], ['compte', 'user', 'Compte', '#/compte']],
  admin: [['admin', 'home', 'Aperçu', '#/admin'], ['comptes', 'cle', 'Comptes', '#/comptes'], ['structure', 'academique', 'Structure', '#/structure'], ['systeme', 'reglages', 'Système', '#/systeme']],
};
let espaceAffiche = null;
let navAffichee = null;
// Étudiant et professeur arrivent sur l'écran « Modules » ; le caissier n'a qu'un module : directement la caisse
const ACCUEIL = { admin: '#/admin', section: '#/accueil', professeur: '#/modules', etudiant: '#/modules', caissier: '#/caisse' };
const cleNav = (espace, module) => (module === 'hub' ? 'hub' : (module && NAV[`${espace}:${module}`] ? `${espace}:${module}` : espace));
export const espaceCourant = () => espaceAffiche;

/** Dessine la barre de navigation de l'espace (section ou administrateur). */
export function dessinerNavigation(espace = 'section', module = null) {
  const cle = cleNav(espace, module);
  (NAV[cle] || NAV.section).forEach(([id, ic, libelle, href], i) => {
    const a = $(`#nav-${i + 1}`);
    a.dataset.nav = id; a.setAttribute('href', href);
    monter(a, html`${icon(ic, 'h-6 w-6')}<span>${libelle}</span>`);
  });
  const fab = $('#fab');
  const avecFab = !cle.includes(':') && cle !== 'hub';   // pas de bouton central dans un module annexe ni sur l'écran Modules
  fab.classList.toggle('invisible', !avecFab);
  monter(fab, icon(espace === 'professeur' || espace === 'etudiant' ? 'qr' : 'plus', 'h-7 w-7'));
  fab.setAttribute('aria-label', { professeur: 'Lancer la séance', etudiant: 'Pointer ma présence', caissier: 'Nouveau paiement' }[espace] || 'Ajouter');
  espaceAffiche = espace; navAffichee = cle;
  document.body.dataset.espace = espace;
}

function marquerNavigation(groupe) {
  document.querySelectorAll('[data-nav]').forEach((a) => {
    if (a.dataset.nav === groupe) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
}

async function resoudre() {
  const moi = ++jeton;
  const [chemin, requete = ''] = (location.hash.slice(1) || '/accueil').split('?');  // ex. #/activation?jeton=…
  const query = new URLSearchParams(requete);
  const [, base = 'accueil', param] = chemin.split('/');
  const parametree = routes.get(`/${base}`)?.param ? routes.get(`/${base}`) : null;  // ex. #/seance/<id>
  let def = routes.get(chemin) || parametree || routes.get('/accueil');

  if (!def.public && !estConnecte()) { location.hash = '#/connexion'; return; }
  if (def.public && estConnecte() && !def.toujours) { location.hash = '#/accueil'; return; }

  document.body.toggleAttribute('data-public', Boolean(def.public));
  const vue = $('#vue');
  monter(vue, '');
  const racine = document.createElement('div'); // racine neuve : ses écouteurs disparaissent avec elle
  vue.append(racine);

  try {
    if (!def.public) {
      if (!utilisateur) await chargerUtilisateur();
      const espace = espaceDe(utilisateur);
      if (espace === 'autre') def = { titre: 'Espace', charger: () => import('./pages/autre-espace.js') };
      else {
        // Chaque rôle reste dans son espace : l'administrateur n'ouvre pas les écrans de la section et inversement
        if ((chemin === '/accueil' && espace !== 'section') || (def.espace && def.espace !== espace)) { location.hash = ACCUEIL[espace]; return; }
        if (cleNav(espace, def.module) !== navAffichee) dessinerNavigation(espace, def.module);
      }
    }
    $('#titre-page').textContent = def.titre;
    marquerNavigation(def.nav || base);
    const page = await def.charger();
    if (moi !== jeton) return; // une navigation plus récente a pris le relais
    await page.rendre(racine, { utilisateur, param, query });
    appliquerModules();
    window.scrollTo({ top: 0 });
  } catch (e) {
    if (moi !== jeton) return;
    if (e?.statut === 401) return; // gérée par l'événement session-expiree
    monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm">
      <p class="font-semibold text-red-600">${e.message || 'Chargement impossible'}</p>
      <button type="button" data-reessayer class="mt-4 rounded-2xl bg-blue-600 px-5 py-3 font-semibold text-white transition-all active:scale-95">Réessayer</button></div>`);
    racine.querySelector('[data-reessayer]')?.addEventListener('click', resoudre);
  }
}

export function demarrer() {
  window.addEventListener('hashchange', resoudre);
  window.addEventListener('session-expiree', () => { utilisateur = null; espaceAffiche = null; navAffichee = null; location.hash = '#/connexion'; });
  resoudre();
}

export function reinitialiserUtilisateur() { utilisateur = null; espaceAffiche = null; navAffichee = null; }
