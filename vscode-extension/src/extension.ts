import * as vscode from 'vscode';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {runStaged} from './staged';
const exec=promisify(execFile);
async function trackedDiff(doc:vscode.TextDocument):Promise<string>{
 const folder=vscode.workspace.getWorkspaceFolder(doc.uri);if(!folder)return '';
 try { const r=await exec('git',['diff','--no-ext-diff','--no-textconv','HEAD','--',doc.uri.fsPath],{cwd:folder.uri.fsPath,timeout:3000,maxBuffer:400000});return r.stdout.length<=300000?r.stdout:''; } catch {return '';}
}
type Finding={file:string;line:number|null;rule:string;severity:string;message:string};
type Reply={errors:Finding[];risk_level:string;suggested_fixes:{file:string;line:number|null;rule:string;message:string}[]};
export function activate(ctx:vscode.ExtensionContext){
 const diagnostics=vscode.languages.createDiagnosticCollection('preflight');const status=vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left);status.text='Preflight: ready';status.command='preflight.scan';status.show();
 const timers=new Map<string,ReturnType<typeof setTimeout>>();const generation=new Map<string,number>();const fixes=new Map<string,Reply['suggested_fixes']>();
 function endpointURL(){const value=vscode.workspace.getConfiguration('preflight').get<string>('endpoint','http://127.0.0.1:8000');const u=new URL(value);if(u.username||u.password||u.search||u.hash||!(u.protocol==='https:'||(u.protocol==='http:'&&['localhost','127.0.0.1','[::1]'].includes(u.hostname))))throw Error('Use HTTPS or local HTTP without credentials');return u;}
 function loopback(u:URL){return ['localhost','127.0.0.1','[::1]'].includes(u.hostname);}
 const possibleSecret=/(?:\b(?:api[_-]?key|password|token|secret|private[_-]?key)\s*['"]?\s*[:=]\s*['"][^'"\n]{8,}['"]|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)/i;
 function supported(doc:vscode.TextDocument){return doc.uri.scheme==='file'&&/\.(py|ya?ml|toml|json)$/.test(doc.fileName)}
 async function scan(doc:vscode.TextDocument,allowRemote=false){if(!supported(doc)||!vscode.workspace.isTrusted)return;const key=doc.uri.toString(),version=doc.version,seq=(generation.get(key)||0)+1;generation.set(key,seq);const content=doc.getText();if(content.length>200000){status.text='Preflight: file too large';return}try{const url=endpointURL();if(!loopback(url)&&!allowRemote)return;const endpoint=url.href.replace(/\/$/,'');const path=vscode.workspace.asRelativePath(doc.uri).replace(/\\/g,'/');const diff=await trackedDiff(doc);if(!loopback(url)&&possibleSecret.test(content+'\n'+diff)){status.text='Preflight: possible credential — not sent';return;}const response=await fetch(endpoint+'/predict',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({diff,files:[{path,content}]}),redirect:'error',signal:AbortSignal.timeout(15000)});if(!response.ok)throw Error('HTTP '+response.status);const data=await response.json() as Reply;if(doc.version!==version||generation.get(key)!==seq||doc.isClosed)return;fixes.set(key,data.suggested_fixes);diagnostics.set(doc.uri,data.errors.map(f=>{const line=Math.min(doc.lineCount-1,Math.max(0,(f.line??1)-1));const d=new vscode.Diagnostic(doc.lineAt(line).range,f.message,f.severity==='high'?vscode.DiagnosticSeverity.Error:f.severity==='medium'?vscode.DiagnosticSeverity.Warning:vscode.DiagnosticSeverity.Information);d.source='Preflight';d.code=f.rule;return d}));status.text='Preflight: '+data.risk_level;}catch(e){if(generation.get(key)===seq){status.text='Preflight: API unavailable';diagnostics.delete(doc.uri);fixes.delete(key);}}}
 function schedule(doc:vscode.TextDocument){if(!supported(doc)||!vscode.workspace.getConfiguration('preflight').get('autoScan',false))return;try{if(!loopback(endpointURL()))return;}catch{return;}const key=doc.uri.toString();fixes.delete(key);diagnostics.delete(doc.uri);clearTimeout(timers.get(key));timers.set(key,setTimeout(()=>{timers.delete(key);void scan(doc)},900));}
async function stagedScan(remote:boolean){
  if(!vscode.workspace.isTrusted){void vscode.window.showWarningMessage('Preflight requires a trusted workspace.');return;}
  const folders=vscode.workspace.workspaceFolders||[];
  const folder=vscode.window.activeTextEditor?vscode.workspace.getWorkspaceFolder(vscode.window.activeTextEditor.document.uri):undefined;
  const selected=folder||(folders.length===1?folders[0]:await vscode.window.showWorkspaceFolderPick());
  if(!selected||selected.uri.scheme!=='file')return;
  let endpoint:string|undefined;
  if(remote){
   try{endpoint=endpointURL().href.replace(/\/$/,'');}catch{void vscode.window.showErrorMessage('Invalid Preflight endpoint.');return;}
   const answer=await vscode.window.showWarningMessage('Send supported staged and base source to '+endpoint+'? Only authorized, non-confidential code.','Send and analyze');
   if(answer!=='Send and analyze')return;
  }
  const cli=vscode.Uri.joinPath(ctx.extensionUri,'bundled-cli','bin','preflight.mjs').fsPath;
  try{
   const result=await vscode.window.withProgress({location:vscode.ProgressLocation.Notification,title:'Preflight: reviewing staged Git index'},()=>runStaged(cli,selected.uri.fsPath,endpoint));
   status.text=result.exitCode===2?'Preflight: incomplete':result.exitCode===1?'Preflight: high findings':'Preflight: reviewed';
   const doc=await vscode.workspace.openTextDocument({language:'json',content:JSON.stringify(result.report,null,2)});
   await vscode.window.showTextDocument(doc,{preview:true});
  }catch{status.text='Preflight: staged scan unavailable';void vscode.window.showErrorMessage('Preflight could not scan the staged index. Check Git, Node.js 18+, repository limits and endpoint.');}
 }
 ctx.subscriptions.push(diagnostics,status,vscode.commands.registerCommand('preflight.staged',()=>stagedScan(false)),vscode.commands.registerCommand('preflight.stagedRemote',()=>stagedScan(true)),vscode.commands.registerCommand('preflight.scan',async()=>{const doc=vscode.window.activeTextEditor?.document;if(!doc)return;const answer=await vscode.window.showInformationMessage('Send this file to the configured Preflight API for analysis?','Scan');if(answer==='Scan')await scan(doc,true)}),vscode.workspace.onDidSaveTextDocument(schedule),vscode.workspace.onDidChangeTextDocument(e=>schedule(e.document)),vscode.workspace.onDidCloseTextDocument(doc=>{const k=doc.uri.toString();clearTimeout(timers.get(k));timers.delete(k);generation.delete(k);fixes.delete(k);diagnostics.delete(doc.uri)}),vscode.languages.registerCodeActionsProvider([{language:'python'},{language:'yaml'},{language:'json'},{language:'toml'}],{provideCodeActions(doc,range){return (fixes.get(doc.uri.toString())||[]).filter(f=>f.line===range.start.line+1).map(f=>{const action=new vscode.CodeAction('Preflight: '+f.message,vscode.CodeActionKind.QuickFix);if(f.rule==='bare-except'){const line=doc.lineAt(range.start.line);if(/\bexcept\s*:/.test(line.text)){const edit=new vscode.WorkspaceEdit();edit.replace(doc.uri,line.range,line.text.replace(/\bexcept\s*:/,'except Exception:'));action.edit=edit;return action;}}action.command={title:'View suggestion',command:'preflight.showFix',arguments:[f.message]};return action})}}),vscode.commands.registerCommand('preflight.showFix',(message:string)=>vscode.window.showInformationMessage(message)),{dispose(){for(const timer of timers.values())clearTimeout(timer)}});
}
export function deactivate(){}
