/* Rôles dont l'interface n'est pas encore livrée (professeur, étudiant : phases 2 et 3). */
import { BTN_DANGER, html, icon, monter } from '../ui.js';

export async function rendre(racine, { utilisateur }) {
  const role = utilisateur.roles[0]?.libelle ?? 'ce rôle';
  monter(racine, html`<div class="mx-auto max-w-md space-y-4 rounded-3xl bg-white p-6 text-center shadow-sm">
    <span class="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-blue-50 text-blue-600">${icon('user', 'h-7 w-7')}</span>
    <p class="text-lg font-bold">L'espace ${role.toLowerCase()} arrive bientôt</p>
    <button id="sortir" type="button" class="${BTN_DANGER} w-full">${icon('sortie', 'h-5 w-5')}Se déconnecter</button></div>`);
  racine.querySelector('#sortir').addEventListener('click', () => window.dispatchEvent(new Event('deconnexion')));
}
