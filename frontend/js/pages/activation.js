/* Activation du compte d'un professeur invité : le lien contient le jeton, il choisit son mot de passe. */
import { api } from '../api.js';
import { naviguer } from '../router.js';
import { BTN_PRIMAIRE, champ, html, monter, occupe, toast } from '../ui.js';

export async function rendre(racine, { query }) {
  const jeton = query?.get('jeton') || '';
  if (!jeton) return monter(racine, html`<div class="mx-auto mt-4 max-w-md rounded-3xl bg-white p-8 text-center shadow-sm"><p class="font-semibold text-red-600">Lien d'activation incomplet</p>
    <p class="mt-2 text-sm text-slate-500">Ouvrez le lien tel que vous l'avez reçu, ou demandez-en un nouveau à la section.</p></div>`);
  monter(racine, html`<div class="mx-auto mt-2 max-w-md rounded-3xl bg-white p-6 shadow-sm md:mt-8 md:p-8">
    <div class="mb-6 flex items-center gap-3.5"><img src="/assets/icon.svg" alt="" class="h-12 w-12 rounded-2xl">
      <div><p class="text-lg font-bold leading-tight">Activer mon compte</p><p class="text-sm text-slate-500">Choisissez votre mot de passe</p></div></div>
    <form id="f-activation" class="space-y-4" novalidate>
      ${champ({ id: 'mdp', label: 'Mot de passe (8 caractères minimum, lettres et chiffres)', type: 'password', requis: true, autocomplete: 'new-password' })}
      ${champ({ id: 'mdp2', label: 'Confirmer le mot de passe', type: 'password', requis: true, autocomplete: 'new-password' })}
      <p id="erreur" role="alert" class="hidden rounded-2xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700"></p>
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Activer mon compte</button></form></div>`);
  const erreur = racine.querySelector('#erreur');
  const montrer = (m) => { erreur.textContent = m; erreur.classList.remove('hidden'); };
  racine.querySelector('#f-activation').addEventListener('submit', async (e) => {
    e.preventDefault(); erreur.classList.add('hidden');
    const mdp = racine.querySelector('#mdp').value; const mdp2 = racine.querySelector('#mdp2').value;
    if (mdp.length < 8 || !/[A-Za-z]/.test(mdp) || !/\d/.test(mdp)) return montrer('Le mot de passe doit avoir 8 caractères minimum, avec des lettres et des chiffres');
    if (mdp !== mdp2) return montrer('Les deux mots de passe sont différents');
    await occupe(e.submitter, async () => {
      try { await api.post('/auth/activation-professeur', { jeton, mot_de_passe: mdp }); toast('Compte activé, vous pouvez vous connecter'); naviguer('#/connexion'); }
      catch (err) { montrer(err.horsLigne ? "Activation impossible hors ligne" : err.message); }
    });
  });
}
