// Empreintes sha384 des modules three.js chargés depuis le CDN, pour le champ "integrity"
// de l'importmap de web/index.html. À relancer après un changement de version de three.js :
// ouvrir la page (python3 tools/serve.py), coller ce fichier dans la console, puis remplacer
// le bloc "integrity" de l'importmap par l'objet affiché.
// Part de src/main.js et suit tous les imports (locaux et CDN), via l'importmap de la page.
(async () => {
  const { imports } = JSON.parse(document.querySelector('script[type="importmap"]').textContent);
  const IMPORT = /(?:\bfrom\s*|\bimport\s*\(?\s*)['"]([^'"]+)['"]/g;
  const resolve = (spec, base) => {
    if (/^(\.|\/|https?:)/.test(spec)) return new URL(spec, base).href;
    if (imports[spec]) return imports[spec];
    const prefix = Object.keys(imports).filter((k) => k.endsWith('/') && spec.startsWith(k))
      .sort((a, b) => b.length - a.length)[0];
    return prefix ? imports[prefix] + spec.slice(prefix.length) : null;
  };
  const b64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)));
  const seen = new Set();
  const integrity = {};
  const todo = [new URL('src/main.js', location.href).href];
  while (todo.length) {
    const url = todo.pop();
    if (seen.has(url)) continue;
    seen.add(url);
    const body = await (await fetch(url, { cache: 'no-store' })).arrayBuffer();
    if (new URL(url).origin !== location.origin) {
      integrity[url] = `sha384-${b64(await crypto.subtle.digest('SHA-384', body))}`;
    }
    for (const [, spec] of new TextDecoder().decode(body).matchAll(IMPORT)) {
      const dep = resolve(spec, url);
      // .js seulement : les commentaires de three.js citent des URL d'exemple (textures, .bin)
      if (dep?.endsWith('.js') && !seen.has(dep)) todo.push(dep);
    }
  }
  const sorted = Object.fromEntries(Object.entries(integrity).sort(([a], [b]) => a.localeCompare(b)));
  console.log(JSON.stringify(sorted, null, 2));
  return sorted;
})();
