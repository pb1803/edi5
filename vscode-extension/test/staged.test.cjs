const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {runStaged}=require('../out/staged.js');
test('bundled CLI analyzes the staged index without uploading or leaking unstaged source',async()=>{
 const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'pf-editor-'));
 const git=(...args)=>execFileSync('git',args,{cwd,stdio:'pipe'});
 const cli=path.resolve(__dirname,'../bundled-cli/bin/preflight.mjs');
 try{
  git('init');git('config','user.name','Test');git('config','user.email','test@example.invalid');
  fs.writeFileSync(path.join(cwd,'a.py'),'x = 1\n');git('add','a.py');git('commit','-m','base');
  fs.writeFileSync(path.join(cwd,'a.py'),'token = "FAKE_TEST_SECRET_ONLY"\n');git('add','a.py');
  fs.writeFileSync(path.join(cwd,'a.py'),'x = 2\n');
  const {exitCode,report}=await runStaged(cli,cwd);
  assert.equal(exitCode,1);assert.equal(report.mode,'local');assert.equal(report.git.head,'STAGED_INDEX');assert(report.introduced.some(f=>f.rule==='possible-secret'));
  assert(!JSON.stringify(report).includes('FAKE_TEST_SECRET_ONLY'));
 }finally{fs.rmSync(cwd,{recursive:true,force:true,maxRetries:5,retryDelay:100});}
});
