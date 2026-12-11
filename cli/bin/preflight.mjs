#!/usr/bin/env node
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {manageHook} from './hook.mjs';
import {printReport} from './report.mjs';
const LIMIT=300, FILE_LIMIT=100_000, TOTAL_LIMIT=2_000_000;
const exclude=new Set(['.git','node_modules','vendor','dist','build','__pycache__','.venv','venv','.next','coverage','target']);
const supported=/\.(?:pyi?|[cm]?jsx?|tsx?|json|toml|ya?ml|sol)$/i;
const safe=p=>typeof p==='string'&&p.length<=1024&&!p.includes('\\')&&!p.includes('\0')&&!p.startsWith('/')&&!/^[A-Za-z]:/.test(p)&&p.split('/').every(x=>x&&x!=='.'&&x!=='..');
const eligible=p=>safe(p)&&!p.split('/').some(x=>exclude.has(x))&&!/(?:^|\/)(?:package-lock\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock)$/.test(p)&&!p.endsWith('.min.js')&&(supported.test(p)||/(?:^|\/)(?:requirements\.txt|Dockerfile|Makefile|Pipfile)$/.test(p));
const hash=s=>createHash('sha256').update(s).digest('hex');
const printable=s=>String(s).replace(/[\x00-\x1f\x7f-\x9f]/g,'?');
function git(cwd,args,limit=8_000_000){const r=spawnSync('git',args,{cwd,encoding:null,maxBuffer:limit,timeout:15000,windowsHide:true});if(r.error?.code==='ENOENT')throw Error('Git is not installed or is not available on PATH. Install Git and restart the terminal.');if(r.error?.code==='ETIMEDOUT')throw Error('Git command timed out: '+args[0]);if(r.error||r.status!==0)throw Error('Git command failed ('+args.join(' ')+')'+(r.stderr?': '+new TextDecoder().decode(r.stderr).trim():''));return r.stdout;}
function root(){try{return git(process.cwd(),['rev-parse','--show-toplevel']).toString().trim()}catch(e){if(/not a git repository/i.test(e.message))throw Error('No Git repository found. Run this command from inside a Git repository.');throw e}}
function resolve(cwd,ref){if(!/^[A-Za-z0-9][A-Za-z0-9_./~^@{}-]{0,99}$/.test(ref)||ref.includes('..'))throw Error('Invalid Git reference: '+printable(ref));try{return git(cwd,['rev-parse','--verify','--end-of-options',ref+'^{commit}']).toString().trim()}catch{throw Error('Git reference not found or unavailable: '+printable(ref)+'. Check the name or fetch its commit.') }}
function snapshot(cwd,ref){
 const records=ref===null?git(cwd,['ls-files','--stage','-z']).toString():ref===''?'':git(cwd,['ls-tree','-r','-z',ref]).toString();
 const files={},inventory={},omissions={},conflicts=[];let total=0,eligibleCount=0;const omit=k=>omissions[k]=(omissions[k]||0)+1;
 for(const record of records.split('\0')){if(!record)continue;const at=record.indexOf('\t');if(at<0)continue;const p=record.slice(at+1);if(!eligible(p))continue;const [mode,a,b]=record.slice(0,at).split(' ');const oid=ref===null?a:b;const stage=ref===null?b:'0';
  if(stage!=='0'){if(!conflicts.includes(p))conflicts.push(p);continue;}eligibleCount++;inventory[p]=oid;
  if(!['100644','100755'].includes(mode)){omit('non_regular');continue;}if(Object.keys(files).length>=LIMIT){omit('file_count');continue;}
  try{const size=Number(git(cwd,['cat-file','-s',oid],1000).toString());if(!Number.isSafeInteger(size)||size<0||size>FILE_LIMIT){omit('file_size');continue;}if(total+size>TOTAL_LIMIT){omit('total_bytes');continue;}const bytes=git(cwd,['cat-file','blob',oid],FILE_LIMIT+1024);const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);if(text.includes('\0')){omit('binary');continue;}files[p]=text;total+=bytes.length;}catch{omit('unreadable')}
 }
 if(conflicts.length)omissions.unmerged=conflicts.length;
 return {files,inventory,omissions,eligibleCount,conflicts};
}
const countOmitted=s=>Object.values(s.omissions).reduce((a,b)=>a+b,0);
function localInspect(snap,aliases={}){const findings=[],edges=[];const files=snap.files;const rule=(file,line,id,severity,message,key)=>findings.push({file,line,rule:id,severity,message,fingerprint:hash(JSON.stringify([aliases[file]??file,id,key||message]))});
 for(const [file,text] of Object.entries(files)){
  for(const [n,line] of text.split('\n').entries()){
   if(/(?:\b(?:api[_-]?key|password|token|secret|private[_-]?key)\s*['"]?\s*[:=]\s*['"][^'"\n]{8,}['"]|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)/i.test(line))rule(file,n+1,'possible-secret','high','Possible hardcoded credential (redacted).',hash(line.trim()));
   if(/^\s*(?:<<<<<<< |=======\s*$|>>>>>>> )/.test(line))rule(file,n+1,'merge-conflict','high','Unresolved merge conflict.',line.trim());
   if(/\bos\.system\s*\(|\bshell\s*=\s*True\b|\beval\s*\(/.test(line))rule(file,n+1,'suspicious-execution','medium','Potentially unsafe execution; review input trust.',hash(line.trim()));
  }
  if(file.endsWith('package.json'))try{const d=JSON.parse(text);if(!d||typeof d!=='object'||Array.isArray(d))throw Error();}catch{rule(file,null,'invalid-manifest','high','Invalid package.json.');}
  if(/\.[cm]?[jt]sx?$/.test(file))for(const m of text.matchAll(/(?:\bfrom\s*|\bimport\s*(?:\(\s*)?|\brequire\s*\(\s*)["']([^"'\n]+)["']/g)){
   const t=m[1];if(!t.startsWith('.'))continue;const name=path.posix.normalize(path.posix.join(path.posix.dirname(file),t));const ext=['.ts','.tsx','.js','.jsx','.mjs','.cjs','.json'];const opts=[name,...ext.map(e=>name+e),...ext.map(e=>name+'/index'+e),...(/\.js$/.test(name)?['.ts','.tsx'].map(e=>name.slice(0,-3)+e):[])];const dest=opts.find(p=>Object.hasOwn(files,p));if(dest&&dest!==file)edges.push([dest,file]);else if(!dest&&!countOmitted(snap)&&!(/\.(?:css|scss|svg|png|jpg|wasm|vue|svelte|html)$/.test(t)))rule(file,text.slice(0,m.index).split('\n').length,'unresolved-relative-import','medium','Relative import does not resolve in supported files.',t);
  }
 }
 for(const file of snap.conflicts)rule(file,null,'unmerged-index','high','Git index contains unmerged entries.');
 return {findings,edges};
}
function exactMoves(a,b){if(countOmitted(a)||countOmitted(b))return {};const removed=new Map(),added=new Map();const group=(map,p,s)=>{const k=path.posix.extname(p)+':'+hash(s);map.set(k,[...(map.get(k)||[]),p])};for(const [p,s] of Object.entries(a.files))if(!Object.hasOwn(b.inventory,p))group(removed,p,s);for(const [p,s] of Object.entries(b.files))if(!Object.hasOwn(a.inventory,p))group(added,p,s);return Object.fromEntries([...removed].filter(([k,v])=>v.length===1&&added.get(k)?.length===1).map(([k,v])=>[v[0],added.get(k)[0]]))}
function localReport(a,b){const moves=exactMoves(a,b),x=localInspect(a,moves),y=localInspect(b);const counts=new Map();for(const f of x.findings)counts.set(f.fingerprint,(counts.get(f.fingerprint)||0)+1);const introduced=[],pre_existing=[];for(const f of y.findings){const n=counts.get(f.fingerprint)||0;if(n){counts.set(f.fingerprint,n-1);pre_existing.push(f)}else if(Object.hasOwn(a.files,f.file)||!Object.hasOwn(a.inventory,f.file))introduced.push(f)}const resolved=[];for(const f of x.findings){const n=counts.get(f.fingerprint)||0;if(n&&(Object.hasOwn(b.files,f.file)||!Object.hasOwn(b.inventory,f.file))){counts.set(f.fingerprint,n-1);resolved.push(f)}}const changed=[...new Set([...Object.keys(a.inventory),...Object.keys(b.inventory),...b.conflicts])].filter(p=>a.inventory[p]!==b.inventory[p]||b.conflicts.includes(p)).sort();const graph=new Map();for(const [d,c] of [...x.edges,...y.edges]){if(!graph.has(d))graph.set(d,new Set());graph.get(d).add(c)}const visited=new Set(changed),queue=changed.map(p=>[p]),impact=[];while(queue.length){const via=queue.shift();for(const f of graph.get(via.at(-1))||[]){if(visited.has(f))continue;visited.add(f);const next=[...via,f];impact.push({file:f,via:next});queue.push(next)}}return {coverage:{base:{indexed:Object.keys(a.files).length,eligible:a.eligibleCount,skipped:a.omissions},head:{indexed:Object.keys(b.files).length,eligible:b.eligibleCount,skipped:b.omissions},complete_supported_scope:!countOmitted(a)&&!countOmitted(b)},renames:Object.entries(moves).map(([from,to])=>({from,to})),changed_files:changed,changed_count:changed.length,impact_paths:impact,impacted_count:impact.length,dependency_edges:y.edges.length,introduced,pre_existing,resolved,counts:{introduced:introduced.length,pre_existing:pre_existing.length,resolved:resolved.length},static_risk:introduced.some(f=>f.severity==='high')?'High':introduced.length?'Medium':'No new findings',prediction:null,limitations:['Offline scan uses lightweight rules and relative JS/TS imports only; no AST, trained model, vulnerability database or execution. Use explicit server mode for richer analysis.','Only supported staged files within limits are analyzed.']}}
function help(){console.log(`Preflight 0.6.1 — review before committing

  preflight init --local             configure offline checks
  preflight init --server --send-source  use public academic server (public code only)
  preflight init --api URL --send-source  use trusted backend
  preflight scan                     review staged changes
  preflight check                    scan and fail on high findings
  preflight scan --verbose           show model details
  preflight scan --json              machine-readable report
  preflight scan --output report.json save JSON; --overwrite replaces an existing file
  preflight scan --staged-summary    summarize staged paths only (no source upload)
  preflight status                   show repository settings
  preflight doctor                   check Git and backend health (no source upload)
  preflight hook install | uninstall  optional pre-commit gate
  preflight scan --head REF [--base REF]   review committed changes
  preflight scan --api URL --send-source [--diff-only]
  preflight scan --local              override server settings

Default is offline; server mode requires explicit consent. Never send
confidential code or credentials to the public service. Configuration is
local to this Git repository. Exit 1: opted-in high finding gate.
Exit 2: incomplete scan or error. No guarantee of CI success.

Examples:
  preflight scan --output review.json
  preflight scan --staged-summary
  preflight scan --json --head HEAD --base HEAD~1`)}
const DEFAULT_API='https://preflight-repository-intelligence.onrender.com';
function publicEndpoint(url){return new URL(url).origin===new URL(DEFAULT_API).origin}
function ensurePublicSafe(a,b,url){if(!publicEndpoint(url))return;if([a,b].some(s=>localInspect(s).findings.some(f=>f.rule==='possible-secret')))throw Error('Possible credential detected. Source was not sent to public server. Use local or trusted private backend and inspect credentials.');}
async function doctor(){const cwd=root();const api=readSetting(cwd,'preflight.api');const nodeMajor=Number(process.versions.node.split('.')[0]);console.log('Preflight 0.6.1\nRepository: '+printable(cwd)+'\nGit: '+printable(git(cwd,['--version']).toString().trim())+'\nNode: '+process.version);if(nodeMajor<18)throw Error('Unsupported Node.js version '+process.version+'. Preflight requires Node.js 18 or newer.');if(!api){console.log('Offline mode; no source transmission.');return}try{const url=trustedURL(api);const res=await fetch(url+'/health/models',{redirect:'error',signal:AbortSignal.timeout(45000)});if(!res.ok)throw Error('HTTP '+res.status);const data=await res.json();console.log('Server reachable: '+printable(url));console.log('Loaded models: '+Object.entries(data.loaded||{}).filter(([,v])=>v===true).map(([k])=>printable(k)).join(', '));}catch(e){const detail=e.name==='AbortError'||e.name==='TimeoutError'?'request timed out':e.cause?.code||e.name==='TypeError'?'network request failed':e.message;throw Error('Backend health unavailable: '+printable(detail)+'; verify the configured endpoint and network connection.')}}
function readSetting(cwd,key){const r=spawnSync('git',['config','--local','--get',key],{cwd,encoding:'utf8',timeout:5000,windowsHide:true});if(r.status===1)return '';if(r.status!==0||r.error)throw Error('Cannot read local Git configuration');return r.stdout.trim()}
function setSetting(cwd,key,value){git(cwd,['config','--local',key,value])}
function init(args){const cwd=root();if(args.length===1&&args[0]==='--local'){setSetting(cwd,'preflight.api','');console.log('Preflight configured: offline static checks. No source upload.');return}
let api;if(args.length===2&&args[0]==='--server'&&args[1]==='--send-source')api=DEFAULT_API;else if(args.length===3&&args[0]==='--api'&&args[2]==='--send-source')api=trustedURL(args[1]);else throw Error('Choose init --local, init --server --send-source (public code only), or init --api URL --send-source.');
setSetting(cwd,'preflight.api',api);console.log('Preflight configured: '+printable(api)+'\nFuture scans send supported source to this server. Use only authorized, non-confidential code. Reset with preflight init --local.')}
function opts(args){const o={};if(!args.length||args[0]==='--help'||args[0]==='-h'||args[1]==='--help'){help();return null}if(args[0]==='--version'){console.log('0.6.1');return null}if(!['scan','check'].includes(args[0]))throw Error('Use preflight --help');if(args[0]==='check')o['--fail-on-high']=true;for(let i=1;i<args.length;i++){const k=args[i];if(['--json','--verbose','--local','--fail-on-high','--send-source','--diff-only','--staged-summary','--plain','--overwrite'].includes(k))o[k]=true;else if(['--head','--base','--api','--output'].includes(k)){if(!args[i+1]||args[i+1].startsWith('--'))throw Error('Missing value for '+k);o[k]=args[++i]}else throw Error('Unknown option '+k)}if(o['--base']&&!o['--head'])throw Error('--base requires --head');if(Boolean(o['--api'])!==Boolean(o['--send-source']))throw Error('Explicit server mode requires both --api and --send-source');if(o['--local']&&(o['--api']||o['--diff-only']))throw Error('--local conflicts with server mode');if(o['--staged-summary']&&o['--fail-on-high'])throw Error('--staged-summary cannot be combined with check or --fail-on-high; run a full scan to enforce the gate');if(o['--staged-summary']&&(o['--json']||o['--verbose']||o['--head']||o['--base']||o['--api']||o['--send-source']||o['--diff-only']||o['--output']||o['--overwrite']))throw Error('--staged-summary only summarizes the staged index; remove other scan options');if(o['--output']&&o['--output']==='-')throw Error('--output must be a file path; use --json for stdout');if(o['--overwrite']&&!o['--output'])throw Error('--overwrite requires --output PATH');return o}
async function remote(a,b,url){const u=new URL(url);if(u.username||u.password||u.search||u.hash||!(u.protocol==='https:'||(u.protocol==='http:'&&['localhost','127.0.0.1','[::1]'].includes(u.hostname))))throw Error('Use HTTPS or a local HTTP backend without credentials/query parameters');const files=s=>Object.entries(s.files).map(([path,content])=>({path,content}));const body=JSON.stringify({base:files(a),head:files(b),base_omitted:countOmitted(a),head_omitted:countOmitted(b)});if(Buffer.byteLength(body)>850_000)throw Error('Snapshot too large for remote API; run offline or analyze a smaller repository');const response=await fetch(u.href.replace(/\/$/,'')+'/api/repository/snapshots',{method:'POST',headers:{'Content-Type':'application/json'},body,redirect:'error',signal:AbortSignal.timeout(55000)});if(!response.ok)throw Error('Prediction server returned HTTP '+response.status);const data=await response.json();if(!data.coverage||!data.counts||!Array.isArray(data.introduced))throw Error('Unexpected server response');return data}
function trustedURL(url){const u=new URL(url);if(u.username||u.password||u.search||u.hash||!(u.protocol==='https:'||(u.protocol==='http:'&&['localhost','127.0.0.1','[::1]'].includes(u.hostname))))throw Error('Use HTTPS or local HTTP without credentials/query parameters');return u.href.replace(/\/$/,'')}
async function diffOnly(cwd,base,head,url){
 const u=trustedURL(url);const flags=['--no-ext-diff','--no-textconv','--no-color','--unified=3'];
 // Git's actual staged patch, including deletions. Do not invoke external diff tools.
 const args=head?(base?['diff',...flags,base,head,'--']:['show',...flags,'--format=',head,'--']):['diff','--cached',...flags,...(base?[base]:[]),'--'];
 const bytes=git(cwd,args,301024);if(bytes.length>300000)throw Error('Actual diff exceeds 300KB; split the change');
 const diff=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
 if(publicEndpoint(url)&&/(?:\\b(?:api[_-]?key|password|token|secret|private[_-]?key)\\s*['"]?\\s*[:=]\\s*['"][^'"\\n]{8,}['"]|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)/i.test(diff))throw Error('Possible credential in patch. Source was not sent to public server.');
 if(!diff.trim())return {mode:'diff-only',empty:true,message:'No staged or selected commit changes.',prediction:null};
 const res=await fetch(u+'/predict',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({diff}),redirect:'error',signal:AbortSignal.timeout(75000)});
 if(!res.ok)throw Error('Prediction server returned HTTP '+res.status);
 const r=await res.json();if(!Number.isFinite(r.failure_probability)||!Array.isArray(r.errors))throw Error('Unexpected prediction response');
 return {mode:'diff-only',git:{base:base||null,head:head||'STAGED_INDEX'},scope:'actual Git patch only; repository graph not evaluated',prediction:r};
}
function changeSummary(cwd,base,head){
 const flags=['--no-ext-diff','--no-textconv','--find-renames=100%','--numstat','-z'];
 const args=head?(base?['diff',...flags,base,head,'--']:['show',...flags,'--format=',head,'--']):['diff','--cached',...flags,...(base?[base]:[]),'--'];
 const records=git(cwd,args,2_000_000).toString().split('\0'),entries=[];
 for(let i=0;i<records.length;i++){
  const record=records[i];if(!record)continue;
  const a=record.indexOf('\t'),b=record.indexOf('\t',a+1);
  const added=record.slice(0,a),deleted=record.slice(a+1,b);
  let file=record.slice(b+1),from;
  if(!file){from=records[++i];file=records[++i];if(!from||!file)throw Error('Invalid rename in Git numstat');}
  entries.push({file,...(from?{from}:{}),added:added==='-'?null:Number(added),deleted:deleted==='-'?null:Number(deleted)});
 }
 return {files:entries.length,added:entries.reduce((n,x)=>n+(x.added??0),0),deleted:entries.reduce((n,x)=>n+(x.deleted??0),0),binary:entries.filter(x=>x.added===null).length,entries};
}
function exportReport(file,report,overwrite=false){const target=path.resolve(process.cwd(),file);let fd;try{if(overwrite){try{const stat=fs.lstatSync(target);if(stat.isSymbolicLink()||!stat.isFile())throw Error('Refusing to overwrite a non-regular report path.');}catch(e){if(e.code!=='ENOENT')throw e;}}fd=fs.openSync(target,overwrite?'w':'wx',0o600);fs.writeFileSync(fd,JSON.stringify(report,null,2)+'\n');fs.closeSync(fd);console.error('JSON report saved: '+printable(path.relative(process.cwd(),target)||path.basename(target)));}catch(e){if(fd!==undefined)try{fs.closeSync(fd)}catch{}if(e.code==='EEXIST')throw Error('Report file already exists; choose another path or explicitly authorize replacement with --overwrite: '+printable(file));throw Error('Could not write report file '+printable(file)+': '+e.message)}}
async function main(){if(process.argv[2]==='doctor'){await doctor();return;}if(process.argv[2]==='init'){init(process.argv.slice(3));return;}if(process.argv[2]==='status'){const api=readSetting(root(),'preflight.api');console.log(api?'Configured server: '+printable(api)+' (source transmission authorized)':'Offline mode; no source transmission');return;}if(process.argv[2]==='hook'){if(process.argv.length!==4)throw Error('Use hook install or hook uninstall');manageHook(process.argv[3]);return;}const o=opts(process.argv.slice(2));if(!o)return;const cwd=root();if(o['--staged-summary']){const changes=changeSummary(cwd,'',null);console.log('STAGED SUMMARY | no source uploaded');console.log('Files: '+changes.files+' | +'+changes.added+' / -'+changes.deleted+' lines'+(changes.binary?' | '+changes.binary+' binary file(s)':''));for(const f of changes.entries)console.log('  '+(f.added===null?'[binary]':('+'+f.added+' / -'+f.deleted))+' '+printable(f.from?f.from+' -> '+f.file:f.file));return;}if(!o['--local']&&!o['--api']){const saved=readSetting(cwd,'preflight.api');if(saved)o['--api']=trustedURL(saved)}if(o['--diff-only']&&!o['--api'])throw Error('--diff-only requires server mode');let head=null,base='';if(o['--head']){head=resolve(cwd,o['--head']);if(o['--base'])base=resolve(cwd,o['--base']);else try{base=resolve(cwd,head+'^')}catch{if(/^parent [0-9a-f]{40}$/m.test(git(cwd,['cat-file','-p',head]).toString().split('\n\n')[0]))throw Error('Parent commit unavailable; fetch Git history or specify --base');base=''}}else try{base=resolve(cwd,'HEAD')}catch{}if(o['--diff-only']){if(!head&&git(cwd,['ls-files','-u','-z']).length)throw Error('Resolve unmerged staged entries first');const r=await diffOnly(cwd,base,head,o['--api']);r.git={base:base||null,head:head||'STAGED_INDEX'};r.changes=changeSummary(cwd,base,head);if(o['--json'])console.log(JSON.stringify(r,null,2));else printReport(r,!!o['--verbose'],!!o['--plain']);if(o['--output'])exportReport(o['--output'],r,!!o['--overwrite']);if(o['--fail-on-high']&&r.prediction?.errors.some(f=>f.severity==='high'))process.exitCode=1;return;}const a=snapshot(cwd,base),b=snapshot(cwd,head);if(o['--api']&&b.conflicts.length)throw Error('Resolve unmerged staged entries locally first');if(o['--api'])ensurePublicSafe(a,b,o['--api']);const r=o['--api']?await remote(a,b,o['--api']):localReport(a,b);r.git={base:base||null,head:head||'STAGED_INDEX'};r.mode=o['--api']?'server':'local';r.changes=changeSummary(cwd,base,head);if(o['--json'])console.log(JSON.stringify(r,null,2));else printReport(r,!!o['--verbose'],!!o['--plain']);if(o['--output'])exportReport(o['--output'],r,!!o['--overwrite']);if(!r.coverage.complete_supported_scope)process.exitCode=2;else if(o['--fail-on-high']&&[...r.introduced,...(r.security_review?.introduced||[])].some(f=>f.severity==='high'))process.exitCode=1;}
main().catch(e=>{console.error('Preflight: '+printable(e.message));process.exitCode=2});
