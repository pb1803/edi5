import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';import os from 'node:os';import path from 'node:path';import {spawnSync} from 'node:child_process';import {fileURLToPath} from 'node:url';
const cli=fileURLToPath(new URL('../bin/preflight.mjs',import.meta.url));
function run(cwd,cmd,args){return spawnSync(cmd,args,{cwd,encoding:'utf8',timeout:60000})}
function git(cwd,...args){const r=run(cwd,'git',args);assert.equal(r.status,0,r.stderr);return r.stdout}
test('staged snapshot, introduced finding, graph, and no unstaged leakage',()=>{const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'preflight-cli-'));try{git(cwd,'init');git(cwd,'config','user.name','Test');git(cwd,'config','user.email','test@example.invalid');fs.writeFileSync(path.join(cwd,'dep.ts'),'export const value=1;\n');fs.writeFileSync(path.join(cwd,'consumer.ts'),'import {value} from "./dep";\n');fs.writeFileSync(path.join(cwd,'app.py'),'x=1\n');git(cwd,'add','.');git(cwd,'commit','-m','base');git(cwd,'rm','dep.ts');fs.writeFileSync(path.join(cwd,'app.py'),'token = "FAKE_TEST_SECRET_ONLY"\n');git(cwd,'add','app.py');fs.writeFileSync(path.join(cwd,'app.py'),'x=2\n');const r=run(cwd,process.execPath,[cli,'scan','--json','--fail-on-high']);assert.equal(r.status,1,r.stderr);const d=JSON.parse(r.stdout);assert.equal(d.git.head,'STAGED_INDEX');assert.equal(d.changed_count,2);assert.equal(d.impacted_count,1);assert(d.introduced.some(f=>f.rule==='possible-secret'));assert(!r.stdout.includes('FAKE_TEST_SECRET_ONLY'));assert.equal(d.prediction,null);assert(d.coverage.complete_supported_scope);const consent=run(cwd,process.execPath,[cli,'scan','--api','https://example.invalid']);assert.equal(consent.status,2);assert.match(consent.stderr,/send-source/)}finally{fs.rmSync(cwd,{recursive:true,force:true})}})
test('empty repository initial staged commit',()=>{const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'preflight-cli-'));try{git(cwd,'init');fs.writeFileSync(path.join(cwd,'index.ts'),'export const x=1');git(cwd,'add','.');const r=run(cwd,process.execPath,[cli,'scan','--json']);assert.equal(r.status,0,r.stderr);const d=JSON.parse(r.stdout);assert.equal(d.changed_count,1);assert.equal(d.git.base,null)}finally{fs.rmSync(cwd,{recursive:true,force:true})}})

import http from 'node:http';
import {spawn} from 'node:child_process';
test('diff-only server receives exact staged patch and not unstaged edits',async()=>{
 const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'preflight-diff-'));let received='';
 const server=http.createServer((req,res)=>{let body='';req.on('data',x=>body+=x);req.on('end',()=>{assert.equal(req.url,'/predict');received=JSON.parse(body).diff;res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify({failure_probability:.2,probability_calibrated:true,alert_threshold:.1,risk_level:'Medium',model_mode:'tfidf',errors:[],suggested_fixes:[]}))})});
 try{
  git(cwd,'init');git(cwd,'config','user.name','Test');git(cwd,'config','user.email','test@example.invalid');fs.writeFileSync(path.join(cwd,'a.py'),'x=1\n');git(cwd,'add','.');git(cwd,'commit','-m','base');fs.writeFileSync(path.join(cwd,'a.py'),'x=2\n');git(cwd,'add','.');fs.writeFileSync(path.join(cwd,'a.py'),'x=999\n');
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const url='http://127.0.0.1:'+server.address().port;
  const out=await new Promise((resolve,reject)=>{const p=spawn(process.execPath,[cli,'scan','--json','--api',url,'--send-source','--diff-only'],{cwd});let stdout='',stderr='';p.stdout.on('data',x=>stdout+=x);p.stderr.on('data',x=>stderr+=x);p.on('error',reject);p.on('close',status=>resolve({stdout,stderr,status}))});
  assert.equal(out.status,0,out.stderr);assert.equal(JSON.parse(out.stdout).mode,'diff-only');assert.match(received,/\+x=2/);assert.match(received,/-x=1/);assert(!received.includes('999'));
 }finally{server.close();fs.rmSync(cwd, {
    recursive: true,
    force: true,
    maxRetries: 10,
    retryDelay: 200
})}
});


test('exact Git rename reports zero line churn and preserves local finding',()=>{const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'preflight-rename-'));try{git(cwd,'init');git(cwd,'config','user.name','Test');git(cwd,'config','user.email','test@example.invalid');fs.writeFileSync(path.join(cwd,'a.py'),'eval("x")\n');git(cwd,'add','.');git(cwd,'commit','-m','base');git(cwd,'mv','a.py','b.py');const r=run(cwd,process.execPath,[cli,'scan','--json']);assert.equal(r.status,0,r.stderr);const d=JSON.parse(r.stdout);assert.deepEqual(d.renames,[{from:'a.py',to:'b.py'}]);assert.equal(d.changes.files,1);assert.equal(d.changes.added+d.changes.deleted,0);assert.equal(d.changes.entries[0].from,'a.py');assert.equal(d.counts.introduced,0);assert.equal(d.counts.pre_existing,1);assert.equal(d.counts.resolved,0)}finally{fs.rmSync(cwd,{recursive:true,force:true})}})


test('public server upload refuses suspected credential before network',()=>{const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'preflight-private-'));try{git(cwd,'init');fs.writeFileSync(path.join(cwd,'a.py'),'token = "FAKE_TEST_SECRET_ONLY"\n');git(cwd,'add','.');const r=run(cwd,process.execPath,[cli,'scan','--api','https://preflight-repository-intelligence.onrender.com','--send-source']);assert.equal(r.status,2,r.stderr);assert.match(r.stderr,/Source was not sent/);assert(!r.stderr.includes('FAKE_TEST_SECRET_ONLY'))}finally{fs.rmSync(cwd,{recursive:true,force:true})}})
