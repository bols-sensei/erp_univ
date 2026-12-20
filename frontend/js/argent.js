/* Montants et libellés du module Paiements. */
import { chip } from './ui.js';

export const usd = (v) => `${Number(v).toLocaleString('fr-FR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} $`;
export const SESSIONS = { S1: 'Semestre 1', S2: 'Semestre 2' };
export const PERIODICITES = { annee: 'Une fois par année', semestre: 'À chaque semestre (S1 et S2)' };
export const chipRecu = (statut) => (statut === 'annule' ? chip('Annulé', 'rouge') : chip('Valide', 'vert'));
export const aujourdhuiIso = () => new Date().toLocaleDateString('sv-SE');
export const aRole = (utilisateur, ...codes) => Boolean(utilisateur?.roles?.some((r) => codes.includes(r.code)));
export const titreLigne = (l) => (l.session ? `${l.nom}, ${SESSIONS[l.session]}` : l.nom);
