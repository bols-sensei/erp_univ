import { BTN_DANGER, chip, html, icon, initiales, monter, nomComplet } from '../ui.js';

export async function rendre(racine, { utilisateur }) {
  const roles = utilisateur.roles.map((r) => r.libelle);
  monter(racine, html`<div class="mx-auto max-w-md space-y-4">
    <section class="rounded-3xl bg-white p-6 text-center shadow-sm">
      <span class="mx-auto flex h-20 w-20 items-center justify-center rounded-full bg-blue-600 text-2xl font-extrabold text-white">${initiales(utilisateur.nom, utilisateur.prenom)}</span>
      <p class="mt-4 text-xl font-bold tracking-tight">${nomComplet(utilisateur)}</p>
      <p class="text-sm text-slate-500">${utilisateur.email}</p>
      <div class="mt-3 flex flex-wrap justify-center gap-2">${roles.map((r) => chip(r, 'bleu'))}</div>
    </section>
    <button id="sortir" type="button" class="${BTN_DANGER} w-full">${icon('sortie', 'h-5 w-5')}Se déconnecter</button></div>`);
  racine.querySelector('#sortir').addEventListener('click', () => window.dispatchEvent(new Event('deconnexion')));
}
