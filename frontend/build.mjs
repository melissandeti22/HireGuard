import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { transform } from "sucrase";

const entryFile = path.resolve("src/main.jsx");
const distDir = path.resolve("dist");
const assetsDir = path.join(distDir, "assets");

const modules = new Map();
const cssParts = [];

function bundleFile(filePath) {
  const absPath = path.resolve(filePath);
  if (modules.has(absPath)) return modules.get(absPath).id;

  const id = modules.size;
  const entry = { id, file: absPath, code: "", deps: {} };
  modules.set(absPath, entry);

  if (absPath.endsWith(".css")) {
    cssParts.push(fs.readFileSync(absPath, "utf8"));
    entry.code = "function(require, module, exports) { module.exports = {}; }";
    return id;
  }

  let source = fs.readFileSync(absPath, "utf8");
  source = source.replace(/process\.env\.NODE_ENV/g, '"production"');

  if (absPath.startsWith(path.resolve("src"))) {
    source = transform(source, {
      transforms: ["jsx", "imports"],
      production: true,
    }).code;
  }

  const reqFromFile = createRequire(absPath);
  const depMap = {};
  const reqRegex = /(?<![.\w$])require\(\s*["']([^"']+)["']\s*\)/g;
  let match;
  while ((match = reqRegex.exec(source)) !== null) {
    const spec = match[1];
    if (!(spec in depMap)) {
      const resolved = reqFromFile.resolve(spec);
      depMap[spec] = bundleFile(resolved);
    }
  }

  entry.code = "function(require, module, exports) {\n" + source + "\n}";
  entry.deps = depMap;
  return id;
}

const entryId = bundleFile(entryFile);

const registryEntries = Array.from(modules.values())
  .map((m) => m.id + ": [" + m.code + ", " + JSON.stringify(m.deps) + "]")
  .join(",\n");

const bundleJs = [
  "(function(modules) {",
  "  var cache = {};",
  '  var process = { env: { NODE_ENV: "production" } };',
  "  function require(id) {",
  "    if (cache[id]) return cache[id].exports;",
  "    var mod = cache[id] = { exports: {} };",
  "    var fn = modules[id][0];",
  "    var deps = modules[id][1];",
  "    function localRequire(spec) { return require(deps[spec]); }",
  "    fn(localRequire, mod, mod.exports);",
  "    return mod.exports;",
  "  }",
  "  require(" + entryId + ");",
  "})({",
  registryEntries,
  "});",
].join("\n");

fs.rmSync(distDir, { recursive: true, force: true });
fs.mkdirSync(assetsDir, { recursive: true });
fs.writeFileSync(path.join(assetsDir, "app.js"), bundleJs, "utf8");
fs.writeFileSync(path.join(assetsDir, "app.css"), cssParts.join("\n"), "utf8");

const html = [
  "<!DOCTYPE html>",
  '<html lang="en">',
  "  <head>",
  '    <meta charset="UTF-8" />',
  '    <meta name="viewport" content="width=device-width, initial-scale=1.0" />',
  "    <title>HireGuard | Explainable Recruitment Fraud Shield</title>",
  '    <link rel="preconnect" href="https://fonts.googleapis.com" />',
  '    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />',
  '    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />',
  '    <link rel="stylesheet" href="/assets/app.css" />',
  '    <script src="https://accounts.google.com/gsi/client" async defer></script>',
  "  </head>",
  "  <body>",
  '    <div id="root"></div>',
  '    <script src="/assets/app.js"></script>',
  "  </body>",
  "</html>",
].join("\n");

fs.writeFileSync(path.join(distDir, "index.html"), html, "utf8");
console.log("[OK] Built frontend/dist (" + modules.size + " modules)");
