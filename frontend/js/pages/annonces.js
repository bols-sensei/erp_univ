/* Annonces : tout le monde lit celles qui le concernent ; la Section en publie (section ou classe, étudiants et/ou professeurs). */
import { api } from '../api.js';
import { espaceCourant } from '../router.js';
import { BTN_PRIMAIRE, chip, champ, entetesFeuille, fermerFeuille, html, icon, monter, occupe, ouvrirFeuille, selectNatif, tempsRelatif, toast } from '../ui.js';
import { etatVide, squelette } from '../widgets.js';

const CIBLES = { etudiants: 'Étudiants', professeurs: 'Professeurs', tous: 'Tous' };

export async function rendre(racine) {
  const section = espaceCourant() === 'section';
  let items = [];
  monter(racine, squelette(3));

  const dessiner = () => monter(racine, html`<div class="space-y-4">
    ${section ? html`<button type="button" data-nouvelle class="${BTN_PRIMAIRE} w-full">${icon('plus', 'h-5 w-5')}Nouvelle annonce</button>` : ''}
    ${items.length ? items.map((a) => html`<article class="rounded-3xl bg-white p-5 shadow-sm md:p-6">
      <div class="flex flex-wrap items-center gap-2">${chip(a.section_code, 'bleu')}${a.classe_nom ? chip(a.classe_nom, 'gris') : ''}${section ? chip(CIBLES[a.cible], 'violet') : ''}<span class="ml-auto text-xs text-slate-400">${tempsRelatif(a.created_at)}</span></div>
      <h2 class="mt-2.5 text-lg font-bold tracking-tight">${a.titre}</h2>
      <p class="mt-1 whitespace-pre-line text-slate-600">${a.message}</p>
      <div class="mt-3 flex items-center justify-between gap-3"><span class="text-xs text-slate-400">${a.auteur_nom || ''}</span>
        ${section ? html`<button type="button" data-supprimer="${a.id}" class="rounded-xl px-2.5 py-1.5 text-xs font-semibold text-red-600 transition-all hover:bg-red-50 active:scale-95">Supprimer</button>` : ''}</div></article>`)
      : html`<section class="rounded-3xl bg-white shadow-sm">${etatVide('document', 'Aucune annonce')}</section>`}</div>`);

  const charger = async () => {
    try { items = await api.get('/presence/annonces', { limit: 50 }); dessiner(); }
    catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.horsLigne ? 'Annonces indisponibles hors ligne' : e.message}</p></div>`); }
  };

  async function ouvrirNouvelle() {
    let sections, classes;
    try { [sections, classes] = await Promise.all([api.get('/presence/sections'), api.get('/presence/classes')]); } catch (e) { return toast(e.horsLigne ? 'Action impossible hors ligne' : e.message, 'erreur'); }
    if (!sections.length) return toast("Aucune section ne vous est attribuée", 'alerte');
    const feuille = ouvrirFeuille(html`${entetesFeuille('Nouvelle annonce')}<form id="f-annonce" class="space-y-4" novalidate>
      ${sections.length > 1 ? selectNatif({ id: 'section_id', label: 'Section', options: sections.map((x) => ({ valeur: x.id, libelle: `${x.code}, ${x.nom}` })) }) : html`<input type="hidden" name="section_id" id="section_id" value="${sections[0].id}">`}
      ${selectNatif({ id: 'classe_id', label: 'Destinataires : classe', options: [{ valeur: '', libelle: 'Toute la section' }, ...classes.map((c) => ({ valeur: c.id, libelle: c.nom }))] })}
      ${selectNatif({ id: 'cible', label: 'Qui est prévenu ?', options: [{ valeur: 'tous', libelle: 'Étudiants et professeurs' }, { valeur: 'etudiants', libelle: 'Étudiants' }, { valeur: 'professeurs', libelle: 'Professeurs' }] })}
      ${champ({ id: 'titre', label: 'Titre', requis: true, placeholder: 'Examen reporté' })}
      <div><label for="message" class="mb-1.5 block text-sm font-medium text-slate-700">Message</label>
        <textarea id="message" name="message" rows="5" required class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-base outline-none focus:border-blue-600 focus:ring-4 focus:ring-blue-600/15"></textarea></div>
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Publier</button></form>`);
    // une classe choisie doit appartenir à la section choisie
    const filtrer = () => {
      const sid = feuille.querySelector('#section_id').value;
      [...feuille.querySelector('#classe_id').options].forEach((o) => { if (o.value) o.hidden = classes.find((c) => c.id === o.value)?.section_id !== sid; });
      const sel = feuille.querySelector('#classe_id'); if (sel.selectedOptions[0]?.hidden) sel.value = '';
    };
    feuille.querySelector('#section_id').addEventListener('change', filtrer); filtrer();
    feuille.querySelector('#f-annonce').addEventListener('submit', async (e) => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(e.target).entries());
      if (v.titre.trim().length < 3 || v.message.trim().length < 3) return toast('Renseignez un titre et un message', 'alerte');
      await occupe(e.submitter, async () => {
        try {
          const a = await api.post('/presence/annonces', { section_id: v.section_id, classe_id: v.classe_id || null, cible: v.cible, titre: v.titre, message: v.message });
          fermerFeuille(); toast(`Annonce publiée, ${a.nb_destinataires} destinataire${a.nb_destinataires > 1 ? 's' : ''} prévenu${a.nb_destinataires > 1 ? 's' : ''}`); await charger();
        } catch (err) { toast(err.horsLigne ? 'Action impossible hors ligne' : err.message, 'erreur'); }
      });
    });
  }

  racine.addEventListener('click', async (e) => {
    if (e.target.closest('[data-nouvelle]')) return ouvrirNouvelle();
    const s = e.target.closest('[data-supprimer]');
    if (s && window.confirm("Supprimer cette annonce ? Les notifications déjà envoyées restent chez les destinataires.")) {
      await occupe(s, async () => { try { await api.delete(`/presence/annonces/${s.dataset.supprimer}`); toast('Annonce supprimée'); await charger(); } catch (err) { toast(err.message, 'erreur'); } });
    }
  });
  await charger();
}
