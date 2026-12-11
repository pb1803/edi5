import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
const source=fileURLToPath(new URL('../../cli/bin/',import.meta.url));
const target=fileURLToPath(new URL('../bundled-cli/bin/',import.meta.url));
fs.mkdirSync(target,{recursive:true});
for(const file of ['preflight.mjs','report.mjs','hook.mjs'])fs.copyFileSync(source+file,target+file);
