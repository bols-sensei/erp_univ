import { JSDOM } from 'jsdom';
import fs from 'node:fs';
const ROOT = new URL('../frontend', import.meta.url).pathname;  // lancer depuis un dossier où jsdom est installé
const API = 'http://127.0.0.1:8000/api';
const html = fs.readFileSync(`${ROOT}/index.html`, 'utf8').replace(/<script[\s\S]*?<\/script>/g, '');
const dom = new JSDOM(html, { url: 'http://127.0.0.1:8000/', pretendToBeVisual: true });
const w = dom.window;
let LAT = -4.325; let LON = 15.3222; let reseau = true;
Object.assign(globalThis, { window: w, document: w.document, localStorage: w.localStorage, location: w.location, Event: w.Event, HTMLElement: w.HTMLElement, FormData: w.FormData });
Object.defineProperty(globalThis, 'navigator', { value: { onLine: true, clipboard: {}, geolocation: { getCurrentPosition: (ok) => ok({ coords: { latitude: LAT, longitude: LON, accuracy: 12 } }) } }, configurable: true });
w.scrollTo = () => {};
const vraiFetch = fetch;
globalThis.fetch = (u, o) => (reseau ? vraiFetch(String(u).startsWith('/') ? `http://127.0.0.1:8000${u}` : u, o) : Promise.reject(new TypeError('network down')));
const erreurs = [];
w.addEventListener('error', (e) => erreurs.push(e.message));
process.on('unhandledRejection', (e) => { erreurs.push('rejet: ' + e?.message); });
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
const texte = () => document.querySelector('#vue').textContent.replace(/\s+/g, ' ').trim();
const toasts = () => document.querySelector('#toasts').textContent;
const ok = (c, m) => { console.log((c ? 'OK   ' : 'FAIL ') + m); if (!c) process.exitCode = 1; };
const aller = async (h, ms = 1500) => { location.hash = h; await attendre(ms); };
const submit = (sel) => document.querySelector(sel).dispatchEvent(new w.Event('submit', { cancelable: true }));
const libellesNav = () => [1, 2, 3, 4].map((i) => document.querySelector(`#nav-${i}`).textContent.trim()).join('|');
const saisir = (code) => { const c = document.querySelector('#code'); c.value = code; c.dispatchEvent(new w.Event('input')); };

// ---------- mise en place via l'API : un cours en ce moment, séance lancée par le professeur
const api = async (m, p, { token, json } = {}) => {
  const r = await vraiFetch(`${API}${p}`, { method: m, headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(json ? { 'Content-Type': 'application/json' } : {}) }, body: json ? JSON.stringify(json) : undefined });
  return { status: r.status, data: await r.json().catch(() => null) };
};
const jeton = async (email, mdp) => (await (await vraiFetch(`${API}/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: new URLSearchParams({ username: email, password: mdp }) })).json()).access_token;
const sec = await jeton('sec@u.cd', 'Section123'); const prof = await jeton('prof@u.cd', 'Prof12345');
const classe = (await api('GET', '/presence/classes', { token: sec })).data[0];
const annee = (await api('GET', '/presence/annees', { token: sec })).data.find((a) => a.est_courante);
const profId = (await api('GET', '/presence/professeurs', { token: sec })).data.items.find((p) => p.email === 'prof@u.cd').id;
const tz = 'Africa/Kinshasa'; const maintenant = new Date();
const hhmm = (d) => d.toLocaleTimeString('fr-FR', { timeZone: tz, hour: '2-digit', minute: '2-digit', hour12: false });
const jourN = { Monday: 1, Tuesday: 2, Wednesday: 3, Thursday: 4, Friday: 5, Saturday: 6, Sunday: 7 }[maintenant.toLocaleDateString('en-US', { timeZone: tz, weekday: 'long' })];
await api('POST', '/presence/cours', { token: sec, json: { classe_id: classe.id, semestre_id: annee.semestres.find((s) => s.numero === 1).id, professeur_id: profId, code: 'INF999', intitule: 'Réseaux avancés',
  creneaux: [{ jour_semaine: jourN, heure_debut: hhmm(new Date(+maintenant - 2 * 60000)), heure_fin: hhmm(new Date(+maintenant + 50 * 60000)) }] } });
const jour = (await api('GET', '/presence/professeur/seances', { token: prof })).data.find((s) => s.code_cours === 'INF999');
const lance = (await api('POST', `/presence/professeur/seances/${jour.id}/lancer`, { token: prof, json: { mode_appel: 'qr_code' } })).data;
const CODE = lance.code_pointage;
ok(!!CODE, `séance INF999 lancée par le professeur (code ${CODE})`);
const inv = (await api('POST', '/presence/professeurs', { token: sec, json: { email: 'nouveau@u.cd', nom: 'Tshala', prenom: 'Joël', section_id: classe.section_id } })).data;
ok(inv.lien_activation.includes('/#/activation?jeton='), "le lien d'invitation est une route de l'application");

await import(`${ROOT}/js/app.js`);
await attendre(300);

// ============================================================ INSCRIPTION
ok(location.hash === '#/connexion' && !!document.querySelector('a[href="#/inscription"]'), 'connexion : lien « Créer mon compte »');
await aller('#/inscription', 1500);
ok(document.body.hasAttribute('data-public') && texte().includes('Créer mon compte') && [...document.querySelectorAll('#classe option')].some((o) => o.textContent.includes('L2 AP A')), 'inscription : formulaire et classes ouvertes');
submit('#f-inscription'); await attendre(100);
ok(!document.querySelector('#erreur').classList.contains('hidden'), 'inscription : champs obligatoires contrôlés');
document.querySelector('#nom').value = 'Nsimba'; document.querySelector('#postnom').value = 'Lukau'; document.querySelector('#prenom').value = 'Grâce';
document.querySelector('#classe').value = [...document.querySelectorAll('#classe option')].find((o) => o.textContent.includes('L2 AP A')).value;
document.querySelector('#email').value = 'd@u.cd'; document.querySelector('#mdp').value = 'court';
submit('#f-inscription'); await attendre(100);
ok(document.querySelector('#erreur').textContent.includes('8 caractères'), 'inscription : mot de passe trop faible refusé');
document.querySelector('#mdp').value = 'Etudiant123'; submit('#f-inscription'); await attendre(3200);
ok(location.hash === '#/modules' && document.body.dataset.espace === 'etudiant', "inscription réussie : connexion automatique, espace étudiant");
ok(libellesNav() === 'Accueil|Planning|Présences|Compte' && document.querySelector('#fab').getAttribute('aria-label') === 'Pointer ma présence', `navigation étudiant : ${libellesNav()}`);
ok(toasts().includes('Inscription réussie'), 'identité reconnue (base de référence)');

// ============================================================ ACCUEIL
await aller('#/etu', 1800);
ok(texte().includes('Séance ouverte') && texte().includes('Pointer ma présence') && texte().includes('Réseaux avancés'), 'accueil : séance ouverte à pointer');
ok(texte().includes('Algorithmique'), "accueil : cours du jour listés");
for (const h of ['#/accueil', '#/prof', '#/admin', '#/gestion', '#/seance/x']) { await aller(h, 500); ok(location.hash === '#/modules', `${h} → redirigé vers son espace`); }

// ============================================================ POINTAGE
document.querySelector('#fab').click(); await attendre(1500);
ok(location.hash === '#/scan' && !!document.querySelector('#code') && document.querySelector('#msg-camera').textContent.includes('Scan indisponible'), 'pointage : scan indisponible → saisie du code');
ok(document.querySelector('#etat-gps').textContent.includes('Position prête'), 'pointage : position GPS prête');
saisir('ABC'); document.querySelector('#valider').click(); await attendre(100);
ok(toasts().includes('6 caractères'), 'pointage : code incomplet refusé');
saisir('ZZZZZZ'); document.querySelector('#valider').click(); await attendre(1500);
ok(texte().includes('Pointage refusé') && texte().includes('Code invalide'), 'pointage : mauvais code refusé');
LAT = -4.225; document.querySelector('[data-retour]').click(); await attendre(1200);
saisir(CODE); document.querySelector('#valider').click(); await attendre(1800);
ok(texte().includes('Hors du périmètre') && texte().includes('rayon'), 'pointage : hors du périmètre GPS refusé');
LAT = -4.325; document.querySelector('[data-retour]').click(); await attendre(1200);
saisir(CODE.toLowerCase()); document.querySelector('#valider').click(); await attendre(1800);
ok(texte().includes('Présence enregistrée') && texte().includes('noté présent'), 'pointage : présence enregistrée');
document.querySelector('[data-fin]').click(); await attendre(1500);
ok(location.hash === '#/etu', 'retour à l\'accueil');
document.querySelector('#fab').click(); await attendre(1200);
saisir(CODE); document.querySelector('#valider').click(); await attendre(1800);
ok(texte().includes('Déjà enregistrée'), 'pointage : doublon signalé sans erreur');
document.querySelector('[data-fin]').click(); await attendre(800);

await aller('#/mes-presences', 1800);
ok(texte().includes('Réseaux avancés') && texte().includes('Présent') && texte().includes('100'), 'historique : présence et taux 100 %');
await aller('#/mon-planning', 1800);
ok(texte().includes('Algorithmique') && texte().includes('Réseaux avancés') && texte().includes("Aujourd'hui"), 'planning de la classe');

// ============================================================ HORS LIGNE
await aller('#/compte', 800); document.querySelector('#sortir').click(); await attendre(900);
document.querySelector('#email').value = 'b@u.cd'; document.querySelector('#mdp').value = 'Etudiant123'; submit('#f-connexion'); await attendre(2500);
ok(location.hash === '#/modules', 'connexion de l\'étudiant b');
await aller('#/scan', 1500);
reseau = false;
saisir(CODE); document.querySelector('#valider').click(); await attendre(1500);
ok(texte().includes('Enregistré hors ligne'), 'hors ligne : pointage mis en file');
const { enAttente } = await import(`${ROOT}/js/pointage.js`);
ok((await enAttente()).length === 1, 'hors ligne : 1 pointage en attente dans IndexedDB');
reseau = true; w.dispatchEvent(new w.Event('online')); await attendre(2500);
ok(toasts().includes('Pointage hors ligne envoyé') && (await enAttente()).length === 0, 'retour du réseau : pointage envoyé, file vidée');
const roster = (await api('GET', `/presence/professeur/seances/${jour.id}/presences`, { token: prof })).data;
ok(roster.lignes.find((l) => l.prenom === 'Marie')?.statut === 'present', "le serveur a bien enregistré la présence de l'étudiant b");

// ============================================================ ACTIVATION PROFESSEUR
await aller('#/compte', 800); document.querySelector('#sortir').click(); await attendre(900);
await aller('#/activation', 1200);
ok(texte().includes("Lien d'activation incomplet"), 'activation : lien sans jeton signalé');
await aller(`#/activation?jeton=${new URL(inv.lien_activation.replace('/#/', '/')).searchParams.get('jeton')}`, 1500);
ok(!!document.querySelector('#f-activation'), 'activation : formulaire pour le jeton du lien');
document.querySelector('#mdp').value = 'Nouveau1234'; document.querySelector('#mdp2').value = 'Autre12345'; submit('#f-activation'); await attendre(100);
ok(document.querySelector('#erreur').textContent.includes('différents'), 'activation : confirmation différente refusée');
document.querySelector('#mdp2').value = 'Nouveau1234'; submit('#f-activation'); await attendre(1800);
ok(location.hash === '#/connexion' && toasts().includes('Compte activé'), 'activation réussie : retour à la connexion');
ok(!!(await jeton('nouveau@u.cd', 'Nouveau1234')), 'le professeur peut maintenant se connecter');

console.log('erreurs JS:', erreurs.length ? erreurs : 'aucune');
process.exit(process.exitCode || 0);
