/* Étudiant : pointer sa présence. Scan du QR (BarcodeDetector, sinon décodeur jsQR) ou saisie du code, + position GPS.
   Sans réseau, le pointage est mis en file et envoyé au retour de la connexion. */
import { api } from '../api.js';
import { enfiler } from '../pointage.js';
import { naviguer } from '../router.js';
import { BTN_PRIMAIRE, BTN_SECONDAIRE, chip, html, icon, monter, toast } from '../ui.js';

const PAYLOAD = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}:[A-Z2-9]{6}$/i;
const CODE = /^[A-Z2-9]{6}$/;

const chargerJsQr = () => (window.jsQR ? Promise.resolve() : new Promise((ok, ko) => {
  const s = document.createElement('script'); s.src = '/js/vendor/jsQR.js'; s.onload = ok; s.onerror = ko; document.head.append(s);
}));

const position = () => new Promise((ok, ko) => {
  if (!navigator.geolocation) return ko(new Error("La géolocalisation n'est pas disponible sur cet appareil"));
  navigator.geolocation.getCurrentPosition(
    (p) => ok({ latitude: p.coords.latitude, longitude: p.coords.longitude, precision: p.coords.accuracy, t: Date.now() }),
    (e) => ko(new Error(e.code === 1 ? 'Autorisez la localisation pour pouvoir pointer' : 'Position introuvable : approchez-vous d\'une fenêtre et réessayez')),
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 20000 });
});

export async function rendre(racine) {
  let flux = null; let minuteur = null; let envoi = false; let pos = null; let erreurGps = null;
  monter(racine, html`<div class="mx-auto max-w-md space-y-4">
    <section id="bloc-camera" class="relative aspect-square overflow-hidden rounded-3xl bg-slate-900 shadow-sm">
      <video id="video" playsinline muted class="h-full w-full object-cover"></video>
      <div class="pointer-events-none absolute inset-0 flex items-center justify-center"><div class="h-2/3 w-2/3 rounded-3xl border-4 border-white/80"></div></div>
      <p id="msg-camera" class="absolute inset-x-0 bottom-0 bg-slate-900/70 p-3 text-center text-sm font-medium text-white">Démarrage de la caméra</p></section>
    <section class="space-y-3 rounded-3xl bg-white p-5 shadow-sm">
      <div class="flex items-center justify-between gap-3"><label for="code" class="text-sm font-medium text-slate-700">Code de la séance</label><span id="etat-gps"></span></div>
      <input id="code" type="text" maxlength="6" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="ABC234"
        class="num block w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-center text-3xl font-extrabold uppercase tracking-[.25em] placeholder:text-slate-300 focus:border-blue-600 focus:outline-none focus:ring-4 focus:ring-blue-600/15">
      <button type="button" id="valider" class="${BTN_PRIMAIRE} w-full">Valider le code</button></section></div>`);
  const video = racine.querySelector('#video'); const msg = racine.querySelector('#msg-camera');

  // ------------------------------------------------------------ position
  const majGps = () => monter(racine.querySelector('#etat-gps'), erreurGps ? chip('Position indisponible', 'rouge') : pos ? chip(`Position prête, ±${Math.round(pos.precision)} m`, 'vert') : chip('Position en cours', 'orange'));
  majGps();
  position().then((p) => { pos = p; majGps(); }).catch((e) => { erreurGps = e.message; majGps(); });

  // ------------------------------------------------------------ résultat
  const carte = (ton, ic, titre, detail, boutons) => {
    arreter();
    const fonds = { vert: 'bg-green-50 text-green-700', rouge: 'bg-red-50 text-red-700', orange: 'bg-orange-50 text-orange-700', bleu: 'bg-blue-50 text-blue-700' };
    monter(racine, html`<div class="mx-auto max-w-md space-y-4"><section class="rounded-3xl bg-white p-8 text-center shadow-sm">
      <span class="mx-auto flex h-20 w-20 items-center justify-center rounded-full ${fonds[ton]}">${icon(ic, 'h-11 w-11')}</span>
      <h2 class="mt-5 text-2xl font-extrabold tracking-tight">${titre}</h2><p class="mt-2 text-slate-600">${detail}</p></section>${boutons}</div>`);
    racine.querySelector('[data-fin]')?.addEventListener('click', () => naviguer('#/etu'));
    racine.querySelector('[data-retour]')?.addEventListener('click', () => naviguer('#/scan'));
  };
  const btnFin = html`<button type="button" data-fin class="${BTN_PRIMAIRE} w-full">Terminer</button>`;
  const btnDeux = html`<div class="grid grid-cols-2 gap-3"><button type="button" data-retour class="${BTN_PRIMAIRE}">Réessayer</button><button type="button" data-fin class="${BTN_SECONDAIRE}">Terminer</button></div>`;

  async function pointer(brut) {
    if (envoi) return;
    envoi = true; arreter();
    const code = brut.trim();
    try {
      const p = pos && Date.now() - pos.t < 30000 ? pos : await position();
      try {
        const r = await api.post('/presence/etudiant/pointer', { code, latitude: p.latitude, longitude: p.longitude, pointe_hors_ligne: false });
        carte(r.statut === 'retard' ? 'orange' : 'vert', 'check', 'Présence enregistrée', r.statut === 'retard' ? 'Vous êtes noté en retard.' : 'Vous êtes noté présent.', btnFin);
      } catch (e) {
        if (e.horsLigne) {
          await enfiler({ code, latitude: p.latitude, longitude: p.longitude });
          carte('orange', 'check', 'Enregistré hors ligne', "Votre pointage sera envoyé dès le retour du réseau, tant que la séance est ouverte.", btnFin);
        } else if (e.statut === 409) carte('bleu', 'check', 'Déjà enregistrée', e.message, btnFin);
        else carte('rouge', 'alerte', e.statut === 403 ? 'Hors du périmètre' : 'Pointage refusé', e.message, btnDeux);
      }
    } catch (e) { carte('rouge', 'alerte', 'Position nécessaire', e.message, btnDeux); }
  }

  // ------------------------------------------------------------ saisie du code
  racine.querySelector('#code').addEventListener('input', (e) => { e.target.value = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''); });
  const valider = () => { const c = racine.querySelector('#code').value.trim().toUpperCase(); if (CODE.test(c)) pointer(c); else toast('Le code comporte 6 caractères', 'alerte'); };
  racine.querySelector('#valider').addEventListener('click', valider);
  racine.querySelector('#code').addEventListener('keydown', (e) => { if (e.key === 'Enter') valider(); });

  // ------------------------------------------------------------ caméra
  function arreter() {
    clearInterval(minuteur); minuteur = null;
    flux?.getTracks().forEach((t) => t.stop()); flux = null;
  }
  async function demarrerCamera() {
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error('indisponible');
      flux = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false });
      video.srcObject = flux; await video.play();
      const detecteur = 'BarcodeDetector' in window ? new window.BarcodeDetector({ formats: ['qr_code'] }) : null;
      if (!detecteur) await chargerJsQr();
      const toile = document.createElement('canvas'); const ctx = toile.getContext('2d', { willReadFrequently: true });
      msg.textContent = 'Placez le QR code dans le cadre';
      minuteur = setInterval(async () => {
        if (!racine.isConnected) return arreter();   // page quittée : on libère la caméra
        if (envoi || video.readyState < 2) return;
        let valeur = null;
        if (detecteur) { try { valeur = (await detecteur.detect(video))[0]?.rawValue; } catch { /* image pas prête */ } }
        else if (window.jsQR) {
          toile.width = 480; toile.height = Math.round((480 * video.videoHeight) / video.videoWidth) || 480;
          ctx.drawImage(video, 0, 0, toile.width, toile.height);
          const img = ctx.getImageData(0, 0, toile.width, toile.height);
          valeur = window.jsQR(img.data, img.width, img.height, { inversionAttempts: 'dontInvert' })?.data;
        }
        if (valeur && PAYLOAD.test(valeur)) pointer(valeur.trim());
      }, 250);
    } catch (e) {
      msg.textContent = e.name === 'NotAllowedError' ? 'Caméra refusée : saisissez le code affiché' : 'Scan indisponible : saisissez le code affiché';
      racine.querySelector('#code').focus();
    }
  }
  demarrerCamera();
  window.addEventListener('hashchange', arreter, { once: true });
}
