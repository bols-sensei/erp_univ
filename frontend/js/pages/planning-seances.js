/* Section : planning réel de la semaine. Annuler une séance, désigner un remplaçant, programmer un rattrapage, repérer les conflits. */
import { api } from '../api.js';
import { BTN_DANGER, BTN_PRIMAIRE, BTN_SECONDAIRE, champ, chip, entetesFeuille, fermerFeuille, html, icon, monter, occupe, ouvrirFeuille, remplacerFeuille, selectNatif, toast } from '../ui.js';
import { etatVide, heure, jourCourt, squelette } from '../widgets.js';
import { chipsSeance } from '../agenda.js';

const iso = (d) => d.toLocaleDateString('sv-SE');
const ajouter = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
const lundiDe = (d) => ajouter(d, -((d.getDay() + 6) % 7));
const erreur = (e) => toast(e.horsLigne ? 'Action impossible hors ligne' : e.message, 'erreur');
const estConflit = (e) => e.statut === 409 && e.message.startsWith('Conflit');

export async function rendre(racine) {
  let lundi = lundiDe(new Date());
  let seances = []; let conflits = [];
  monter(racine, squelette(3));

  const dessiner = () => {
    const jours = [...new Set(seances.map((s) => s.date_seance))];
    const nbConflits = seances.filter((s) => s.en_conflit).length;
    monter(racine, html`<div class="space-y-4">
      <div class="flex items-center justify-between gap-2 rounded-3xl bg-white p-2 shadow-sm">
        <button type="button" data-sem="-1" class="flex h-11 w-11 items-center justify-center rounded-2xl text-slate-600 transition-all hover:bg-slate-100 active:scale-95" aria-label="Semaine précédente"><span class="rotate-180">${icon('chevron', 'h-5 w-5')}</span></button>
        <button type="button" data-sem="0" class="min-w-0 flex-1 text-center"><span class="block truncate font-bold tracking-tight">${jourCourt(iso(lundi))} au ${jourCourt(iso(ajouter(lundi, 6)))}</span></button>
        <button type="button" data-sem="1" class="flex h-11 w-11 items-center justify-center rounded-2xl text-slate-600 transition-all hover:bg-slate-100 active:scale-95" aria-label="Semaine suivante">${icon('chevron', 'h-5 w-5')}</button></div>
      <button type="button" data-rattrapage class="${BTN_PRIMAIRE} w-full">${icon('plus', 'h-5 w-5')}Programmer un rattrapage</button>
      ${nbConflits ? html`<p class="rounded-2xl bg-orange-50 px-4 py-3 text-sm font-semibold text-orange-700">${nbConflits} séance${nbConflits > 1 ? 's' : ''} en conflit d'horaire cette semaine.</p>` : ''}
      ${jours.length ? jours.map((jour) => html`<section class="overflow-hidden rounded-3xl bg-white shadow-sm">
        <div class="px-5 pb-2 pt-4 md:px-6"><h2 class="text-lg font-bold capitalize tracking-tight">${jourCourt(jour)}</h2></div>
        <ul class="divide-y divide-slate-100">${seances.filter((s) => s.date_seance === jour).map((s) => html`<li><button type="button" data-seance="${s.id}" class="flex w-full items-stretch gap-3.5 px-5 py-3.5 text-left transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
          <span class="w-1.5 shrink-0 rounded-full ${s.statut === 'annulee' ? 'bg-orange-400' : (s.en_conflit ? 'bg-red-500' : 'bg-blue-600')}"></span>
          <span class="num w-12 shrink-0 text-sm font-semibold leading-snug text-slate-600">${heure(s.heure_debut_prevue)}<br><span class="font-normal text-slate-400">${heure(s.heure_fin_prevue)}</span></span>
          <span class="min-w-0 flex-1"><span class="flex flex-wrap items-center gap-x-2 gap-y-1"><span class="font-bold tracking-tight ${s.statut === 'annulee' ? 'text-slate-400 line-through' : ''}">${s.intitule}</span>${chipsSeance(s)}${s.en_conflit ? chip('Conflit', 'rouge') : ''}</span>
            <span class="block truncate text-sm text-slate-500">${s.classe_nom}, ${s.professeur_nom || 'sans professeur'}</span></span></button></li>`)}</ul></section>`)
        : html`<section class="rounded-3xl bg-white shadow-sm">${etatVide('calendrier', 'Aucune séance cette semaine')}</section>`}</div>`);
  };

  const charger = async () => {
    const du = iso(lundi); const au = iso(ajouter(lundi, 6));
    try {
      [seances, conflits] = await Promise.all([api.get('/presence/planning/seances', { du, au }), api.get('/presence/planning/conflits', { du, au })]);
      dessiner();
    } catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.horsLigne ? 'Planning indisponible hors ligne' : e.message}</p></div>`); }
  };

  // --- Une action qui peut se heurter à un conflit : on propose de forcer, sans perdre la saisie
  async function appeler(bouton, chemin, corps, apres) {
    await occupe(bouton, async () => {
      try { await api.post(chemin, corps); fermerFeuille(); toast(apres); await charger(); }
      catch (e) {
        if (!estConflit(e)) return erreur(e);
        const zone = bouton.closest('form').querySelector('[data-conflit]');
        zone.innerHTML = '';
        zone.append(Object.assign(document.createElement('p'), { className: 'rounded-2xl bg-orange-50 px-4 py-3 text-sm font-medium text-orange-700', textContent: e.message }));
        const forcer = Object.assign(document.createElement('button'), { type: 'button', className: `${BTN_DANGER} mt-3 w-full`, textContent: 'Confirmer malgré le conflit' });
        forcer.addEventListener('click', () => appeler(forcer, chemin, { ...corps, forcer: true }, apres));
        zone.append(forcer);
      }
    });
  }

  function detail(s) {
    const siens = conflits.filter((c) => c.seance_a === s.id || c.seance_b === s.id);
    const feuille = ouvrirFeuille(html`${entetesFeuille(s.intitule)}<div class="space-y-4">
      <div><p class="text-slate-600">${s.classe_nom}, ${jourCourt(s.date_seance)}, ${heure(s.heure_debut_prevue)}–${heure(s.heure_fin_prevue)}</p>
        <p class="text-sm text-slate-500">${s.professeur_nom || 'Sans professeur'}${s.titulaire_nom ? `, remplace ${s.titulaire_nom}` : ''}</p>
        <div class="mt-2 flex flex-wrap gap-2">${chipsSeance(s)}${s.en_conflit ? chip('Conflit', 'rouge') : ''}</div></div>
      ${s.statut === 'annulee' && s.motif_annulation ? html`<p class="rounded-2xl bg-orange-50 px-4 py-3 text-sm text-orange-700">Motif : ${s.motif_annulation}</p>` : ''}
      ${siens.map((c) => html`<p class="rounded-2xl bg-red-50 px-4 py-3 text-sm text-red-700">Conflit (${c.raison}) : ${c.seance_a === s.id ? c.libelle_b : c.libelle_a}</p>`)}
      ${s.statut === 'planifiee' ? html`<div class="space-y-2.5"><button type="button" data-act="annuler" class="${BTN_DANGER} w-full">Annuler la séance</button>
        <button type="button" data-act="remplacer" class="${BTN_SECONDAIRE} w-full">Désigner un remplaçant</button></div>`
        : (s.statut === 'annulee' ? html`<button type="button" data-act="rattrapage" class="${BTN_PRIMAIRE} w-full">Programmer un rattrapage</button>` : html`<p class="text-sm text-slate-500">Cette séance ne peut plus être modifiée.</p>`)}</div>`);
    feuille.addEventListener('click', (e) => {
      const act = e.target.closest('[data-act]')?.dataset.act;
      if (act === 'annuler') formAnnulation(s);
      if (act === 'remplacer') formRemplacement(s);
      if (act === 'rattrapage') formRattrapage(s);
    });
  }

  function formAnnulation(s) {
    remplacerFeuille(html`${entetesFeuille('Annuler la séance')}<form id="f" class="space-y-4" novalidate>
      <p class="text-sm text-slate-600">${s.intitule}, ${jourCourt(s.date_seance)} à ${heure(s.heure_debut_prevue)}. Les étudiants et le professeur seront prévenus.</p>
      ${champ({ id: 'motif', label: 'Motif', requis: true, placeholder: 'Professeur indisponible' })}
      <button type="submit" class="${BTN_DANGER} w-full">Confirmer l'annulation</button></form>`, (f) => {
      f.querySelector('#f').addEventListener('submit', async (e) => {
        e.preventDefault();
        const motif = e.target.motif.value.trim();
        if (motif.length < 3) return toast('Indiquez le motif', 'alerte');
        await appeler(e.submitter, `/presence/planning/seances/${s.id}/annuler`, { motif }, 'Séance annulée, les personnes concernées sont prévenues');
      });
    });
  }

  async function formRemplacement(s) {
    let profs;
    try { profs = (await api.get('/presence/professeurs', { statut: 'actif', limit: 200 })).items.filter((p) => p.id !== s.professeur_id); } catch (e) { return erreur(e); }
    if (!profs.length) return toast("Aucun autre professeur actif dans votre périmètre", 'alerte');
    remplacerFeuille(html`${entetesFeuille('Désigner un remplaçant')}<form id="f" class="space-y-4" novalidate>
      ${selectNatif({ id: 'professeur_id', label: 'Remplaçant', options: profs.map((p) => ({ valeur: p.id, libelle: [p.prenom, p.nom].filter(Boolean).join(' ') })) })}
      <div data-conflit></div><button type="submit" class="${BTN_PRIMAIRE} w-full">Confirmer le remplacement</button></form>`, (f) => {
      f.querySelector('#f').addEventListener('submit', async (e) => {
        e.preventDefault();
        await appeler(e.submitter, `/presence/planning/seances/${s.id}/remplacer`, { professeur_id: e.target.professeur_id.value }, 'Remplaçant désigné, les personnes concernées sont prévenues');
      });
    });
  }

  async function formRattrapage(origine = null) {
    let cours, profs;
    try { [cours, profs] = await Promise.all([api.get('/presence/cours'), api.get('/presence/professeurs', { statut: 'actif', limit: 200 })]); } catch (e) { return erreur(e); }
    if (!cours.length) return toast("Aucun cours : importez d'abord un planning", 'alerte');
    const contenu = html`${entetesFeuille('Programmer un rattrapage')}<form id="f" class="space-y-4" novalidate>
      ${selectNatif({ id: 'cours_id', label: 'Cours', options: cours.map((c) => ({ valeur: c.id, libelle: `${c.intitule}, ${c.classe_nom}` })), valeur: origine?.cours_id || '' })}
      ${champ({ id: 'date_seance', label: 'Date', type: 'date', valeur: iso(new Date()), requis: true, min: iso(new Date()) })}
      <div class="grid grid-cols-2 gap-3">${champ({ id: 'heure_debut', label: 'Début', type: 'time', valeur: origine ? heure(origine.heure_debut_prevue) : '08:00', requis: true })}
        ${champ({ id: 'heure_fin', label: 'Fin', type: 'time', valeur: origine ? heure(origine.heure_fin_prevue) : '10:00', requis: true })}</div>
      ${selectNatif({ id: 'professeur_id', label: 'Professeur', options: [{ valeur: '', libelle: 'Professeur du cours' }, ...profs.items.map((p) => ({ valeur: p.id, libelle: [p.prenom, p.nom].filter(Boolean).join(' ') }))] })}
      <div data-conflit></div><button type="submit" class="${BTN_PRIMAIRE} w-full">Programmer</button></form>`;
    const brancher = (f) => f.querySelector('#f').addEventListener('submit', async (e) => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(e.target).entries());
      if (!v.date_seance || v.heure_fin <= v.heure_debut) return toast("Vérifiez la date et les heures", 'alerte');
      await appeler(e.submitter, '/presence/planning/rattrapages', { cours_id: v.cours_id, date_seance: v.date_seance, heure_debut: v.heure_debut, heure_fin: v.heure_fin,
        professeur_id: v.professeur_id || null, seance_origine_id: origine && origine.cours_id === v.cours_id ? origine.id : null },
      'Rattrapage programmé, les personnes concernées sont prévenues');
    });
    if (origine) remplacerFeuille(contenu, brancher); else brancher(ouvrirFeuille(contenu));
  }

  racine.addEventListener('click', (e) => {
    const sem = e.target.closest('[data-sem]');
    if (sem) { const n = Number(sem.dataset.sem); lundi = n === 0 ? lundiDe(new Date()) : ajouter(lundi, 7 * n); return charger(); }
    if (e.target.closest('[data-rattrapage]')) return formRattrapage();
    const b = e.target.closest('[data-seance]');
    if (b) detail(seances.find((x) => x.id === b.dataset.seance));
  });
  await charger();
}
