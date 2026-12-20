/* Cloche : liste des notifications de l'utilisateur ; un clic ouvre l'écran concerné et marque comme lue. */
import { api } from '../api.js';
import { majCloche } from '../cloche.js';
import { BTN_PETIT, html, icon, monter, occupe, tempsRelatif } from '../ui.js';
import { etatVide, squelette } from '../widgets.js';
import { naviguer } from '../router.js';

export async function rendre(racine) {
  monter(racine, squelette(3));
  let etat = { non_lues: 0, items: [] };
  const dessiner = () => monter(racine, html`<div class="space-y-4">
    <div class="flex items-center justify-between px-1"><p class="text-sm font-semibold text-slate-500">${etat.non_lues ? `${etat.non_lues} non lue${etat.non_lues > 1 ? 's' : ''}` : 'Tout est lu'}</p>
      <span class="flex items-center gap-2"><a href="#/annonces" class="${BTN_PETIT} bg-white text-slate-700 shadow-sm">Annonces</a>
      ${etat.non_lues ? html`<button type="button" data-tout class="${BTN_PETIT} bg-white text-blue-700 shadow-sm">Tout marquer comme lu</button>` : ''}</span></div>
    <section class="overflow-hidden rounded-3xl bg-white shadow-sm">${etat.items.length ? html`<ul class="divide-y divide-slate-100">${etat.items.map((n) => html`<li>
      <button type="button" data-id="${n.id}" class="flex w-full items-start gap-3.5 px-5 py-4 text-left transition-all hover:bg-slate-50 active:scale-[.99] md:px-6">
        <span class="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${n.lue_le ? 'bg-slate-200' : 'bg-blue-600'}"></span>
        <span class="min-w-0 flex-1"><span class="flex items-baseline justify-between gap-3"><span class="font-bold tracking-tight ${n.lue_le ? 'text-slate-600' : ''}">${n.titre}</span><span class="shrink-0 text-xs text-slate-400">${tempsRelatif(n.created_at)}</span></span>
          <span class="mt-0.5 block text-sm text-slate-500">${n.message}</span></span></button></li>`)}</ul>` : etatVide('cloche', 'Aucune notification')}</section></div>`);

  const charger = async () => { try { etat = await api.get('/notifications', { limit: 50 }); dessiner(); majCloche(); } catch (e) { monter(racine, html`<div class="rounded-3xl bg-white p-6 text-center shadow-sm"><p class="font-semibold text-red-600">${e.horsLigne ? 'Notifications indisponibles hors ligne' : e.message}</p></div>`); } };
  racine.addEventListener('click', async (e) => {
    const tout = e.target.closest('[data-tout]');
    if (tout) return occupe(tout, async () => { await api.post('/notifications/lues'); await charger(); });
    const b = e.target.closest('[data-id]');
    if (!b) return;
    const n = etat.items.find((x) => x.id === b.dataset.id);
    try { if (n && !n.lue_le) await api.post(`/notifications/${n.id}/lue`); } catch { /* sans gravité */ }
    majCloche();
    if (n?.lien) naviguer(n.lien); else await charger();
  });
  await charger();
}
