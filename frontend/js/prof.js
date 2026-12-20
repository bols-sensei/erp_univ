/* Aides de l'espace professeur : statuts de séance et bouton central « lancer la séance ». */
import { api } from './api.js';
import { naviguer } from './router.js';
import { chip, toast } from './ui.js';

export const chipSeance = (statut) => ({
  planifiee: chip('À lancer', 'bleu'), ouverte: chip('En cours', 'vert'), cloturee: chip('Clôturée', 'gris'), non_lancee: chip('Non lancée', 'rouge'), annulee: chip('Annulée', 'orange'),
}[statut] || '');

export const STATUTS_PRESENCE = [
  ['present', 'Présent', 'vert'], ['absent', 'Absent', 'rouge'], ['excuse', 'Excusé', 'gris'],
];
export const chipPresence = (statut) => {
  const s = STATUTS_PRESENCE.find((x) => x[0] === (statut === 'retard' ? 'present' : statut));   // anciens « retards » = présents
  return s ? chip(s[1], s[2]) : chip('En attente', 'gris');
};

/** Bouton central : ouvre la séance en cours, sinon la prochaine séance du jour qui n'est pas terminée. */
export async function ouvrirLancement() {
  try {
    const jour = await api.get('/presence/professeur/seances');
    const maintenant = new Date().toTimeString().slice(0, 5);
    const cible = jour.find((s) => s.statut === 'ouverte') || jour.find((s) => s.statut === 'planifiee' && s.heure_fin_prevue.slice(0, 5) > maintenant);
    if (!cible) return toast("Aucune séance à lancer pour le moment", 'alerte');
    naviguer(`#/seance/${cible.id}`);
  } catch (e) { toast(e.horsLigne ? 'Action impossible hors ligne' : e.message, 'erreur'); }
}
