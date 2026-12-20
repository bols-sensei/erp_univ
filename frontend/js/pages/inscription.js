/* Inscription d'un étudiant : identité (vérifiée à l'inscription), classe, mot de passe. Connexion automatique ensuite. */
import { api } from '../api.js';
import { connexion } from '../auth.js';
import { chargerUtilisateur, naviguer } from '../router.js';
import { BTN_PRIMAIRE, champ, html, monter, occupe, selectNatif, toast } from '../ui.js';

export async function rendre(racine) {
  let classes = [];
  try { classes = await api.get('/classes'); } catch { /* formulaire sans classes : message plus bas */ }
  monter(racine, html`<div class="mx-auto mt-2 max-w-md rounded-3xl bg-white p-6 shadow-sm md:mt-8 md:p-8">
    <div class="mb-6 flex items-center gap-3.5"><img src="/assets/icon.svg" alt="" class="h-12 w-12 rounded-2xl">
      <div><p class="text-lg font-bold leading-tight">Créer mon compte</p><p class="text-sm text-slate-500">Étudiant</p></div></div>
    <form id="f-inscription" class="space-y-4" novalidate>
      ${champ({ id: 'nom', label: 'Nom', requis: true, autocomplete: 'family-name' })}
      ${champ({ id: 'postnom', label: 'Post-nom', autocomplete: 'off' })}
      ${champ({ id: 'prenom', label: 'Prénom', requis: true, autocomplete: 'given-name' })}
      ${selectNatif({ id: 'classe', label: 'Ma classe', options: [{ valeur: '', libelle: classes.length ? 'Choisir ma classe' : 'Aucune classe ouverte' }, ...classes.map((c) => ({ valeur: c.id, libelle: c.quota_actuel >= c.quota_max && !c.quota_debloque ? `${c.nom} (complète)` : c.nom }))] })}
      ${champ({ id: 'email', label: 'Adresse e-mail', type: 'email', requis: true, inputmode: 'email', autocomplete: 'email' })}
      ${champ({ id: 'mdp', label: 'Mot de passe (8 caractères minimum, lettres et chiffres)', type: 'password', requis: true, autocomplete: 'new-password' })}
      <p id="erreur" role="alert" class="hidden rounded-2xl bg-red-50 px-4 py-3 text-sm font-medium text-red-700"></p>
      <button type="submit" class="${BTN_PRIMAIRE} w-full">Créer mon compte</button></form>
    <p class="mt-5 text-center text-sm text-slate-500">Déjà inscrit ? <a href="#/connexion" class="font-semibold text-blue-600">Se connecter</a></p></div>`);

  const erreur = racine.querySelector('#erreur');
  const montrer = (m) => { erreur.textContent = m; erreur.classList.remove('hidden'); };
  racine.querySelector('#f-inscription').addEventListener('submit', async (e) => {
    e.preventDefault(); erreur.classList.add('hidden');
    const v = (id) => racine.querySelector(`#${id}`).value;
    if (!v('nom').trim() || !v('prenom').trim() || !v('email').trim() || !v('classe')) return montrer('Renseignez votre nom, votre prénom, votre e-mail et votre classe');
    if (v('mdp').length < 8 || !/[A-Za-z]/.test(v('mdp')) || !/\d/.test(v('mdp'))) return montrer('Le mot de passe doit avoir 8 caractères minimum, avec des lettres et des chiffres');
    await occupe(e.submitter, async () => {
      try {
        const r = await api.post('/auth/inscription-etudiant', { nom: v('nom').trim(), postnom: v('postnom').trim() || null, prenom: v('prenom').trim(), email: v('email').trim(), mot_de_passe: v('mdp'), classe_salle_id: v('classe') });
        await connexion(v('email'), v('mdp'));
        await chargerUtilisateur();
        toast(r.message, r.identite_verifiee ? 'succes' : 'alerte');
        naviguer('#/etu');
      } catch (err) { montrer(err.horsLigne ? "Inscription impossible hors ligne" : err.message); }
    });
  });
}
