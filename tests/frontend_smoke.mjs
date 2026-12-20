import { JSDOM } from 'jsdom';
import fs from 'node:fs';
const ROOT = new URL('../frontend', import.meta.url).pathname;  // lancer depuis un dossier où jsdom est installé
const html = fs.readFileSync(`${ROOT}/index.html`, 'utf8').replace(/<script[\s\S]*?<\/script>/g, '');
const dom = new JSDOM(html, { url: 'http://127.0.0.1:8000/', pretendToBeVisual: true });
const w = dom.window;
Object.assign(globalThis, { window: w, document: w.document, localStorage: w.localStorage, location: w.location, Event: w.Event, HTMLElement: w.HTMLElement, FormData: w.FormData });
Object.defineProperty(globalThis, 'navigator', { value: { onLine: true, clipboard: {} }, configurable: true });
w.scrollTo = () => {};
const vraiFetch = fetch;
globalThis.fetch = (u, o) => vraiFetch(String(u).startsWith('/') ? `http://127.0.0.1:8000${u}` : u, o);
const erreurs = [];
w.addEventListener('error', (e) => erreurs.push(e.message));
process.on('unhandledRejection', (e) => { erreurs.push('rejet: ' + e?.message); });

const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
const texte = () => document.querySelector('#vue').textContent.replace(/\s+/g, ' ').trim();
const feuille = () => document.querySelector('#feuille-racine').textContent.replace(/\s+/g, ' ');
const toasts = () => document.querySelector('#toasts').textContent;
const ok = (c, m) => { console.log((c ? 'OK   ' : 'FAIL ') + m); if (!c) process.exitCode = 1; };
const aller = async (h, ms = 1500) => { location.hash = h; await attendre(ms); };
const fermer = () => document.querySelector('#feuille-racine [data-fermer]')?.click();
const submit = (sel) => document.querySelector(sel).dispatchEvent(new w.Event('submit', { cancelable: true }));
const libellesNav = () => [1, 2, 3, 4].map((i) => document.querySelector(`#nav-${i}`).textContent.trim()).join('|');
async function connexion(email, mdp) {
  document.querySelector('#email').value = email; document.querySelector('#mdp').value = mdp; submit('#f-connexion'); await attendre(2200);
}

await import(`${ROOT}/js/app.js`);
await attendre(300);
ok(location.hash === '#/connexion' && document.body.hasAttribute('data-public'), 'non connecté → connexion, navigation masquée');
ok(document.querySelector('#reseau').textContent.includes('En ligne'), 'indicateur réseau présent');
await connexion('admin@u.cd', 'faux12345');
ok(document.querySelector('#erreur').textContent.includes('invalides'), 'erreur de connexion affichée');

// ============================================================ ESPACE ADMINISTRATEUR
await connexion('admin@u.cd', 'Admin1234');
ok(location.hash === '#/admin' && document.body.dataset.espace === 'admin', "l'admin arrive sur sa console");
ok(libellesNav() === 'Aperçu|Comptes|Structure|Système', `navigation admin : ${libellesNav()}`);
ok(texte().includes('Responsables de section') && texte().includes('Base de données') && texte().includes('Connectée'), 'aperçu : comptes et état du système');
await aller('#/accueil'); ok(location.hash === '#/admin', "l'admin ne peut pas ouvrir l'écran de la section (redirigé)");
await aller('#/etudiants'); ok(location.hash === '#/admin', "ni la liste des étudiants de la section");

await aller('#/comptes');
ok(texte().includes('Resp Alpha') && texte().includes('Resp Beta'), 'comptes : responsables de section listés');
document.querySelector('[data-id]').click(); await attendre(200);
ok(feuille().includes('Responsable de') && feuille().includes('Changer le mot de passe'), 'compte section : détail (sections, mot de passe)');
fermer();
const role = document.querySelector('#role'); role.value = 'professeur'; role.dispatchEvent(new w.Event('change')); await attendre(1500);
ok(texte().includes('Paul Kasa') && document.querySelector('#bouton-nouveau').classList.contains('hidden'), 'comptes : onglet professeurs (pas de création directe)');
document.querySelector('[data-id]').click(); await attendre(200);
ok(feuille().includes('Désactiver le compte') && feuille().includes('Sections'), "professeur vu par l'admin : activation/désactivation + affectations");
fermer();
role.value = 'section'; role.dispatchEvent(new w.Event('change')); await attendre(1200);
document.querySelector('[data-action="nouveau"]').click(); await attendre(100);
ok(!!document.querySelector('#f-compte'), 'comptes : formulaire de création');
fermer();

await aller('#/structure', 1800);
ok(texte().includes('2026-2027') && texte().includes('Courante') && texte().includes('RESEAU') && texte().includes('L2 AP A') && texte().includes('L1 RES A'), "structure : l'admin voit toutes les sections et classes");
ok(!!document.querySelector('[data-action="annee"]') && !!document.querySelector('[data-action="section"]') && !document.querySelector('[data-action="classe"]'), "structure : l'admin crée sections/années mais pas de classes");

await aller('#/systeme', 1800);
ok(document.querySelector('#gps_rayon_metres')?.value === '300' && document.querySelector('#gps_latitude').value === '-4.2', 'système : périmètre GPS chargé');
document.querySelector('#gps_rayon_metres').value = '250'; submit('#f-params'); await attendre(1500);
ok(toasts().includes('Paramètres enregistrés'), 'système : périmètre GPS enregistré');
document.querySelector('[data-onglet="sessions"]').click(); await attendre(1500);
ok(texte().includes('Appareils connectés') && texte().includes('Déconnecter'), 'système : sessions actives');
document.querySelector('[data-onglet="journal"]').click(); await attendre(1500);
ok(texte().includes('Paramètres modifiés') && texte().includes('Compte créé'), "système : journal d'audit");
const act = document.querySelector('#action'); act.value = 'parametres.'; act.dispatchEvent(new w.Event('change')); await attendre(1200);
ok(texte().includes('Paramètres modifiés') && !texte().includes('Compte créé'), "journal : filtre par type d'action");

await aller('#/references');
ok(!!document.querySelector('#section') && /\d+ étudiants? référencés?/.test(texte()), 'références (admin) : choix de section / base globale');
document.querySelector('#fab').click(); await attendre(100);
ok(feuille().includes('Nouveau compte') && feuille().includes('Nouvelle section') && feuille().includes('Nouvelle année'), 'bouton central (admin) : comptes, sections, années');
fermer();

await aller('#/systeme', 1500);
document.querySelector('#sortir').click(); await attendre(900);
ok(location.hash === '#/connexion' && !localStorage.getItem('erp.refresh'), 'déconnexion admin');

// ============================================================ ESPACE SECTION (section A : AP)
await connexion('seca@u.cd', 'Nouveau1234');
ok(location.hash === '#/accueil' && document.body.dataset.espace === 'section', 'la section arrive sur son tableau de bord');
ok(libellesNav() === 'Accueil|Étudiants|Gestion|Compte', `navigation section : ${libellesNav()}`);
await aller('#/admin'); ok(location.hash === '#/accueil', "la section ne peut pas ouvrir la console admin");
await aller('#/comptes'); ok(location.hash === '#/accueil', 'ni la gestion des comptes');
await aller('#/systeme'); ok(location.hash === '#/accueil', 'ni le système');
await aller('#/accueil', 1800);
ok(texte().includes('Places occupées') && texte().includes('L2 AP A') && !texte().includes('L1 RES A'), 'tableau de bord cloisonné : sa classe, pas celle de la section B');
ok(document.querySelectorAll('.rail').length >= 2, 'rails de quota');
ok(document.querySelector('#module-caisse').classList.contains('hidden'), 'module caisse masqué');

await aller('#/etudiants', 1800);
ok(/3 étudiants/.test(texte()), 'étudiants : ceux de sa section seulement (3, pas 4)');
const rech = document.querySelector('#recherche'); rech.value = 'mukendi'; rech.dispatchEvent(new w.Event('input')); await attendre(1500);
ok(/1 étudiant/.test(texte()) && texte().includes('Jean'), 'étudiants : recherche');

await aller('#/gestion', 1800);
ok(['Professeurs', 'Mes sections', 'Cours', 'Base des étudiants', 'Import Excel'].every((t) => texte().includes(t)) && !texte().includes('Comptes'), "hub de la section : pas de tuile « Comptes »");

await aller('#/professeurs', 1800);
ok(texte().includes('Paul Kasa'), 'professeurs : liste de la section');
document.querySelector('[data-id]').click(); await attendre(200);
ok(feuille().includes('Sections') && feuille().includes('AP') && !feuille().includes('RESEAU') && !feuille().includes('Désactiver le compte'), "professeur vu par la section : ses sections seulement, pas de désactivation");
fermer();
document.querySelector('[data-action="inviter"]').click(); await attendre(600);
ok(!!document.querySelector('#f-invitation') && document.querySelector('#section').type === 'hidden', "invitation : section unique préremplie");
document.querySelector('#prenom').value = 'Anne'; document.querySelector('#nom').value = 'Mbala<script>'; document.querySelector('#email').value = `anne${Date.now()}@u.cd`;
submit('#f-invitation'); await attendre(1800);
ok(document.querySelector('#lien')?.value.includes('/activation?jeton=') && !document.querySelector('#feuille-racine script'), 'invitation créée (texte échappé)');
fermer(); await attendre(1500);
ok(texte().includes('Invitation en attente'), 'professeurs : nouvelle invitation listée');

await aller('#/academique', 1800);
ok(texte().includes('AP') && !texte().includes('RESEAU') && !document.querySelector('[data-action="annee"]') && !document.querySelector('[data-action="section"]'), 'mes sections : lecture seule, sans la section B');

await aller('#/cours', 1800);
document.querySelector('[data-action="nouveau"]').click(); await attendre(150);
document.querySelector('#code').value = 'inf301'; document.querySelector('#intitule').value = 'Réseaux <b>';
document.querySelector('#ajouter').click(); document.querySelectorAll('.creneau select')[1].value = '3';
submit('#f'); await attendre(1800);
ok(texte().includes('INF301') && !document.querySelector('#vue b'), 'cours créé (texte échappé)');
[...document.querySelectorAll('[data-id]')].find((b) => b.textContent.includes('INF301')).click(); await attendre(200);
const sup = document.querySelector('#supprimer'); sup.click(); await attendre(50); sup.click(); await attendre(1500);
ok(!texte().includes('INF301'), 'cours supprimé en deux temps');

document.querySelector('#fab').click(); await attendre(100);
ok(feuille().includes('Inviter un professeur') && feuille().includes('Créer une classe'), 'bouton central (section)');
document.querySelector('[data-choix="classe"]').click(); await attendre(600);
document.querySelector('#nom').value = 'L3 AP Z'; document.querySelector('#quota').value = '10';
submit('#f-classe'); await attendre(1800);
await aller('#/accueil', 1800);
ok(texte().includes('L3 AP Z'), 'classe créée dans sa section et visible au tableau de bord');

await aller('#/references', 1800);
ok(!document.querySelector('#section') && /\d+ étudiants? référencés?/.test(texte()), 'références (section) : sa propre base');
ok(texte().includes('Tshimanga') && !texte().includes('Kabeya') && !texte().includes('Global'), 'références cloisonnées');
document.querySelector('[data-action="ajouter"]').click(); await attendre(100);
document.querySelector('#nom').value = 'Zola'; document.querySelector('#prenom').value = 'Eric'; submit('#f'); await attendre(1500);
ok(texte().includes('Zola'), 'références : étudiant ajouté');
await aller('#/import', 1500);
ok(document.querySelector('#envoyer').disabled && !!document.querySelector('#modele') && document.querySelector('#nav-3').getAttribute('aria-current') === 'page', 'import : bouton désactivé sans fichier, onglet Gestion actif');
await aller('#/compte', 800);
ok(texte().includes('Section'), 'page compte');
window.dispatchEvent(new w.Event('deconnexion')); await attendre(800);
ok(location.hash === '#/connexion' && !localStorage.getItem('erp.refresh'), 'déconnexion section');

console.log('erreurs JS:', erreurs.length ? erreurs : 'aucune');
process.exit(process.exitCode || 0);
