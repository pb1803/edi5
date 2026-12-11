import {execFile} from 'node:child_process';

export type StagedReport={mode:string;git:{head:string;base:string|null};coverage:{complete_supported_scope:boolean};counts:Record<string,number>;introduced:{file:string;line:number|null;rule:string;severity:string;message:string}[];prediction?:{failure_probability:number;probability_calibrated:boolean;model_mode:string;alert_threshold:number}|null;review?:{status:string};security_review?:{introduced:StagedReport['introduced']}};

export function runStaged(cli:string,cwd:string,endpoint?:string):Promise<{exitCode:number;report:StagedReport}>{
 return new Promise((resolve,reject)=>{
  const args=[cli,'check','--json',...(endpoint?['--api',endpoint,'--send-source']:['--local'])];
  execFile('node',args,{cwd,timeout:120000,maxBuffer:8_000_000,windowsHide:true,encoding:'utf8'},(err,stdout)=>{
   const code=err?(typeof err.code==='number'?err.code:2):0;
   if(![0,1,2].includes(code)||!stdout.trim()){reject(Error('Preflight scan unavailable. Check Node.js, Git, repository scope and source safety.'));return;}
   try{
    const report=JSON.parse(stdout) as StagedReport;
    if(report.git?.head!=='STAGED_INDEX'||!report.coverage||!Array.isArray(report.introduced))throw Error('Invalid report');
    resolve({exitCode:code,report});
   }catch{reject(Error('Preflight did not return a valid staged report.'));}
  });
 });
}
