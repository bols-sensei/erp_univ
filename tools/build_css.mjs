// Compile Tailwind localement (aucun CDN) : node tools/build_css.mjs  (ou : npm run build:css)
// Lit frontend/css/tailwind.src.css, repère les classes dans index.html et js/**/*.js, écrit frontend/css/tailwind.css.
import { compile } from 'tailwindcss';
import { createRequire } from 'node:module';
import { readFileSync, writeFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';

const require = createRequire(import.meta.url);
const RACINE = resolve(dirname(new URL(import.meta.url).pathname), '..');
const FRONT = join(RACINE, 'frontend');
const SOURCE = join(FRONT, 'css', 'tailwind.src.css');
const SORTIE = join(FRONT, 'css', 'tailwind.css');

function fichiers(dossier, sortie = []) {
  for (const nom of readdirSync(dossier)) {
    const chemin = join(dossier, nom);
    if (statSync(chemin).isDirectory()) { if (nom !== 'vendor') fichiers(chemin, sortie); }
    else if (/\.(js|html)$/.test(nom)) sortie.push(chemin);
  }
  return sortie;
}

const candidats = new Set();
for (const f of [join(FRONT, 'index.html'), ...fichiers(join(FRONT, 'js'))]) {
  for (const m of readFileSync(f, 'utf8').matchAll(/[A-Za-z0-9_\-:\/.\[\]%#()!@&>*=,+]+/g)) candidats.add(m[0]);
}

const compilateur = await compile(readFileSync(SOURCE, 'utf8'), {
  base: dirname(SOURCE),
  async loadStylesheet(id, base) {
    const chemin = id === 'tailwindcss' ? require.resolve('tailwindcss/index.css')
      : id.startsWith('tailwindcss/') ? require.resolve(id.endsWith('.css') ? id : `${id}.css`)
      : resolve(base, id);
    return { path: chemin, base: dirname(chemin), content: readFileSync(chemin, 'utf8') };
  },
});
const css = compilateur.build([...candidats]);
writeFileSync(SORTIE, css);
console.log(`tailwind.css : ${(css.length / 1024).toFixed(1)} Ko (${candidats.size} candidats analysés)`);
