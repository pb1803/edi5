const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {execFileSync}=require('node:child_process');
const {runTests}=require('@vscode/test-electron');
async function main(){
 const cwd=fs.mkdtempSync(path.join(os.tmpdir(),'preflight-editor-host-'));
 const git=(...args)=>execFileSync('git',args,{cwd,stdio:'pipe'});
 try{
  git('init');git('config','user.name','Editor test');git('config','user.email','test@example.invalid');
  fs.writeFileSync(path.join(cwd,'app.py'),'x = 1\n');git('add','app.py');git('commit','-m','base');
  fs.writeFileSync(path.join(cwd,'app.py'),'token = "FAKE_TEST_SECRET_ONLY"\n');git('add','app.py');
  fs.writeFileSync(path.join(cwd,'app.py'),'x = 2\n');
  await runTests({version:'1.96.2',extensionDevelopmentPath:path.resolve(__dirname,'..'),extensionTestsPath:path.resolve(__dirname,'editor-host.cjs'),launchArgs:[cwd,'--disable-workspace-trust','--skip-welcome','--skip-release-notes','--disable-extensions']});
 }finally{fs.rmSync(cwd,{recursive:true,force:true,maxRetries:5,retryDelay:150});}
}
main().catch(e=>{console.error(e);process.exitCode=1});
