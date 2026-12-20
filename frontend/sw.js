/* Service Worker : coquille de l'application disponible hors ligne.
   - Fichiers de l'app : stale-while-revalidate (affichage immédiat, mise à jour en arrière-plan)
   - Externe (polices Google) : mis en cache à l'usage
   - /api/* : jamais mis en cache ici (les données hors ligne sont gérées côté app dans IndexedDB) */
const VERSION = 'v6';
const COQUE = `coque-${VERSION}`;
const EXTERNE = `externe-${VERSION}`;

const FICHIERS = [
  '/', '/index.html', '/manifest.json', '/assets/icon.svg', '/assets/icon-192.png', '/assets/icon-512.png', '/assets/apple-touch-icon.png', '/css/tailwind.css', '/css/app.css',
  '/js/app.js', '/js/config.js', '/js/db.js', '/js/auth.js', '/js/api.js', '/js/ui.js', '/js/router.js', '/js/sheets.js', '/js/sheets-gestion.js', '/js/widgets.js',
  '/js/pages/connexion.js', '/js/pages/accueil.js', '/js/pages/etudiants.js', '/js/pages/import.js',
  '/js/pages/compte.js', '/js/pages/autre-espace.js', '/js/pages/gestion.js', '/js/pages/professeurs.js',
  '/js/pages/comptes.js', '/js/pages/academique.js', '/js/pages/admin.js', '/js/pages/systeme.js', '/js/prof.js', '/js/pointage.js', '/js/vendor/jsQR.js', '/js/pages/etu-accueil.js', '/js/pages/etu-scan.js', '/js/pages/etu-planning.js',
  '/js/pages/etu-historique.js', '/js/pages/inscription.js', '/js/pages/activation.js', '/js/pages/prof-aujourdhui.js', '/js/pages/prof-planning.js',
  '/js/pages/prof-seance.js', '/js/pages/prof-historique.js', '/js/pages/cours.js', '/js/cloche.js', '/js/agenda.js', '/js/pages/notifications.js', '/js/pages/annonces.js', '/js/pages/direct.js', '/js/pages/rapports.js', '/js/pages/planning-seances.js', '/js/argent.js', '/js/pages/modules.js', '/js/pages/paiements.js', '/js/pages/recu.js', '/js/pages/caisse.js', '/js/pages/caisse-historique.js', '/js/pages/frais.js', '/js/periode.js', '/js/pages/suivi.js', '/js/pages/suivi-cours.js', '/js/pages/suivi-etudiant.js', '/js/pages/verification.js', '/js/pages/references.js',
];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(COQUE).then((c) => c.addAll(FICHIERS)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((cles) => Promise.all(cles.filter((c) => ![COQUE, EXTERNE].includes(c)).map((c) => caches.delete(c))))
      .then(() => self.clients.claim())
  );
});

async function staleWhileRevalidate(requete, nomCache) {
  const cache = await caches.open(nomCache);
  const enCache = await cache.match(requete);
  const reseau = fetch(requete).then((rep) => {
    if (rep && (rep.ok || rep.type === 'opaque')) cache.put(requete, rep.clone());
    return rep;
  }).catch(() => null);
  return enCache || (await reseau) || Response.error();
}

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  if (url.origin === self.location.origin) {
    if (url.pathname.startsWith('/api/')) return; // réseau direct
    if (req.mode === 'navigate') {
      e.respondWith(fetch(req).catch(() => caches.match('/index.html')));
      return;
    }
    e.respondWith(staleWhileRevalidate(req, COQUE));
  } else {
    e.respondWith(staleWhileRevalidate(req, EXTERNE));
  }
});
