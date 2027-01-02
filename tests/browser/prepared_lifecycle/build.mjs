// Run from apps/auditor using its already installed dependencies; no server on the Mac.
import { build } from '../../../apps/auditor/node_modules/vite/dist/node/index.js';
import tailwindcss from '../../../apps/auditor/node_modules/@tailwindcss/vite/dist/index.mjs';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
const require=createRequire(new URL('../../../apps/auditor/package.json',import.meta.url));
await build({configFile:false,root:fileURLToPath(new URL('.',import.meta.url)),base:'/',
  resolve:{alias:[{find:'react-dom/client',replacement:require.resolve('react-dom/client')},
    {find:'react/jsx-runtime',replacement:require.resolve('react/jsx-runtime')},
    {find:'react',replacement:require.resolve('react')}]},
  plugins:[tailwindcss()],esbuild:{jsx:'automatic'},
  build:{outDir:process.argv[2],emptyOutDir:true}});
