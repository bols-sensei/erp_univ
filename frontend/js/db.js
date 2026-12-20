/* Petit magasin clé/valeur dans IndexedDB : copie locale des dernières données lues (mode hors ligne).
   Si IndexedDB est indisponible (navigation privée…), repli sur une Map en mémoire. */
const NOM = 'erp-presence';
const MAGASIN = 'cache';
const memoire = new Map();
let ouverture = null;

function ouvrir() {
  if (!ouverture) {
    ouverture = new Promise((resolve, reject) => {
      if (typeof indexedDB === 'undefined') return reject(new Error('indexedDB indisponible'));
      const r = indexedDB.open(NOM, 1);
      r.onupgradeneeded = () => r.result.createObjectStore(MAGASIN);
      r.onsuccess = () => resolve(r.result);
      r.onerror = () => reject(r.error);
    });
  }
  return ouverture;
}

async function transaction(mode, action) {
  const db = await ouvrir();
  return new Promise((resolve, reject) => {
    const req = action(db.transaction(MAGASIN, mode).objectStore(MAGASIN));
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function lire(cle) {
  try { return await transaction('readonly', (s) => s.get(cle)); }
  catch { return memoire.get(cle); }
}

export async function ecrire(cle, valeur) {
  memoire.set(cle, valeur);
  try { await transaction('readwrite', (s) => s.put(valeur, cle)); } catch { /* repli mémoire */ }
}

export async function vider() {
  memoire.clear();
  try { await transaction('readwrite', (s) => s.clear()); } catch { /* ignore */ }
}
