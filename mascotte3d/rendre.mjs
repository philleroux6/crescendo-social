// Rend une vidéo « format Glitch » avec Gus, image par image.
//   node mascotte3d/rendre.mjs plan.json dossier_images [fps]
// Sert lui-même le dossier mascotte3d en HTTP (les modules ES ne marchent pas en file://),
// ouvre Chrome (CHROME ou le Chrome du Mac), écrit dossier_images/f0000.png… en 1080×1920.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer-core';

const ICI = path.dirname(fileURLToPath(import.meta.url));
const [planFichier, sortie, fpsArg] = process.argv.slice(2);
const FPS = +(fpsArg || 24);
const plan = JSON.parse(fs.readFileSync(planFichier, 'utf8'));
fs.mkdirSync(sortie, { recursive: true });

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript' };
const serveur = http.createServer((req, res) => {
  const f = path.join(ICI, decodeURIComponent(req.url.split('?')[0]));
  if (!f.startsWith(ICI) || !fs.existsSync(f)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' });
  fs.createReadStream(f).pipe(res);
}).listen(0);
const port = serveur.address().port;

const chrome = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const nav = await puppeteer.launch({ executablePath: chrome, headless: 'new',
  args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--no-sandbox'] });
const page = await nav.newPage();
await page.setViewport({ width: 720, height: 1280, deviceScaleFactor: 1.5 });
page.on('pageerror', e => console.log('ERREUR page :', e.message));
await page.goto(`http://127.0.0.1:${port}/glitch.html`, { waitUntil: 'networkidle0' });
await page.waitForFunction(() => document.title === 'pret', { timeout: 90000 });
await page.evaluate(p => window.charger(p), plan);
const duree = await page.evaluate(() => window.duree());
const n = Math.round(duree * FPS);
for (let i = 0; i < n; i++) {
  await page.evaluate(t => window.image(t), i / FPS);
  await page.screenshot({ path: path.join(sortie, `f${String(i).padStart(4, '0')}.png`) });
  if (i % 120 === 0) console.log(`  image ${i}/${n}`);
}
await nav.close(); serveur.close();
console.log(`${n} images, ${duree.toFixed(1)} s`);
