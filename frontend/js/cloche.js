/* Cloche de notifications (en-tête) : pastille du nombre de non lues, relevée toutes les 45 s et à chaque navigation. */
import { api } from './api.js';
import { estConnecte } from './auth.js';

export async function majCloche() {
  const cloche = document.getElementById('cloche');
  if (!cloche) return;
  const visible = estConnecte() && !document.body.hasAttribute('data-public');
  for (const el of [cloche, document.getElementById('grille')]) { el?.classList.toggle('hidden', !visible); el?.classList.toggle('flex', visible); }
  if (!visible) return;
  try {
    const { non_lues: n } = await api.get('/notifications/compte');
    const pastille = cloche.querySelector('[data-badge]');
    pastille.textContent = n > 99 ? '99+' : String(n);
    pastille.classList.toggle('hidden', !n);
    cloche.setAttribute('aria-label', n ? `Notifications, ${n} non lues` : 'Notifications');
  } catch { /* hors ligne : on garde l'état précédent */ }
}

export function demarrerCloche() {
  majCloche();
  setInterval(majCloche, 45000);
  window.addEventListener('hashchange', () => setTimeout(majCloche, 500));
  document.addEventListener('visibilitychange', () => { if (!document.hidden) majCloche(); });
}
