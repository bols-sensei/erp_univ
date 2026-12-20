/* Feuilles de gestion : comptes (professeurs, section), sections, années, classes, cours, base des étudiants. */
import { api } from './api.js';
import {
  BTN_DANGER, BTN_PRIMAIRE, BTN_SECONDAIRE, chip, champ, dateCourte, entetesFeuille, fermerFeuille, html, icon, nomComplet,
  occupe, ouvrirFeuille, raw, remplacerFeuille, selectNatif, toast,
} from './ui.js';
import { JOURS, basculer, chipStatut, couleurSure, estActif, interrupteur, pastille } from './widgets.js';

const PALETTE = ['#2563EB', '#16A34A', '#EA580C', '#9333EA', '#DB2777', '#0891B2', '#CA8A04', '#4F46E5'];
const valeurs = (form) => Object.fromEntries(new FormData(form).entries());
const erreur = (e) => toast(e.horsLigne ? 'Action impossible hors ligne' : e.message, 'erreur');
const BTN_DANGER_PLEIN = 'inline-flex items-center justify-center gap-2 rounded-2xl bg-red-600 px-5 py-3 text-base font-semibold text-white shadow-sm transition-all active:scale-95';

/** Bouton à confirmation en deux temps : un premier appui arme l'action, le second l'exécute. */
export function deuxEtapes(bouton, libelleConfirmation, action) {
  const classes = bouton.className; const contenu = bouton.innerHTML; let arme = false; let minuteur;
  const reinitialiser = () => { arme = false; bouton.className = classes; bouton.innerHTML = contenu; };
  bouton.addEventListener('click', async () => {
    if (!arme) {
      arme = true; bouton.className = BTN_DANGER_PLEIN + ' w-full'; bouton.textContent = libelleConfirmation;
      minuteur = setTimeout(reinitialiser, 4000); return;
    }
    clearTimeout(minuteur); reinitialiser();
    await occupe(bouton, action);
  });
}

// ------------------------------------------------------------------ Lien d'invitation
export function montrerLien(inv, nom) {
  remplacerFeuille(html`${entetesFeuille('Invitation prête')}
    <div class="space-y-4">
      <div class="flex items-center gap-3 rounded-2xl bg-green-50 p-4 text-green-700">${icon('check', 'h-6 w-6 shrink-0')}
        <p class="text-sm font-semibold">${nom} peut activer son compte jusqu'au ${dateCourte(inv.expire_le)}.</p></div>
      <div><label for="lien" class="mb-1.5 block text-sm font-medium text-slate-700">Lien d'activation</label>
        <input id="lien" readonly value="${inv.lien_activation}" class="block w-full rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700"></div>
      <div class="flex gap-3"><button type="button" id="copier" class="${BTN_PRIMAIRE} flex-1">${icon('copier', 'h-5 w-5')}Copier le lien</button>
        ${navigator.share ? html`<button type="button" id="partager" class="${BTN_SECONDAIRE}" aria-label="Partager">${icon('partager', 'h-5 w-5')}</button>` : ''}</div>
    </div>`, (s) => {
    s.querySelector('#copier').addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(inv.lien_activation); toast('Lien copié'); }
      catch { s.querySelector('#lien').select(); toast('Sélectionnez puis copiez le lien', 'alerte'); }
    });
    s.querySelector('#partager')?.addEventListener('click', () => navigator.share({ title: 'Activation de votre compte', url: inv.lien_activation }).catch(() => {}));
  });
}

// ------------------------------------------------------------------ Professeur (affectations + compte)
/** mode « section » : affectations aux SES sections + renvoi du lien ; mode « admin » : en plus, activation/désactivation du compte. */
export function ouvrirProfesseur(prof, { sections, affectations, onChange, mode = 'section' }) {
  const admin = mode === 'admin';
  const mes = new Map(affectations.filter((a) => a.professeur_id === prof.id).map((a) => [a.section_id, a]));

  const vue = () => html`${entetesFeuille(nomComplet(prof))}
    <div class="space-y-5">
      <div class="flex flex-wrap items-center gap-2"><span class="text-sm text-slate-500">${prof.email}</span>${chipStatut(prof.statut)}</div>
      <div class="space-y-2.5"><p class="text-sm font-medium text-slate-700">Sections</p>
        ${sections.length ? sections.map((s) => html`<div class="space-y-2.5 rounded-2xl bg-slate-50 p-2">
          ${interrupteur(`sec-${s.id}`, `${s.code}`, mes.has(s.id))}
          ${mes.has(s.id) ? html`<div class="flex flex-wrap gap-2 px-2 pb-1.5" role="group" aria-label="Couleur dans l'emploi du temps">
            ${PALETTE.map((c) => html`<button type="button" data-couleur="${c}" data-section="${s.id}" aria-label="Couleur ${c}" aria-pressed="${String(mes.get(s.id).couleur.toUpperCase() === c)}"
              class="h-8 w-8 rounded-full transition-all active:scale-90 ${mes.get(s.id).couleur.toUpperCase() === c ? 'ring-4 ring-slate-300' : ''}" style="background:${c}"></button>`)}</div>` : ''}
        </div>`) : html`<p class="text-sm text-slate-500">Aucune section créée</p>`}</div>
      <div class="space-y-2.5">
        ${prof.statut === 'en_attente' ? html`<button type="button" id="renvoyer" class="${BTN_PRIMAIRE} w-full">Renvoyer l'invitation</button>` : ''}
        ${admin && prof.statut === 'actif' ? html`<button type="button" id="desactiver" class="${BTN_DANGER} w-full">Désactiver le compte</button>` : ''}
        ${admin && prof.statut === 'desactive' ? html`<button type="button" id="reactiver" class="${BTN_PRIMAIRE} w-full">Réactiver le compte</button>` : ''}
      </div></div>`;

  const section = ouvrirFeuille(vue());
  const rendre = () => remplacerFeuille(vue(), brancher);

  async function affecter(sectionId, couleur) {
    try {
      const a = await api.put(`/presence/professeurs/${prof.id}/sections/${sectionId}`, couleur ? { couleur } : {});
      mes.set(sectionId, a); rendre(); onChange?.();
    } catch (e) { erreur(e); }
  }

  function brancher(s) {
    s.querySelectorAll('.interrupteur').forEach((el) => el.addEventListener('click', async () => {
      const id = el.id.slice(4);
      if (estActif(el)) {
        try { await api.delete(`/presence/professeurs/${prof.id}/sections/${id}`); mes.delete(id); rendre(); onChange?.(); } catch (e) { erreur(e); }
      } else affecter(id);
    }));
    s.querySelectorAll('[data-couleur]').forEach((b) => b.addEventListener('click', () => affecter(b.dataset.section, b.dataset.couleur)));
    s.querySelector('#renvoyer')?.addEventListener('click', (e) => occupe(e.currentTarget, async () => {
      try { const inv = await api.post(admin ? `/comptes/${prof.id}/renvoyer-invitation` : `/presence/professeurs/${prof.id}/renvoyer-invitation`); montrerLien(inv, nomComplet(prof)); onChange?.(); } catch (err) { erreur(err); }
    }));
    const changerEtat = (actif, message) => async () => {
      try { Object.assign(prof, await api.patch(`/comptes/${prof.id}/actif`, { est_actif: actif })); toast(message); rendre(); onChange?.(); } catch (e) { erreur(e); }
    };
    const d = s.querySelector('#desactiver'); if (d) deuxEtapes(d, 'Confirmer la désactivation', changerEtat(false, 'Compte désactivé'));
    s.querySelector('#reactiver')?.addEventListener('click', (e) => occupe(e.currentTarget, changerEtat(true, 'Compte réactivé')));
  }
  brancher(section);
}

// ------------------------------------------------------------------ Compte section / admin (administrateur)
export function ouvrirCompte(compte, { sections, onChange }) {
  const responsable = new Set(sections.filter((s) => s.responsables.some((r) => r.id === compte.id)).map((s) => s.id));
  const estSection = compte.roles.includes('section');

  const vue = () => html`${entetesFeuille(nomComplet(compte))}
    <div class="space-y-5">
      <div class="flex flex-wrap items-center gap-2"><span class="text-sm text-slate-500">${compte.email}</span>${chipStatut(compte.statut)}
        ${chip(compte.roles.includes('admin') ? 'Administrateur' : 'Section', 'bleu')}</div>
      ${estSection ? html`<div class="space-y-2.5"><p class="text-sm font-medium text-slate-700">Responsable de</p>
        ${sections.map((s) => interrupteur(`resp-${s.id}`, `${s.code}`, responsable.has(s.id)))}
        ${sections.length ? '' : html`<p class="text-sm text-slate-500">Aucune section créée</p>`}</div>` : ''}
      ${compte.statut === 'en_attente' ? html`<button type="button" id="renvoyer" class="${BTN_PRIMAIRE} w-full">Renvoyer l'invitation</button>` : html`<form id="f-mdp" class="space-y-3" novalidate>
        ${champ({ id: 'mot_de_passe', label: 'Nouveau mot de passe', type: 'password', autocomplete: 'new-password' })}
        <button type="submit" class="${BTN_SECONDAIRE} w-full">${icon('cle', 'h-5 w-5')}Changer le mot de passe</button></form>`}
      ${compte.statut === 'desactive' ? html`<button type="button" id="reactiver" class="${BTN_PRIMAIRE} w-full">Réactiver le compte</button>`
        : html`<button type="button" id="desactiver" class="${BTN_DANGER} w-full">Désactiver le compte</button>`}
    </div>`;

  const section = ouvrirFeuille(vue());
  const rendre = () => remplacerFeuille(vue(), brancher);
  function brancher(s) {
    s.querySelectorAll('.interrupteur').forEach((el) => el.addEventListener('click', async () => {
      const id = el.id.slice(5); const actif = estActif(el);
      try {
        if (actif) { await api.delete(`/presence/sections/${id}/responsables/${compte.id}`); responsable.delete(id); }
        else { await api.put(`/presence/sections/${id}/responsables/${compte.id}`); responsable.add(id); }
        basculer(el, !actif); onChange?.();
      } catch (e) { erreur(e); }
    }));
    s.querySelector('#renvoyer')?.addEventListener('click', (e) => occupe(e.currentTarget, async () => {
      try { montrerLien(await api.post(`/comptes/${compte.id}/renvoyer-invitation`), nomComplet(compte)); onChange?.(); } catch (err) { erreur(err); }
    }));
    s.querySelector('#f-mdp')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const mdp = valeurs(e.target).mot_de_passe;
      if (!mdp) return toast('Saisissez le nouveau mot de passe', 'alerte');
      await occupe(e.submitter, async () => {
        try { await api.post(`/comptes/${compte.id}/mot-de-passe`, { mot_de_passe: mdp }); e.target.reset(); toast('Mot de passe modifié'); } catch (err) { erreur(err); }
      });
    });
    const changer = (actif, message) => async () => {
      try { Object.assign(compte, await api.patch(`/comptes/${compte.id}/actif`, { est_actif: actif })); toast(message); rendre(); onChange?.(); } catch (e) { erreur(e); }
    };
    const d = s.querySelector('#desactiver'); if (d) deuxEtapes(d, 'Confirmer la désactivation', changer(false, 'Compte désactivé'));
    s.querySelector('#reactiver')?.addEventListener('click', (e) => occupe(e.currentTarget, changer(true, 'Compte réactivé')));
  }
  brancher(section);
}

export function ouvrirNouveauCompte({ sections, onChange }) {
  const section = ouvrirFeuille(html`${entetesFeuille('Nouveau compte')}
    <form id="f-compte" class="space-y-4" novalidate>
      ${selectNatif({ id: 'role', label: 'Rôle', options: [{ valeur: 'section', libelle: 'Responsable de section' }, { valeur: 'caissier', libelle: 'Caissier' }, { valeur: 'admin', libelle: 'Administrateur' }] })}
      ${champ({ id: 'prenom', label: 'Prénom', requis: true })}${champ({ id: 'nom', label: 'Nom', requis: true })}
      ${champ({ id: 'postnom', label: 'Post-nom (facultatif)' })}
      ${champ({ id: 'email', label: 'Adresse e-mail', type: 'email', requis: true, inputmode: 'email', autocomplete: 'off' })}
      ${champ({ id: 'mot_de_passe', label: 'Mot de passe (8 caractères minimum, lettres et chiffres)', type: 'password', autocomplete: 'new-password', requis: true })}
      <div id="bloc-sections" class="space-y-2.5">${sections.length ? html`<p class="text-sm font-medium text-slate-700">Responsable de</p>${sections.map((s) => interrupteur(`resp-${s.id}`, s.code, false))}` : ''}</div>
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Créer le compte</button></form>`);
  const bloc = section.querySelector('#bloc-sections');
  section.querySelector('#role').addEventListener('change', (e) => bloc.classList.toggle('hidden', e.target.value !== 'section'));
  section.querySelectorAll('.interrupteur').forEach((el) => el.addEventListener('click', () => basculer(el, !estActif(el))));
  section.querySelector('#f-compte').addEventListener('submit', async (e) => {
    e.preventDefault();
    const v = valeurs(e.target);
    if (!v.prenom.trim() || !v.nom.trim() || !v.email.trim() || !v.mot_de_passe) return toast('Renseignez tous les champs obligatoires', 'alerte');
    await occupe(e.submitter, async () => {
      try {
        const c = await api.post('/comptes', { email: v.email.trim(), nom: v.nom.trim(), prenom: v.prenom.trim(), postnom: v.postnom.trim() || null, mot_de_passe: v.mot_de_passe, role: v.role });
        if (v.role === 'section') {
          for (const el of section.querySelectorAll('.interrupteur')) if (estActif(el)) await api.put(`/presence/sections/${el.id.slice(5)}/responsables/${c.id}`);
        }
        fermerFeuille(); toast('Compte créé'); onChange?.();
      } catch (err) { erreur(err); }
    });
  });
}

// ------------------------------------------------------------------ Menu du bouton central (espace administrateur)
export async function ouvrirAjoutAdmin({ onChange } = {}) {
  const ligne = (id, ic, libelle) => html`<button type="button" data-choix="${id}"
    class="flex w-full items-center gap-4 rounded-2xl bg-slate-50 px-4 py-4 text-left text-base font-semibold transition-all hover:bg-slate-100 active:scale-[.98]">
    <span class="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 text-white">${icon(ic, 'h-6 w-6')}</span>${libelle}</button>`;
  ouvrirFeuille(html`${entetesFeuille('Ajouter')}<div class="space-y-2.5">
    ${ligne('compte', 'cle', 'Nouveau compte')}${ligne('section', 'academique', 'Nouvelle section')}${ligne('annee', 'calendrier', 'Nouvelle année académique')}</div>`, {
    onMonte: (s) => s.querySelectorAll('[data-choix]').forEach((b) => b.addEventListener('click', async () => {
      const choix = b.dataset.choix;
      if (choix === 'section') ouvrirNouvelleSection({ onChange });
      else if (choix === 'annee') ouvrirNouvelleAnnee({ onChange });
      else {
        let sections = [];
        try { sections = (await api.get('/presence/sections')); } catch (e) { erreur(e); return; }
        ouvrirNouveauCompte({ sections, onChange });
      }
    })),
  });
}

// ------------------------------------------------------------------ Sections, années, classes de présence
export function ouvrirNouvelleSection({ onChange }) {
  const s = ouvrirFeuille(html`${entetesFeuille('Nouvelle section')}<form id="f" class="space-y-4" novalidate>
    ${champ({ id: 'code', label: 'Code', placeholder: 'AP', requis: true })}${champ({ id: 'nom', label: 'Nom', placeholder: 'Analyse et programmation', requis: true })}
    <button type="submit" class="${BTN_PRIMAIRE} w-full">Créer la section</button></form>`);
  s.querySelector('#f').addEventListener('submit', async (e) => {
    e.preventDefault(); const v = valeurs(e.target);
    if (!v.code.trim() || !v.nom.trim()) return toast('Indiquez un code et un nom', 'alerte');
    await occupe(e.submitter, async () => {
      try { await api.post('/presence/sections', { code: v.code.trim(), nom: v.nom.trim() }); fermerFeuille(); toast('Section créée'); onChange?.(); } catch (err) { erreur(err); }
    });
  });
}

export function ouvrirNouvelleAnnee({ onChange }) {
  const y = new Date().getFullYear();
  const s = ouvrirFeuille(html`${entetesFeuille('Nouvelle année académique')}<form id="f" class="space-y-4" novalidate>
    ${champ({ id: 'libelle', label: 'Libellé', placeholder: `${y}-${y + 1}`, requis: true })}
    <div class="grid grid-cols-2 gap-3">${champ({ id: 'debut', label: 'Début de l\'année', type: 'date', requis: true })}${champ({ id: 'fin', label: 'Fin de l\'année', type: 'date', requis: true })}</div>
    <p class="text-sm font-medium text-slate-700">Semestre 1</p>
    <div class="grid grid-cols-2 gap-3">${champ({ id: 's1d', label: 'Début', type: 'date', requis: true })}${champ({ id: 's1f', label: 'Fin', type: 'date', requis: true })}</div>
    <p class="text-sm font-medium text-slate-700">Semestre 2</p>
    <div class="grid grid-cols-2 gap-3">${champ({ id: 's2d', label: 'Début', type: 'date', requis: true })}${champ({ id: 's2f', label: 'Fin', type: 'date', requis: true })}</div>
    ${interrupteur('courante', 'Définir comme année courante', true)}
    <button type="submit" class="${BTN_PRIMAIRE} w-full">Créer l'année</button></form>`);
  const sw = s.querySelector('#courante'); sw.addEventListener('click', () => basculer(sw, !estActif(sw)));
  s.querySelector('#f').addEventListener('submit', async (e) => {
    e.preventDefault(); const v = valeurs(e.target);
    if (!/^\d{4}-\d{4}$/.test(v.libelle.trim())) return toast('Le libellé doit ressembler à 2026-2027', 'alerte');
    if (!v.debut || !v.fin || !v.s1d || !v.s1f || !v.s2d || !v.s2f) return toast('Renseignez toutes les dates', 'alerte');
    await occupe(e.submitter, async () => {
      try {
        await api.post('/presence/annees', { libelle: v.libelle.trim(), date_debut: v.debut, date_fin: v.fin, est_courante: estActif(sw),
          semestres: [{ numero: 1, date_debut: v.s1d, date_fin: v.s1f }, { numero: 2, date_debut: v.s2d, date_fin: v.s2f }] });
        fermerFeuille(); toast('Année créée'); onChange?.();
      } catch (err) { erreur(err); }
    });
  });
}

// ------------------------------------------------------------------ Cours (saisie manuelle)
const optionsJours = JOURS.slice(1).map((j, i) => ({ valeur: String(i + 1), libelle: j }));
const ligneCreneau = (jour = '1', debut = '08:00', fin = '10:00') => html`<div class="creneau flex items-end gap-2 rounded-2xl bg-slate-50 p-2.5">
  <div class="min-w-0 flex-1">${selectNatif({ id: `j${Math.random().toString(36).slice(2, 7)}`, options: optionsJours, valeur: jour })}</div>
  <input type="time" value="${debut}" aria-label="Début" class="h-[50px] w-[5.5rem] rounded-2xl border border-slate-200 bg-white px-2 text-base focus:border-blue-600 focus:outline-none focus:ring-4 focus:ring-blue-600/15">
  <input type="time" value="${fin}" aria-label="Fin" class="h-[50px] w-[5.5rem] rounded-2xl border border-slate-200 bg-white px-2 text-base focus:border-blue-600 focus:outline-none focus:ring-4 focus:ring-blue-600/15">
  <button type="button" data-retirer aria-label="Retirer le créneau" class="flex h-[50px] w-10 shrink-0 items-center justify-center rounded-2xl text-slate-400 transition-all hover:text-red-600 active:scale-95">${icon('x', 'h-5 w-5')}</button></div>`;

export function ouvrirNouveauCours({ classes, semestres, professeurs, classeId, onChange }) {
  if (!classes.length) return toast('Rattachez d\'abord une classe à une section', 'alerte');
  if (!semestres.length) return toast('Aucune année courante : créez-en une', 'alerte');
  const s = ouvrirFeuille(html`${entetesFeuille('Nouveau cours')}<form id="f" class="space-y-4" novalidate>
    ${selectNatif({ id: 'classe', label: 'Classe', options: classes.map((c) => ({ valeur: c.id, libelle: c.nom })), valeur: classeId || '' })}
    ${selectNatif({ id: 'semestre', label: 'Semestre', options: semestres.map((x) => ({ valeur: x.id, libelle: `Semestre ${x.numero}` })) })}
    ${champ({ id: 'code', label: 'Code du cours', placeholder: 'INF201', requis: true })}${champ({ id: 'intitule', label: 'Intitulé', requis: true })}
    ${selectNatif({ id: 'professeur', label: 'Professeur', options: [{ valeur: '', libelle: 'Aucun professeur' }, ...professeurs.map((p) => ({ valeur: p.id, libelle: nomComplet(p) }))] })}
    <div class="space-y-2.5"><p class="text-sm font-medium text-slate-700">Créneaux</p><div id="creneaux" class="space-y-2.5">${ligneCreneau()}</div>
      <button type="button" id="ajouter" class="${BTN_SECONDAIRE} w-full">${icon('plus', 'h-5 w-5')}Ajouter un créneau</button></div>
    <button type="submit" class="${BTN_PRIMAIRE} w-full">Créer le cours</button></form>`);
  const zone = s.querySelector('#creneaux');
  const retirer = (e) => { if (e.target.closest('[data-retirer]')) e.target.closest('.creneau').remove(); };
  zone.addEventListener('click', retirer);
  s.querySelector('#ajouter').addEventListener('click', () => zone.insertAdjacentHTML('beforeend', String(ligneCreneau())));
  s.querySelector('#f').addEventListener('submit', async (e) => {
    e.preventDefault(); const v = valeurs(e.target);
    if (!v.code.trim() || !v.intitule.trim()) return toast('Indiquez le code et l\'intitulé', 'alerte');
    const creneaux = [...zone.querySelectorAll('.creneau')].map((l) => {
      const [debut, fin] = l.querySelectorAll('input[type=time]');
      return { jour_semaine: Number(l.querySelector('select').value), heure_debut: debut.value, heure_fin: fin.value };
    });
    if (creneaux.some((c) => !c.heure_debut || !c.heure_fin || c.heure_fin <= c.heure_debut)) return toast('Chaque créneau doit finir après son début', 'alerte');
    if (new Set(creneaux.map((c) => `${c.jour_semaine}-${c.heure_debut}`)).size !== creneaux.length) return toast('Deux créneaux commencent à la même heure le même jour', 'alerte');
    await occupe(e.submitter, async () => {
      try {
        await api.post('/presence/cours', { classe_id: v.classe, semestre_id: v.semestre, professeur_id: v.professeur || null, code: v.code.trim(), intitule: v.intitule.trim(), creneaux });
        fermerFeuille(); toast('Cours créé'); onChange?.();
      } catch (err) { erreur(err); }
    });
  });
}

export function ouvrirCours(cours, { onChange }) {
  const s = ouvrirFeuille(html`${entetesFeuille(`${cours.code}, ${cours.intitule}`)}
    <div class="space-y-4">
      <div class="flex flex-wrap items-center gap-2">${chip(cours.classe_nom, 'bleu')}${chip(`Semestre ${cours.semestre_numero}`, 'gris')}
        <span class="text-sm text-slate-500">${cours.professeur_nom || 'Sans professeur'}</span></div>
      <ul class="space-y-2">${cours.creneaux.length ? cours.creneaux.map((c) => html`<li class="rounded-2xl bg-slate-50 px-4 py-3 font-semibold">${JOURS[c.jour_semaine]} <span class="num font-normal text-slate-600">de ${String(c.heure_debut).slice(0, 5)} à ${String(c.heure_fin).slice(0, 5)}</span></li>`)
        : html`<li class="text-sm text-slate-500">Aucun créneau</li>`}</ul>
      <button type="button" id="supprimer" class="${BTN_DANGER} w-full">${icon('corbeille', 'h-5 w-5')}Supprimer le cours</button></div>`);
  deuxEtapes(s.querySelector('#supprimer'), 'Confirmer la suppression', async () => {
    try { await api.delete(`/presence/cours/${cours.id}`); fermerFeuille(); toast('Cours supprimé'); onChange?.(); } catch (e) { erreur(e); }
  });
}

// ------------------------------------------------------------------ Base de référence des étudiants
export function ouvrirNouvelleReference({ onChange, sectionId = '' }) {
  const s = ouvrirFeuille(html`${entetesFeuille('Ajouter un étudiant')}<form id="f" class="space-y-4" novalidate>
    ${champ({ id: 'nom', label: 'Nom', requis: true })}${champ({ id: 'postnom', label: 'Post-nom' })}${champ({ id: 'prenom', label: 'Prénom', requis: true })}
    ${champ({ id: 'matricule', label: 'Matricule (facultatif)' })}
    <button type="submit" class="${BTN_PRIMAIRE} w-full">Ajouter</button></form>`);
  s.querySelector('#f').addEventListener('submit', async (e) => {
    e.preventDefault(); const v = valeurs(e.target);
    if (!v.nom.trim() || !v.prenom.trim()) return toast('Le nom et le prénom sont obligatoires', 'alerte');
    await occupe(e.submitter, async () => {
      try {
        await api.post('/presence/references', { section_id: sectionId || null, nom: v.nom.trim(), postnom: v.postnom.trim() || null, prenom: v.prenom.trim(), matricule: v.matricule.trim() || null });
        fermerFeuille(); toast('Étudiant ajouté'); onChange?.();
      } catch (err) { erreur(err); }
    });
  });
}
