import { JSDOM } from 'jsdom';
import fs from 'node:fs';
const ROOT = new URL('../frontend', import.meta.url).pathname;  // lancer depuis un dossier où jsdom est installé
const API = 'http://127.0.0.1:8000/api';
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
const ok = (c, m) => { console.log((c ? 'OK   ' : 'FAIL ') + m); if (!c) process.exitCode = 1; };
const aller = async (h, ms = 1500) => { location.hash = h; await attendre(ms); };
const submit = (sel) => document.querySelector(sel).dispatchEvent(new w.Event('submit', { cancelable: true }));
const libellesNav = () => [1, 2, 3, 4].map((i) => document.querySelector(`#nav-${i}`).textContent.trim()).join('|');

// ---------- mise en place côté API (section : crée un cours qui a lieu MAINTENANT)
const api = async (m, p, { token, json } = {}) => {
  const r = await vraiFetch(`${API}${p}`, { method: m, headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(json ? { 'Content-Type': 'application/json' } : {}) }, body: json ? JSON.stringify(json) : undefined });
  return { status: r.status, data: await r.json().catch(() => null) };
};
const connexionApi = async (email, mdp) => {
  const r = await vraiFetch(`${API}/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: new URLSearchParams({ username: email, password: mdp }) });
  return (await r.json()).access_token;
};
const sec = await connexionApi('sec@u.cd', 'Section123');
const classe = (await api('GET', '/presence/classes', { token: sec })).data[0];
const annee = (await api('GET', '/presence/annees', { token: sec })).data.find((a) => a.est_courante);
const prof = (await api('GET', '/presence/professeurs', { token: sec })).data.items[0];
const tz = 'Africa/Kinshasa'; const maintenant = new Date();
const hhmm = (d) => d.toLocaleTimeString('fr-FR', { timeZone: tz, hour: '2-digit', minute: '2-digit', hour12: false });
const jours = { Monday: 1, Tuesday: 2, Wednesday: 3, Thursday: 4, Friday: 5, Saturday: 6, Sunday: 7 };
const jour = jours[maintenant.toLocaleDateString('en-US', { timeZone: tz, weekday: 'long' })];
const r = await api('POST', '/presence/cours', { token: sec, json: { classe_id: classe.id, semestre_id: annee.semestres.find((s) => s.numero === 1).id, professeur_id: prof.id, code: 'INF999', intitule: 'Réseaux avancés',
  creneaux: [{ jour_semaine: jour, heure_debut: hhmm(new Date(+maintenant - 2 * 60000)), heure_fin: hhmm(new Date(+maintenant + 50 * 60000)) }] } });
ok(r.status === 201, `cours du moment créé (${r.status})`);

await import(`${ROOT}/js/app.js`);
await attendre(300);

// ---------- connexion professeur
document.querySelector('#email').value = 'prof@u.cd'; document.querySelector('#mdp').value = 'Prof12345'; submit('#f-connexion'); await attendre(2200);
ok(location.hash === '#/modules' && document.body.dataset.espace === 'professeur', 'le professeur arrive sur l\'écran Modules');
ok(libellesNav() === "Aujourd'hui|Planning|Historique|Compte", `navigation professeur : ${libellesNav()}`);
ok(document.querySelector('#fab').getAttribute('aria-label') === 'Lancer la séance', 'bouton central : lancer la séance');
for (const h of ['#/accueil', '#/admin', '#/comptes', '#/gestion', '#/etudiants']) { await aller(h, 500); ok(location.hash === '#/modules', `${h} → redirigé vers son espace`); }
await aller('#/prof', 1800);
ok(texte().includes('INF101') && texte().includes('Clôturée') && texte().includes('INF999') && texte().includes('À lancer'), 'séances du jour : une clôturée, une à lancer');
ok(/style="[^"]*#[0-9a-fA-F]{6}/.test(document.querySelector('#vue').innerHTML), 'code couleur de la section');

await aller('#/planning', 1800);
ok(texte().includes('INF101') && texte().includes('INF999') && /style="[^"]*#[0-9a-fA-F]{6}/.test(document.querySelector('#vue').innerHTML), 'emploi du temps coloré');
await aller('#/historique', 1800);
ok(texte().includes('Algorithmique') && texte().includes('2 / 3') && texte().includes('non lancée'), 'historique : bilan 2 / 3 et séance non lancée signalée');

// ---------- lancement
await aller('#/prof', 1500);
document.querySelector('#fab').click(); await attendre(1500);
ok(location.hash.startsWith('#/seance/'), 'le bouton central ouvre la prochaine séance');
const id = location.hash.split('/')[2];
ok(texte().includes('INF999') && !!document.querySelector('[data-lancer="qr_code"]') && !!document.querySelector('[data-lancer="manuel"]'), 'séance à lancer : choix QR / appel manuel');
document.querySelector('[data-lancer="qr_code"]').click(); await attendre(2500);
ok(!!document.querySelector('#bloc-qr svg') && texte().includes('En cours'), 'séance lancée : QR affiché');
const code = document.querySelector('#bloc-qr [aria-label^="Code"]').getAttribute('aria-label').replace('Code ', '');
ok(/^[A-Z2-9]{6}$/.test(code), `code de séance lisible (${code})`);

// ---------- un étudiant pointe : le compteur monte en direct
const etu = await connexionApi('a@u.cd', 'Etudiant123');
const p = await api('POST', '/presence/etudiant/pointer', { token: etu, json: { code: `${id}:${code}`, latitude: -4.325, longitude: 15.3222 } });
ok(p.status === 201, `l'étudiant pointe (${p.status})`);
await attendre(6500);
ok(/1\s*sur 3/.test(document.querySelector('#bloc-compteur').textContent), 'compteur en direct : 1 sur 3 sans recharger la page');
ok(texte().includes('Présent'), "la liste montre l'étudiant présent");

// ---------- appel manuel
const attente = [...document.querySelectorAll('[data-ligne]')].filter((l) => l.textContent.includes('En attente'));
ok(attente.length === 2, 'deux étudiants en attente');
attente[0].querySelector('[data-action="present"]').click(); await attendre(1500);
ok(/2\s*sur 3/.test(document.querySelector('#bloc-compteur').textContent), 'appel manuel : présent → 2 sur 3');
const reste = [...document.querySelectorAll('[data-ligne]')].find((l) => l.textContent.includes('En attente'));
reste.querySelector('[data-action="autre"]').click(); await attendre(200);
ok(!feuille().includes('Retard') && feuille().includes('Excusé'), 'statuts proposés : absent et excusé, plus de retard');
[...document.querySelectorAll('#feuille-racine [data-statut]')].find((b) => b.dataset.statut === 'absent').click(); await attendre(1500);
ok(/2\s*sur 3/.test(document.querySelector('#bloc-compteur').textContent) && texte().includes('Absent'), 'appel manuel : absent');

// ---------- validation en deux temps
const v = document.querySelector('#valider'); v.click(); await attendre(60);
ok(v.textContent.includes('Confirmer'), 'validation : première étape demande confirmation');
v.click(); await attendre(2500);
ok(texte().includes('Clôturée') && !document.querySelector('#valider') && !document.querySelector('[data-action="present"]'), 'liste validée : séance clôturée, lecture seule');
ok(/2\s*sur 3/.test(document.querySelector('#bloc-compteur').textContent), 'bilan : 2 présents sur 3');
const rep = await api('POST', '/presence/etudiant/pointer', { token: await connexionApi('b@u.cd', 'Etudiant123'), json: { code: `${id}:${code}`, latitude: -4.325, longitude: 15.3222 } });
ok(rep.status === 404, 'plus de pointage après clôture');

await aller('#/historique', 1800);
ok(texte().includes('Réseaux avancés') && (texte().match(/2 \/ 3/g) || []).length >= 2, 'historique : la séance terminée apparaît');
await aller('#/compte', 800);
document.querySelector('#sortir').click(); await attendre(900);
ok(location.hash === '#/connexion' && !localStorage.getItem('erp.refresh'), 'déconnexion');

console.log('erreurs JS:', erreurs.length ? erreurs : 'aucune');
process.exit(process.exitCode || 0);
