import {
  copyFileSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import { createHash } from "node:crypto";

// Keep the PDF.js worker local, version-matched and available without a CDN.
const devWorker = process.argv.includes("--dev-worker");
const workerDir = devWorker ? "public" : "out";
mkdirSync(workerDir, { recursive: true });
copyFileSync(
  "node_modules/pdfjs-dist/legacy/build/pdf.worker.min.mjs",
  workerDir + "/pdf.worker.js",
);
for (const subset of ["latin", "latin-ext"]) {
  copyFileSync(
    "node_modules/@fontsource-variable/lora/files/lora-" + subset + "-wght-italic.woff2",
    workerDir + "/lora-" + subset + ".woff2",
  );
  copyFileSync(
    "node_modules/@fontsource-variable/manrope/files/manrope-" + subset + "-wght-normal.woff2",
    workerDir + "/manrope-" + subset + ".woff2",
  );
}
if (devWorker) process.exit(0);

const files = readdirSync("out", { recursive: true })
  .map((name) => name.replaceAll("\\", "/"))
  .filter(
    (name) =>
      name === "index.html" ||
      name.startsWith("illustrations/") ||
      name === "pdf.worker.js" ||
      (name.startsWith("_next/static/") && /\.(js|css|woff2|svg)$/.test(name)),
  )
  .sort();
const hash = createHash("sha256");
for (const file of files) hash.update(file).update(readFileSync("out/" + file));
const version = "payda-shell-" + hash.digest("hex").slice(0, 16);
const worker = `
const id='${version}';
const assets=${JSON.stringify(files.map((f) => "/" + f))};
self.addEventListener('install',e=>e.waitUntil((async()=>{
 const c=await caches.open(id);
 await c.addAll(assets.map(f=>new Request(f,{cache:'reload'})));
 await self.skipWaiting();
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
 for(const k of await caches.keys()) if(k.startsWith('payda-shell-')&&k!==id)await caches.delete(k);
 await self.clients.claim();
})()));
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url);
 if(e.request.method!=='GET'||u.origin!==self.location.origin||u.pathname.startsWith('/api/'))return;
 const path=u.pathname==='/'?'/index.html':u.pathname;
 if(!assets.includes(path))return;
 e.respondWith((async()=>{
  const c=await caches.open(id);
  if(path==='/index.html'){
    try {const r=await fetch(e.request);if(r.ok)return r;}catch{}
  }
  return await c.match(path)||fetch(e.request);
 })());
});`;
writeFileSync("out/sw.js", worker);
console.log("Offline shell", version, files.length);
