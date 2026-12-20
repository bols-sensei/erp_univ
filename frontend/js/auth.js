/* Gestion des jetons JWT et de l'utilisateur connecté. */
import { API_BASE } from './config.js';
import { vider } from './db.js';

const CLE_ACCES = 'erp.access';
const CLE_REFRESH = 'erp.refresh';
let rafraichissement = null; // une seule requête de refresh à la fois

export const jetonAcces = () => localStorage.getItem(CLE_ACCES);
export const estConnecte = () => Boolean(localStorage.getItem(CLE_REFRESH));

function sauver({ access_token, refresh_token }) {
  localStorage.setItem(CLE_ACCES, access_token);
  localStorage.setItem(CLE_REFRESH, refresh_token);
}

function message(corps, statut) {
  if (typeof corps?.detail === 'string') return corps.detail;
  if (Array.isArray(corps?.detail)) return 'Vérifiez les champs saisis';
  return statut === 0 ? 'Serveur injoignable' : 'Une erreur est survenue';
}

export async function connexion(email, motDePasse) {
  let rep;
  try {
    rep = await fetch(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ username: email.trim(), password: motDePasse }),
    });
  } catch {
    throw new Error('Connexion impossible : vous êtes hors ligne');
  }
  const corps = await rep.json().catch(() => ({}));
  if (!rep.ok) throw new Error(message(corps, rep.status));
  sauver(corps);
}

/** Échange le refresh token contre un nouveau couple. Retourne true si la session continue. */
export function rafraichir() {
  if (!rafraichissement) {
    rafraichissement = (async () => {
      const refresh = localStorage.getItem(CLE_REFRESH);
      if (!refresh) return false;
      try {
        const rep = await fetch(`${API_BASE}/auth/refresh`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refresh }),
        });
        if (rep.status === 401) { effacerSession(); return false; }
        if (!rep.ok) return false;
        sauver(await rep.json());
        return true;
      } catch { return false; } // hors ligne : on garde la session
    })().finally(() => { rafraichissement = null; });
  }
  return rafraichissement;
}

export function effacerSession() {
  localStorage.removeItem(CLE_ACCES);
  localStorage.removeItem(CLE_REFRESH);
}

export async function deconnexion() {
  const refresh = localStorage.getItem(CLE_REFRESH);
  if (refresh) {
    fetch(`${API_BASE}/auth/logout`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refresh }),
    }).catch(() => {});
  }
  effacerSession();
  await vider(); // on ne laisse aucune donnée locale après la déconnexion
}

export const estSection = (utilisateur) => Boolean(utilisateur?.roles?.some((r) => r.code === 'section'));

export const estAdmin = (utilisateur) => Boolean(utilisateur?.roles?.some((r) => r.code === 'admin'));

/** Espace de travail : l'administrateur a sa console, la section son application ; les rôles ne se remplacent pas. */
export const estProfesseur = (u) => Boolean(u?.roles?.some((r) => r.code === 'professeur'));
export const estEtudiant = (u) => Boolean(u?.roles?.some((r) => r.code === 'etudiant'));
export const estCaissier = (u) => Boolean(u?.roles?.some((r) => r.code === 'caissier'));
export const espaceDe = (u) => (estAdmin(u) ? 'admin' : estSection(u) ? 'section' : estCaissier(u) ? 'caissier' : estProfesseur(u) ? 'professeur' : estEtudiant(u) ? 'etudiant' : 'autre');
