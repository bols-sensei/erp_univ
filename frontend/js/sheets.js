/* Feuilles d'action : ajout (FAB), invitation d'un professeur, nouvelle classe, modification de quota. */
import { api, lireAvecCache } from './api.js';
import { naviguer } from './router.js';
import {
  BTN_PRIMAIRE, BTN_SECONDAIRE, champ, dateCourte, entetesFeuille, fermerFeuille, html, icon, occupe,
  ouvrirFeuille, remplacerFeuille, selectNatif, toast,
} from './ui.js';
import { rail } from './widgets.js';

const valeurs = (form) => Object.fromEntries(new FormData(form).entries());
const erreur = (e) => toast(e.horsLigne ? 'Action impossible hors ligne' : e.message, 'erreur');

// ------------------------------------------------------------------ Sections de l'utilisateur (périmètre)
async function mesSections() {
  try {
    const { data } = await lireAvecCache('/presence/sections');
    if (!data.length) toast("Aucune section ne vous est attribuée : contactez l'administrateur", 'alerte');
    return data;
  } catch (e) { erreur(e); return []; }
}
const choixSection = (sections) => (sections.length > 1
  ? selectNatif({ id: 'section', label: 'Section', options: sections.map((x) => ({ valeur: x.id, libelle: `${x.code}, ${x.nom}` })) })
  : html`<input type="hidden" id="section" name="section" value="${sections[0].id}">`);

// ------------------------------------------------------------------ Menu du bouton central (espace section)
export function ouvrirAjout({ onChange } = {}) {
  const ligne = (id, ic, libelle) => html`<button type="button" data-choix="${id}"
    class="flex w-full items-center gap-4 rounded-2xl bg-slate-50 px-4 py-4 text-left text-base font-semibold transition-all hover:bg-slate-100 active:scale-[.98]">
    <span class="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600 text-white">${icon(ic, 'h-6 w-6')}</span>${libelle}</button>`;
  ouvrirFeuille(html`${entetesFeuille('Ajouter')}<div class="space-y-2.5">
    ${ligne('invitation', 'user-plus', 'Inviter un professeur')}
    ${ligne('classe', 'batiment', 'Créer une classe')}
    ${ligne('import', 'document', 'Importer un planning Excel')}</div>`, {
    onMonte: (s) => s.querySelectorAll('[data-choix]').forEach((b) => b.addEventListener('click', () => {
      const choix = b.dataset.choix;
      if (choix === 'invitation') ouvrirInvitation({ onChange });
      else if (choix === 'classe') ouvrirNouvelleClasse({ onChange });
      else { fermerFeuille(); naviguer('#/import'); }
    })),
  });
}

// ------------------------------------------------------------------ Invitation d'un professeur (dans l'une de MES sections)
export async function ouvrirInvitation({ onChange } = {}) {
  const sections = await mesSections();
  if (!sections.length) return;
  const section = ouvrirFeuille(html`${entetesFeuille('Inviter un professeur')}
    <form id="f-invitation" class="space-y-4" novalidate>
      ${choixSection(sections)}
      ${champ({ id: 'prenom', label: 'Prénom', requis: true, autocomplete: 'off' })}
      ${champ({ id: 'nom', label: 'Nom', requis: true })}
      ${champ({ id: 'postnom', label: 'Post-nom (facultatif)' })}
      ${champ({ id: 'email', label: 'Adresse e-mail', type: 'email', requis: true, inputmode: 'email' })}
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Créer l'invitation</button>
    </form>`);

  const resultat = (inv, v) => html`${entetesFeuille('Invitation créée')}
    <div class="space-y-4">
      <div class="flex items-center gap-3 rounded-2xl bg-green-50 p-4 text-green-700">
        ${icon('check', 'h-6 w-6 shrink-0')}
        <p class="text-sm font-semibold">${v.prenom} ${v.nom} peut activer son compte jusqu'au ${dateCourte(inv.expire_le)}.</p>
      </div>
      <div>
        <label for="lien" class="mb-1.5 block text-sm font-medium text-slate-700">Lien d'activation</label>
        <input id="lien" readonly value="${inv.lien_activation}" class="block w-full rounded-2xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700">
      </div>
      <div class="flex gap-3">
        <button type="button" id="copier" class="${BTN_PRIMAIRE} flex-1">${icon('copier', 'h-5 w-5')}Copier le lien</button>
        ${navigator.share ? html`<button type="button" id="partager" class="${BTN_SECONDAIRE}" aria-label="Partager">${icon('partager', 'h-5 w-5')}</button>` : ''}
      </div>
    </div>`;
  const brancherResultat = (inv, v) => (s) => {
    s.querySelector('#copier').addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(inv.lien_activation); toast('Lien copié'); }
      catch { s.querySelector('#lien').select(); toast('Sélectionnez puis copiez le lien', 'alerte'); }
    });
    s.querySelector('#partager')?.addEventListener('click', () =>
      navigator.share({ title: 'Activation de votre compte', text: `Bonjour ${v.prenom}, activez votre compte :`, url: inv.lien_activation }).catch(() => {}));
  };

  section.querySelector('#f-invitation').addEventListener('submit', async (e) => {
    e.preventDefault();
    const v = valeurs(e.target);
    if (!v.prenom.trim() || !v.nom.trim() || !v.email.trim()) return toast("Renseignez le prénom, le nom et l'e-mail", 'alerte');
    await occupe(e.submitter, async () => {
      try {
        const inv = await api.post('/presence/professeurs', {
          section_id: v.section, email: v.email.trim(), nom: v.nom.trim(), prenom: v.prenom.trim(), postnom: v.postnom.trim() || null,
        });
        remplacerFeuille(resultat(inv, v), brancherResultat(inv, v));
        onChange?.();
      } catch (err) { erreur(err); }
    });
  });
}

// ------------------------------------------------------------------ Nouvelle classe (avec son quota) dans l'une de MES sections
export async function ouvrirNouvelleClasse({ onChange } = {}) {
  const sections = await mesSections();
  if (!sections.length) return;
  const section = ouvrirFeuille(html`${entetesFeuille('Nouvelle classe')}
    <form id="f-classe" class="space-y-4" novalidate>
      ${choixSection(sections)}
      ${selectNatif({ id: 'niveau', label: 'Niveau', options: ['L1', 'L2', 'L3'].map((n) => ({ valeur: n, libelle: n })) })}
      ${champ({ id: 'nom', label: 'Nom de la classe', placeholder: 'L1 AP A', requis: true })}
      ${champ({ id: 'quota', label: 'Nombre de places', type: 'number', inputmode: 'numeric', min: '0', valeur: '60', requis: true })}
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Créer la classe</button>
    </form>`);
  section.querySelector('#f-classe').addEventListener('submit', async (e) => {
    e.preventDefault();
    const v = valeurs(e.target);
    const quota = Number.parseInt(v.quota, 10);
    if (!v.nom.trim() || !Number.isInteger(quota) || quota < 0) return toast('Indiquez un nom et un nombre de places valide', 'alerte');
    await occupe(e.submitter, async () => {
      try {
        await api.post('/presence/classes', { section_id: v.section, niveau: v.niveau, nom: v.nom.trim(), quota_max: quota });
        fermerFeuille(); toast('Classe créée'); onChange?.();
      } catch (err) { erreur(err); }
    });
  });
}

// ------------------------------------------------------------------ Quota d'une classe
export function ouvrirQuota(classe, { onChange } = {}) {
  let debloque = classe.quota_debloque;
  const section = ouvrirFeuille(html`${entetesFeuille(classe.nom)}
    <form id="f-quota" class="space-y-5" novalidate>
      <div>${rail(classe, { grand: true })}
        <p class="num mt-2 text-sm text-slate-500">${classe.quota_actuel} inscrits sur ${classe.quota_max} places</p></div>
      ${champ({ id: 'quota', label: 'Nombre de places', type: 'number', inputmode: 'numeric', min: '0', valeur: String(classe.quota_max), requis: true })}
      <button type="button" id="debloque" role="switch" aria-checked="${String(debloque)}"
        class="flex w-full items-center justify-between gap-4 rounded-2xl bg-slate-50 px-4 py-3.5 text-left transition-all active:scale-[.98]">
        <span class="flex items-center gap-3 font-semibold">${icon('cadenas', 'h-6 w-6 text-slate-500')}Inscriptions au-delà du quota</span>
        <span id="bouton-interrupteur" class="relative h-7 w-12 shrink-0 rounded-full transition-all"><span id="pastille" class="absolute top-1 h-5 w-5 rounded-full bg-white shadow transition-all"></span></span>
      </button>
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Enregistrer</button>
    </form>`);

  const interrupteur = section.querySelector('#debloque');
  const dessiner = () => {
    interrupteur.setAttribute('aria-checked', String(debloque));
    section.querySelector('#bouton-interrupteur').className = `relative h-7 w-12 shrink-0 rounded-full transition-all ${debloque ? 'bg-orange-500' : 'bg-slate-300'}`;
    section.querySelector('#pastille').style.left = debloque ? '1.5rem' : '.25rem';
  };
  dessiner();
  interrupteur.addEventListener('click', () => { debloque = !debloque; dessiner(); });

  section.querySelector('#f-quota').addEventListener('submit', async (e) => {
    e.preventDefault();
    const quota = Number.parseInt(valeurs(e.target).quota, 10);
    if (!Number.isInteger(quota) || quota < 0) return toast('Indiquez un nombre de places valide', 'alerte');
    await occupe(e.submitter, async () => {
      try {
        await api.patch(`/classes/${classe.classe_salle_id}/quota`, { quota_max: quota, quota_debloque: debloque });
        fermerFeuille(); toast('Quota enregistré'); onChange?.();
      } catch (err) { erreur(err); }
    });
  });
}
