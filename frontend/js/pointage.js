/* File d'attente des pointages faits hors ligne (offline-first).
   Un pointage sans réseau est conservé dans IndexedDB puis envoyé dès le retour de la connexion. Le serveur décide :
   si la séance est déjà fermée à l'envoi, le pointage est refusé (l'étudiant en est informé). */
import { api } from './api.js';
import { lire, ecrire } from './db.js';

const CLE = 'file-pointages';

export async function enAttente() { return (await lire(CLE)) || []; }

export async function enfiler(pointage) {
  const file = await enAttente();
  file.push({ ...pointage, enregistre_le: new Date().toISOString() });
  await ecrire(CLE, file);
  return file.length;
}

/** Envoie la file. Retourne un résultat par pointage : { ok, statut? , message? }. Les pointages sans réseau restent en file. */
export async function envoyerFile() {
  const file = await enAttente();
  if (!file.length) return [];
  const restant = []; const resultats = [];
  for (const p of file) {
    try {
      const r = await api.post('/presence/etudiant/pointer', { code: p.code, latitude: p.latitude, longitude: p.longitude, pointe_hors_ligne: true });
      resultats.push({ ok: true, statut: r.statut });
    } catch (e) {
      if (e.horsLigne) restant.push(p);
      else resultats.push({ ok: false, message: e.message });  // refus définitif (séance fermée, hors périmètre, déjà pointé…)
    }
  }
  await ecrire(CLE, restant);
  return resultats;
}
