#!/usr/bin/env node
// Builds the Countries screen from the INSTALLED GI Design System packages (RF-9): verifies the vendored tarballs
// and that node_modules holds real installed copies, then bundles with esbuild and copies the component CSS, the
// GI fallback theme from @gi/tokens, the Inter font (OFL-1.1) and the licenses of what is distributed.
//   node scripts/build.mjs
import { cpSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { build } from 'esbuild';
import { verifyVendor, web } from './verify-vendor.mjs';

const { problems, sums, provenance } = verifyVendor({ installed: true });
if (problems.length) { for (const p of problems) console.error(`FAIL ${p}`); process.exit(1); }
const nm = join(web, 'node_modules');
const dist = join(web, 'dist');
rmSync(dist, { recursive: true, force: true });
mkdirSync(join(dist, 'assets'), { recursive: true });
await build({ entryPoints: { main: join(web, 'src', 'main.ts') }, bundle: true, minify: true, format: 'esm', target: 'es2022', outdir: join(dist, 'assets'), legalComments: 'none', logLevel: 'warning' });
cpSync(join(web, 'src', 'index.html'), join(dist, 'index.html'));
cpSync(join(web, 'src', 'app.css'), join(dist, 'assets', 'app.css'));
cpSync(join(nm, '@gi/components/dist/components.css'), join(dist, 'assets', 'components.css'));
// Only the GI theme ships with the screen: tenant brands come from the branding service, never from this bundle.
cpSync(join(nm, '@gi/tokens/dist/themes/gi'), join(dist, 'themes', 'gi'), { recursive: true });
// The current GI revision's manifest at a fixed path, so the screen never hardcodes a revision number.
const giRevisions = readdirSync(join(dist, 'themes', 'gi')).map((d) => /^r(\d+)$/.exec(d)?.[1]).filter(Boolean).map(Number).sort((a, b) => b - a);
if (!giRevisions.length) throw new Error('@gi/tokens ships no GI theme revision');
cpSync(join(dist, 'themes', 'gi', `r${giRevisions[0]}`, 'manifest.json'), join(dist, 'themes', 'gi', 'manifest.json'));

// Inter Variable (OFL-1.1), woff2 only, the UI font decided in DESIGN-02.
const inter = join(nm, '@fontsource-variable/inter');
const css = readFileSync(join(inter, 'index.css'), 'utf8').replace(/,\s*url\([^)]*\.woff\)\s*format\('woff'\)/g, '');
mkdirSync(join(dist, 'fonts', 'inter'), { recursive: true });
for (const m of css.matchAll(/url\(\.\/files\/([^)]+\.woff2)\)/g)) cpSync(join(inter, 'files', m[1]), join(dist, 'fonts', 'inter', m[1]));
writeFileSync(join(dist, 'fonts', 'fonts.css'), `/* Inter Variable, OFL-1.1 (fontsource). Ver NOTICE.txt. */\n${css.replace(/url\(\.\/files\//g, 'url(./inter/')}`);

mkdirSync(join(dist, 'licenses'), { recursive: true });
cpSync(join(inter, 'LICENSE'), join(dist, 'licenses', 'fontsource-variable__inter.LICENSE.txt'));
cpSync(join(nm, '@gi/tokens/dist/NOTICE'), join(dist, 'licenses', 'gi-tokens.NOTICE.txt'));
writeFileSync(join(dist, 'NOTICE.txt'), 'Pantalla de Países de GI-COMMON-REFERENCE.\nTerceros distribuidos: @fontsource-variable/inter 5.3.0 (OFL-1.1), texto en licenses/.\nGI Design System: @gi/tokens, @gi/theme-engine y @gi/components 0.1.0 (propios de GI).\n');
const installed = Object.fromEntries(['tokens', 'theme-engine', 'components'].map((p) => [`@gi/${p}`, JSON.parse(readFileSync(join(nm, '@gi', p, 'package.json'), 'utf8')).version]));
writeFileSync(join(dist, 'build-info.json'), `${JSON.stringify({ installed, tarballs: Object.fromEntries(sums.map((s) => [s.file, s.sha256])), designSystemCommit: provenance.commit, fonts: readdirSync(join(dist, 'fonts', 'inter')).length }, null, 2)}\n`);
console.log(`countries web built from installed packages ${JSON.stringify(installed)} (design system ${provenance.commit.slice(0, 12)})`);
