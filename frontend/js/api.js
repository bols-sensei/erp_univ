/* Couche réseau : fetch + jeton + refresh automatique + copie hors ligne dans IndexedDB. */
import { API_BASE } from './config.js';
import { effacerSession, jetonAcces, rafraichir } from './auth.js';
import { ecrire, lire } from './db.js';
import { signalerReseau } from './ui.js';

export class ErreurApi extends Error {
  constructor(statut, message) { super(message); this.statut = statut; }
  get horsLigne() { return this.statut === 0; }
}

function messageErreur(corps, statut) {
  const d = corps?.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d) && d.length) return d.map((e) => e.msg?.replace(/^Value error, /, '')).filter(Boolean).join(' ; ');
  return `Erreur ${statut}`;
}

function construireUrl(chemin, query) {
  const params = new URLSearchParams();
  Object.entries(query || {}).forEach(([k, v]) => { if (v !== null && v !== undefined && v !== '') params.set(k, v); });
  const qs = params.toString();
  return `${API_BASE}${chemin}${qs ? `?${qs}` : ''}`;
}

async function requete(methode, chemin, { query, corps, essai = true, blob = false, texte = false } = {}) {
  const entetes = {};
  const jeton = jetonAcces();
  if (jeton) entetes.Authorization = `Bearer ${jeton}`;
  let body;
  if (corps instanceof FormData) body = corps;
  else if (corps !== undefined) { entetes['Content-Type'] = 'application/json'; body = JSON.stringify(corps); }

  let rep;
  try {
    rep = await fetch(construireUrl(chemin, query), { method: methode, headers: entetes, body });
    signalerReseau(true);
  } catch {
    signalerReseau(false);
    throw new ErreurApi(0, 'Vous êtes hors ligne');
  }

  if (rep.status === 401 && essai) {
    if (await rafraichir()) return requete(methode, chemin, { query, corps, essai: false, blob, texte });
    effacerSession();
    window.dispatchEvent(new Event('session-expiree'));
    throw new ErreurApi(401, 'Session expirée');
  }
  if (rep.status === 204) return null;
  if (blob && rep.ok) return rep.blob();
  if (texte && rep.ok) return rep.text();
  const donnees = await rep.json().catch(() => null);
  if (!rep.ok) throw new ErreurApi(rep.status, messageErreur(donnees, rep.status));
  return donnees;
}

export const api = {
  get: (chemin, query) => requete('GET', chemin, { query }),
  blob: (chemin, query) => requete('GET', chemin, { query, blob: true }),
  texte: (chemin) => requete('GET', chemin, { texte: true }),
  post: (chemin, corps) => requete('POST', chemin, { corps }),
  patch: (chemin, corps) => requete('PATCH', chemin, { corps }),
  put: (chemin, corps) => requete('PUT', chemin, { corps }),
  delete: (chemin) => requete('DELETE', chemin),
};

/** Lecture avec copie locale : en ligne on met à jour IndexedDB, hors ligne on relit la dernière copie.
    Retourne { data, depuisCache, date }. */
export async function lireAvecCache(chemin, query) {
  const cle = construireUrl(chemin, query);
  try {
    const data = await api.get(chemin, query);
    await ecrire(cle, { data, date: new Date().toISOString() });
    return { data, depuisCache: false, date: null };
  } catch (e) {
    if (e instanceof ErreurApi && e.horsLigne) {
      const copie = await lire(cle);
      if (copie) return { data: copie.data, depuisCache: true, date: copie.date };
    }
    throw e;
  }
}
