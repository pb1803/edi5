import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';import os from 'node:os';import path from 'node:path';import {spawnSync} from 'node:child_process';import {fileURLToPath} from 'node:url';
const cli=fileURLToPath(new URL('../bin/preflight.mjs',import.meta.url));
function withRepo(fn){const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'preflight-config-'));const run=(cmd,args)=>spawnSync(cmd,args,{cwd,encoding:'utf8',timeout:60000});try{assert.equal(run('git',['init']).status,0);fn(cwd,(...args)=>run(process.execPath,[cli,...args]),(...args)=>run('git',args))}finally{fs.rmSync(cwd,{recursive:true,force:true,maxRetries:5,retryDelay:150})}}
test('configuration requires explicit consent, is repository local and reversible',()=>withRepo((cwd,run,git)=>{
 assert.equal(run('init','--server').status,2);assert.equal(git('config','--local','--get','preflight.api').status,1);
 assert.equal(run('init','--api','http://example.com','--send-source').status,2);
 assert.equal(run('init','--server','--send-source').status,0);assert.match(run('status').stdout,/onrender.com/);
 assert.equal(run('init','--local').status,0);assert.match(run('status').stdout,/Offline/);
 fs.writeFileSync(path.join(cwd,'app.py'),'x=1\n');git('add','app.py');const out=run('check','--json');assert.equal(out.status,0,out.stderr);assert.equal(JSON.parse(out.stdout).mode,'local');
}));
test('hook refuses overwrite and custom path; only removes managed content',()=>withRepo((cwd,run,git)=>{
 const hooks=path.join(cwd,'.git','hooks');fs.mkdirSync(hooks,{recursive:true});const p=path.join(hooks,'pre-commit');fs.writeFileSync(p,'custom\n');
 assert.equal(run('hook','install').status,2);assert.equal(run('hook','uninstall').status,2);assert.equal(fs.readFileSync(p,'utf8'),'custom\n');fs.unlinkSync(p);
 assert.equal(run('hook','install').status,0);assert.match(fs.readFileSync(p,'utf8'),/preflight check/);assert.equal(run('hook','uninstall').status,0);assert(!fs.existsSync(p));
 git('config','core.hooksPath','other-hooks');assert.equal(run('hook','install').status,2);
}));
