/* Composants d'affichage partagés. */
import { chip, html, icon, initiales, raw } from './ui.js';

/** Rail de quota gradué par dixièmes. Bleu normal, orange à partir de 90 %, rouge quand la classe est complète,
    rayé orange quand la section a débloqué les inscriptions au-delà du quota. */
export function rail(classe, { grand = false, entree = false } = {}) {
  const { quota_actuel: actuel, quota_max: max, quota_debloque: debloque } = classe;
  const pct = max > 0 ? Math.min(100, (actuel / max) * 100) : (actuel > 0 ? 100 : 0);
  const complet = actuel >= max;
  const couleur = debloque && complet ? '' : complet ? 'bg-red-600' : pct >= 90 ? 'bg-orange-500' : 'bg-blue-600';
  return html`<div class="rail ${grand ? 'rail--grand' : ''} ${debloque && complet ? 'rail--debloque' : ''} ${entree ? 'rail--entree' : ''}"
      role="img" aria-label="${actuel} places occupées sur ${max}">
    <div class="rail__remplissage ${couleur}" style="--w:${pct.toFixed(1)}%"></div>
    <div class="rail__graduations"></div></div>`;
}

export const estComplete = (c) => c.quota_actuel >= c.quota_max && !c.quota_debloque;
export const bandeauHorsLigne = (date, formater) => date
  ? html`<p class="flex items-center gap-2 rounded-2xl bg-orange-50 px-4 py-3 text-sm font-semibold text-orange-700">Données enregistrées le ${formater(date)}</p>` : '';
export const squelette = (n = 3) => html`<div class="space-y-4" aria-hidden="true">${raw(Array.from({ length: n }, () =>
  '<div class="h-28 animate-pulse rounded-3xl bg-slate-200/70"></div>').join(''))}</div>`;

/** Couleur issue du serveur : n'est injectée dans un style que si elle est un hexadécimal valide. */
export const couleurSure = (c) => (/^#[0-9a-fA-F]{6}$/.test(c || '') ? c : '#94a3b8');

export const pastille = (couleur) => html`<span class="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style="background:${couleurSure(couleur)}"></span>`;

export const chipStatut = (statut) => ({
  actif: chip('Actif', 'vert'), en_attente: chip('Invitation en attente', 'orange'), desactive: chip('Désactivé', 'gris'),
}[statut] || '');

export const etatVide = (ic, texte) => html`<div class="flex flex-col items-center gap-2 px-6 pb-9 pt-5 text-center">
  <span class="flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-500">${icon(ic, 'h-7 w-7')}</span>
  <p class="font-semibold text-slate-700">${texte}</p></div>`;

export const avatar = (nom, prenom) => html`<span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-blue-50 text-sm font-bold text-blue-700">${initiales(nom, prenom)}</span>`;

/** Carte avec titre et bouton d'action facultatif. */
export const carte = (titre, contenu, action = '') => html`<section class="rounded-3xl bg-white shadow-sm">
  <div class="flex items-center justify-between gap-3 px-5 pb-2 pt-5 md:px-6"><h2 class="text-lg font-bold tracking-tight">${titre}</h2>${action}</div>${contenu}</section>`;

export const boutonRond = (action, libelle, ic = 'plus') => html`<button type="button" data-action="${action}" aria-label="${libelle}" class="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-blue-50 text-blue-600 transition-all active:scale-95">${icon(ic, 'h-5 w-5')}</button>`;

/** Interrupteur accessible (role=switch). L'état est lu/écrit via aria-checked. */
export const interrupteur = (id, libelle, actif = false) => html`<button type="button" id="${id}" role="switch" aria-checked="${String(actif)}"
  class="interrupteur flex w-full items-center justify-between gap-4 rounded-2xl bg-slate-50 px-4 py-3.5 text-left transition-all active:scale-[.98]">
  <span class="font-semibold">${libelle}</span>
  <span class="piste relative h-7 w-12 shrink-0 rounded-full transition-all ${actif ? 'bg-blue-600' : 'bg-slate-300'}"><span class="absolute top-1 h-5 w-5 rounded-full bg-white shadow transition-all" style="left:${actif ? '1.5rem' : '.25rem'}"></span></span></button>`;

export function basculer(el, actif) {
  el.setAttribute('aria-checked', String(actif));
  el.querySelector('.piste').className = `piste relative h-7 w-12 shrink-0 rounded-full transition-all ${actif ? 'bg-blue-600' : 'bg-slate-300'}`;
  el.querySelector('.piste span').style.left = actif ? '1.5rem' : '.25rem';
}
export const estActif = (el) => el.getAttribute('aria-checked') === 'true';

export const JOURS = ['', 'Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche'];
export const heure = (t) => String(t).slice(0, 5);
export const dateFr = (iso) => new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(`${iso}T00:00:00`));

export const jourCourt = (iso) => new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' }).format(new Date(`${iso}T00:00:00`));
export const jourLong = (d = new Date()) => new Intl.DateTimeFormat('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' }).format(d);
/** Jour ISO (1 = lundi … 7 = dimanche) d'une date locale. */
export const jourIso = (d = new Date()) => ((d.getDay() + 6) % 7) + 1;
export const codeLisible = (code) => (code ? `${code.slice(0, 3)} ${code.slice(3)}` : '');

/** Barre graduée de présence (vert) : même instrument que les quotas, mais le plein est une bonne nouvelle. */
export function barrePresence(presents, total, { grand = false } = {}) {
  const pct = total > 0 ? Math.min(100, (presents / total) * 100) : 0;
  return html`<div class="rail ${grand ? 'rail--grand' : ''}" role="img" aria-label="${presents} présents sur ${total}">
    <div class="rail__remplissage bg-green-600" style="--w:${pct.toFixed(1)}%"></div><div class="rail__graduations"></div></div>`;
}
