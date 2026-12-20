/* Section : étudiants au-dessus d'un seuil d'absences, avec export Excel et PDF. */
import { api } from '../api.js';
import { BTN_PRIMAIRE, BTN_SECONDAIRE, champ, chip, html, icon, monter, occupe, pluriel, selectNatif, toast } from '../ui.js';
import { etatVide, squelette } from '../widgets.js';

const iso = (d) => d.toLocaleDateString('sv-SE');

export async function rendre(racine) {
  monter(racine, squelette(2));
  let classes = [];
  try { classes = await api.get('/presence/classes'); } catch { /* le filtre par classe sera simplement absent */ }
  const aujourdhui = new Date(); const debut = new Date(); debut.setDate(debut.getDate() - 30);
  const filtres = { du: iso(debut), au: iso(aujourdhui), seuil: 3, classe_id: '' };
  let rapport = null;

  const requete = () => ({ du: filtres.du, au: filtres.au, seuil: filtres.seuil, classe_id: filtres.classe_id });
  const dessiner = () => monter(racine, html`<div class="space-y-4">
    <form id="f-rapport" class="space-y-4 rounded-3xl bg-white p-5 shadow-sm md:p-6" novalidate>
      <div class="grid grid-cols-2 gap-3">${champ({ id: 'du', label: 'Du', type: 'date', valeur: filtres.du, requis: true })}${champ({ id: 'au', label: 'Au', type: 'date', valeur: filtres.au, requis: true })}</div>
      <div class="grid grid-cols-2 gap-3">${champ({ id: 'seuil', label: "Absences min.", type: 'number', inputmode: 'numeric', min: '1', valeur: String(filtres.seuil), requis: true })}
        ${selectNatif({ id: 'classe_id', label: 'Classe', options: [{ valeur: '', libelle: 'Toutes' }, ...classes.map((c) => ({ valeur: c.id, libelle: c.nom }))], valeur: filtres.classe_id })}</div>
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Afficher</button></form>
    ${rapport ? html`<section class="overflow-hidden rounded-3xl bg-white shadow-sm">
      <div class="flex flex-wrap items-center justify-between gap-3 px-5 py-4 md:px-6"><div><p class="text-sm font-medium text-slate-500">Au moins ${pluriel(rapport.seuil, 'absence', 'absences')}</p>
        <p class="num text-3xl font-extrabold tracking-tight">${rapport.lignes.length}<span class="text-base font-semibold text-slate-400"> / ${pluriel(rapport.total_etudiants, 'étudiant', 'étudiants')}</span></p></div>
        <div class="flex gap-2"><button type="button" data-export="xlsx" class="${BTN_SECONDAIRE} px-4 py-2.5 text-sm">${icon('document', 'h-5 w-5')}Excel</button>
          <button type="button" data-export="pdf" class="${BTN_SECONDAIRE} px-4 py-2.5 text-sm">${icon('document', 'h-5 w-5')}PDF</button></div></div>
      ${rapport.lignes.length ? html`<ul class="divide-y divide-slate-100 border-t border-slate-100">${rapport.lignes.map((l) => html`<li><a href="#/suivi-etudiant/${l.etudiant_id}" class="flex items-center gap-3 px-5 py-3.5 transition-all hover:bg-slate-50 md:px-6">
        <span class="min-w-0 flex-1"><span class="block truncate font-bold tracking-tight">${l.nom_complet}</span><span class="block truncate text-sm text-slate-500">${l.classe_nom}, ${l.section_code}</span></span>
        <span class="flex shrink-0 flex-col items-end gap-1">${chip(pluriel(l.absents, 'absence', 'absences'), 'rouge')}<span class="num text-xs text-slate-500">${l.taux_presence ?? '—'} % présent, ${pluriel(l.seances, 'séance', 'séances')}</span></span></a></li>`)}</ul>`
        : etatVide('check', 'Aucun étudiant au-dessus du seuil')}</section>` : ''}</div>`);

  const charger = async () => {
    try { rapport = await api.get('/presence/rapports/absences', requete()); dessiner(); }
    catch (e) { toast(e.horsLigne ? 'Rapport indisponible hors ligne' : e.message, 'erreur'); }
  };
  racine.addEventListener('submit', async (e) => {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(e.target).entries());
    const seuil = Number.parseInt(v.seuil, 10);
    if (!v.du || !v.au || v.du > v.au || !Number.isInteger(seuil) || seuil < 1) return toast('Vérifiez la période et le seuil', 'alerte');
    Object.assign(filtres, { du: v.du, au: v.au, seuil, classe_id: v.classe_id });
    await occupe(e.submitter, charger);
  });
  racine.addEventListener('click', (e) => {
    const b = e.target.closest('[data-export]');
    if (!b) return;
    occupe(b, async () => {
      try {
        const fichier = await api.blob('/presence/rapports/absences/export', { ...requete(), format: b.dataset.export });
        const lien = document.createElement('a');
        lien.href = URL.createObjectURL(fichier); lien.download = `absences_${filtres.du}_${filtres.au}.${b.dataset.export}`;
        document.body.append(lien); lien.click(); lien.remove(); setTimeout(() => URL.revokeObjectURL(lien.href), 10000);
      } catch (err) { toast(err.horsLigne ? 'Export impossible hors ligne' : err.message, 'erreur'); }
    });
  });
  dessiner();
  await charger();
}
