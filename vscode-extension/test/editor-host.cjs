const vscode=require('vscode');
const assert=require('node:assert/strict');
exports.run=async()=>{
 const ext=vscode.extensions.getExtension('preflight-local.preflight-v3');
 assert(ext,'Development extension missing');
 await ext.activate();
 const commands=await vscode.commands.getCommands(true);
 assert(commands.includes('preflight.staged'));
 await vscode.commands.executeCommand('preflight.staged');
 const editor=vscode.window.activeTextEditor;
 assert(editor,'No staged review editor opened');
 assert.equal(editor.document.languageId,'json');
 const report=JSON.parse(editor.document.getText());
 assert.equal(report.mode,'local');
 assert.equal(report.git.head,'STAGED_INDEX');
 assert(report.introduced.some(f=>f.rule==='possible-secret'));
 assert(!JSON.stringify(report).includes('FAKE_TEST_SECRET_ONLY'));
 console.log('PASS: real VS Code extension host invokes staged CLI and opens redacted JSON review.');
};
