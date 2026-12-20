/* Point d'entrée : routes, navigation, réseau, Service Worker. */
import { espaceCourant, rafraichirVue, reinitialiserUtilisateur, route, demarrer, naviguer } from './router.js';
import { deconnexion } from './auth.js';
import { appliquerModules, initReseau } from './ui.js';
import { ouvrirAjout } from './sheets.js';
import { ouvrirAjoutAdmin } from './sheets-gestion.js';
import { ouvrirLancement } from './prof.js';
import { envoyerFile } from './pointage.js';
import { estConnecte } from './auth.js';
import { toast } from './ui.js';
import { demarrerCloche } from './cloche.js';

route('/connexion', { titre: 'Connexion', public: true, charger: () => import('./pages/connexion.js') });
// Espace SECTION
route('/accueil', { titre: 'Tableau de bord', espace: 'section', charger: () => import('./pages/accueil.js') });
route('/etudiants', { titre: 'Étudiants', espace: 'section', charger: () => import('./pages/etudiants.js') });
route('/gestion', { titre: 'Gestion', espace: 'section', charger: () => import('./pages/gestion.js') });
route('/professeurs', { titre: 'Professeurs', espace: 'section', nav: 'gestion', charger: () => import('./pages/professeurs.js') });
route('/academique', { titre: 'Mes sections', espace: 'section', nav: 'gestion', charger: () => import('./pages/academique.js') });
route('/cours', { titre: 'Cours', espace: 'section', nav: 'gestion', charger: () => import('./pages/cours.js') });
route('/direct', { titre: 'En direct', espace: 'section', nav: 'gestion', charger: () => import('./pages/direct.js') });
route('/planning-seances', { titre: 'Planning', espace: 'section', nav: 'gestion', charger: () => import('./pages/planning-seances.js') });
route('/rapports', { titre: 'Rapports', espace: 'section', nav: 'gestion', charger: () => import('./pages/rapports.js') });
route('/import', { titre: 'Import Excel', espace: 'section', nav: 'gestion', charger: () => import('./pages/import.js') });
// Espace ÉTUDIANT
route('/etu', { titre: 'Accueil', espace: 'etudiant', charger: () => import('./pages/etu-accueil.js') });
route('/mon-planning', { titre: 'Emploi du temps', espace: 'etudiant', charger: () => import('./pages/etu-planning.js') });
route('/scan', { titre: 'Pointer', espace: 'etudiant', nav: 'etu', charger: () => import('./pages/etu-scan.js') });
route('/mes-presences', { titre: 'Mes présences', espace: 'etudiant', charger: () => import('./pages/etu-historique.js') });
// Écrans publics
route('/inscription', { titre: 'Inscription', public: true, charger: () => import('./pages/inscription.js') });
route('/activation', { titre: 'Activation du compte', public: true, charger: () => import('./pages/activation.js') });
// Espace PROFESSEUR
route('/prof', { titre: "Aujourd'hui", espace: 'professeur', charger: () => import('./pages/prof-aujourdhui.js') });
route('/planning', { titre: 'Emploi du temps', espace: 'professeur', charger: () => import('./pages/prof-planning.js') });
route('/seance', { titre: 'Séance', espace: 'professeur', nav: 'prof', param: true, charger: () => import('./pages/prof-seance.js') });
route('/suivi', { titre: 'Suivi des présences', nav: 'suivi', charger: () => import('./pages/suivi.js') });
route('/suivi-cours', { titre: 'Suivi du cours', nav: 'suivi', param: true, charger: () => import('./pages/suivi-cours.js') });
route('/suivi-etudiant', { titre: 'Fiche étudiant', nav: 'suivi', param: true, charger: () => import('./pages/suivi-etudiant.js') });
route('/historique', { titre: 'Historique', espace: 'professeur', nav: 'suivi', charger: () => import('./pages/prof-historique.js') });
route('/notifications', { titre: 'Notifications', charger: () => import('./pages/notifications.js') });
route('/annonces', { titre: 'Annonces', nav: 'gestion', charger: () => import('./pages/annonces.js') });
// Modules : écran d'accueil, Paiements (étudiant, caisse, historique), reçu, vérification publique du QR
route('/modules', { titre: 'Modules', module: 'hub', charger: () => import('./pages/modules.js') });
route('/paiements', { titre: 'Paiements', espace: 'etudiant', module: 'paiements', charger: () => import('./pages/paiements.js') });
route('/recu', { titre: 'Reçu', param: true, module: 'paiements', nav: 'paiements', charger: () => import('./pages/recu.js') });
route('/caisse', { titre: 'Caisse', espace: 'caissier', charger: () => import('./pages/caisse.js') });
route('/frais', { titre: 'Frais', espace: 'admin', nav: 'systeme', charger: () => import('./pages/frais.js') });
route('/caisse-historique', { titre: 'Paiements', nav: 'caisse-historique', charger: () => import('./pages/caisse-historique.js') });
route('/verification', { titre: 'Vérification du reçu', public: true, toujours: true, param: true, charger: () => import('./pages/verification.js') });
route('/compte', { titre: 'Compte', charger: () => import('./pages/compte.js') });
// Espace ADMINISTRATEUR
route('/admin', { titre: 'Aperçu', espace: 'admin', charger: () => import('./pages/admin.js') });
route('/comptes', { titre: 'Comptes', espace: 'admin', charger: () => import('./pages/comptes.js') });
route('/structure', { titre: 'Structure', espace: 'admin', charger: () => import('./pages/academique.js') });
route('/systeme', { titre: 'Système', espace: 'admin', charger: () => import('./pages/systeme.js') });
// Commun (chacun voit sa propre portée)
route('/references', { titre: 'Base des étudiants', nav: 'gestion', charger: () => import('./pages/references.js') });

initReseau();
appliquerModules();
demarrerCloche();

// Bouton central : les pages se rafraîchissent après une création
document.getElementById('fab').addEventListener('click', () => ({ admin: ouvrirAjoutAdmin, section: ouvrirAjout, professeur: ouvrirLancement, etudiant: () => naviguer('#/scan'), caissier: () => naviguer('#/caisse') }[espaceCourant()])?.({ onChange: rafraichirVue }));

window.addEventListener('deconnexion', async () => { await deconnexion(); reinitialiserUtilisateur(); naviguer('#/connexion'); });

demarrer();

if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
}

// Pointages faits hors ligne : envoyés dès le retour du réseau (et au démarrage s'il y en a)
async function vider() {
  if (!estConnecte() || espaceCourant() !== 'etudiant') return;
  for (const r of await envoyerFile()) toast(r.ok ? 'Pointage hors ligne envoyé' : `Pointage hors ligne refusé : ${r.message}`, r.ok ? 'succes' : 'erreur');
}
window.addEventListener('online', vider);
setTimeout(vider, 3000);
