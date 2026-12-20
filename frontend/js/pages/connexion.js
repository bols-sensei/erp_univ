import { connexion } from '../auth.js';
import { naviguer, chargerUtilisateur } from '../router.js';
import { BTN_PRIMAIRE, champ, html, icon, monter, occupe } from '../ui.js';

export async function rendre(racine) {
  monter(racine, html`<div class="mx-auto mt-4 max-w-md rounded-3xl bg-white p-6 shadow-sm md:mt-12 md:p-8">
    <div class="mb-8 flex items-center gap-3.5">
      <img src="/assets/icon.svg" alt="" class="h-12 w-12 rounded-2xl">
      <div><p class="text-lg font-bold leading-tight">Présence universitaire</p><p class="text-sm text-slate-500">Espace de gestion</p></div>
    </div>
    <form id="f-connexion" class="space-y-4" novalidate>
      ${champ({ id: 'email', label: 'Adresse e-mail', type: 'email', autocomplete: 'username', inputmode: 'email', requis: true })}
      ${champ({ id: 'mdp', label: 'Mot de passe', type: 'password', autocomplete: 'current-password', requis: true })}
      <p id="erreur" role="alert" class="hidden items-center gap-2 rounded-2xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700"></p>
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Se connecter</button>
    </form>
    <p class="mt-5 text-center text-sm text-slate-500">Étudiant sans compte ? <a href="#/inscription" class="font-semibold text-blue-600">Créer mon compte</a></p></div>`);

  const erreur = racine.querySelector('#erreur');
  racine.querySelector('#f-connexion').addEventListener('submit', async (e) => {
    e.preventDefault();
    erreur.classList.add('hidden'); erreur.classList.remove('flex');
    const email = racine.querySelector('#email').value;
    const mdp = racine.querySelector('#mdp').value;
    if (!email.trim() || !mdp) { erreur.textContent = 'Saisissez votre e-mail et votre mot de passe'; erreur.classList.replace('hidden', 'flex'); return; }
    await occupe(e.submitter, async () => {
      try {
        await connexion(email, mdp);
        await chargerUtilisateur();
        naviguer('#/accueil');
      } catch (err) {
        erreur.textContent = err.message; erreur.classList.replace('hidden', 'flex');
      }
    });
  });
}
