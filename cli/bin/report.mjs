// Human-readable terminal renderer. JSON output remains available for automation.
const clean=v=>String(v??'').replace(/[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/g,'?');
const prob=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=1;
const pct=v=>prob(v)?(100*v).toFixed(2)+'%':'Unavailable';
const rank={high:0,medium:1,low:2};
const fixes={
 'possible-secret':'Remove the value; rotate real credentials and use a secret manager.',
 'merge-conflict':'Resolve the merge markers before committing.',
 'suspicious-execution':'Validate the input and avoid evaluating untrusted strings or using a shell.',
 'invalid-manifest':'Correct the JSON syntax and validate package.json.',
 'unresolved-relative-import':'Restore the missing module or correct the import path.',
 'unmerged-index':'Resolve the Git index conflict and stage the corrected files.'
};
function style(s,color,on){return on?'\x1b['+color+'m'+s+'\x1b[0m':s}
export function formatReport(r,{color=false,verbose=true}={}){
 const out=[];const write=s=>out.push(s);const section=s=>{write('');write(style(s,'1;36',color));};
 const diff=r.mode==='diff-only',p=r.prediction,local=r.mode==='local',changes=r.changes;
 const group=list=>[...new Map((list||[]).map(f=>[JSON.stringify([f.file,f.line,f.rule]),f])).values()].sort((a,b)=>(rank[a.severity]??3)-(rank[b.severity]??3)||String(a.file).localeCompare(String(b.file))||(a.line??0)-(b.line??0));
 const findings=group((diff?p?.errors:[...(r.introduced||[]),...(r.security_review?.introduced||[])])||[]);
 const existing=diff?[]:group([...(r.pre_existing||[]),...(r.security_review?.pre_existing||[])]);
 const resolved=diff?[]:group([...(r.resolved||[]),...(r.security_review?.resolved||[])]);
 const counts={high:0,medium:0,low:0};for(const f of findings)if(Object.hasOwn(counts,f.severity))counts[f.severity]++;
 const calibrated=!!p?.probability_calibrated&&prob(p.failure_probability)&&prob(p.alert_threshold)&&p.model_mode!=='heuristic';
 const alert=calibrated?p.failure_probability>=p.alert_threshold:null;
 const treeAlert=Object.values(r.model_decision?.alerts||{}).some(v=>v===true);
 const incomplete=!diff&&!r.coverage?.complete_supported_scope;
 const empty=r.empty||changes?.files===0||(!diff&&!changes&&r.changed_count===0);
 const noSupported=!diff&&r.changed_count===0&&!empty;
 let risk,decision,tone;
 if(counts.high){risk='HIGH';decision='CHANGE REQUIRED - fix high-severity findings';tone='1;31'}
 else if(incomplete){risk='UNKNOWN';decision='INCOMPLETE - scan a smaller scope before deciding';tone='1;33'}
 else if(empty){risk='N/A';decision='NO CHANGES - stage your intended changes first';tone='1;36'}
 else if(noSupported){risk='UNKNOWN';decision='NO SUPPORTED CHANGES - inspect excluded file types manually';tone='1;33'}
 else if(alert||treeAlert||counts.medium||counts.low){risk='MEDIUM';decision='REVIEW - inspect evidence and run relevant tests';tone='1;33'}
 else if(local||!calibrated){risk='UNKNOWN';decision='REVIEW - no calibrated ML estimate';tone='1;33'}
 else{risk='LOW';decision='NO BLOCKING EVIDENCE - run project tests';tone='1;32'}
 write('PREFLIGHT | Pre-commit review');
 const width=Math.max(40,Math.min(100,Number.isInteger(process.stdout.columns)?process.stdout.columns:64));
 write('='.repeat(width));write(style('OVERALL REVIEW RISK: '+risk+'  |  '+decision,tone,color));
 write('Mode: '+(local?'Offline static checks':diff?'Actual Git patch (diff only)':'Repository snapshot + ML'));
 write('Target: '+(r.git?.head==='STAGED_INDEX'?'Staged Git index':clean(r.git?.head?.slice(0,12)||'selected changes'))+'  |  Base: '+clean(r.git?.base?.slice(0,12)||'initial/unknown'));
 section('CHANGES');
 if(changes){write('Files: '+changes.files+'  |  +'+changes.added+' / -'+changes.deleted+' lines'+(changes.binary?'  |  '+changes.binary+' binary file(s)':''));
 for(const f of changes.entries.slice(0,verbose?15:5))write('  '+(f.added===null?'[binary]':('+'+f.added+' / -'+f.deleted).padEnd(15))+' '+clean(f.from?f.from+' -> '+f.file:f.file));
 if(changes.files>(verbose?15:5))write('  ... '+(changes.files-(verbose?15:5))+' more changed files');}
 if(!diff){write('Supported changed: '+r.changed_count+'  |  Potentially impacted: '+r.impacted_count);write('Indexed: '+r.coverage.head.indexed+'/'+r.coverage.head.eligible+' supported files (head); '+r.coverage.base.indexed+'/'+r.coverage.base.eligible+' (base)');if(incomplete)write('Skipped: '+clean(JSON.stringify({base:r.coverage.base.skipped,head:r.coverage.head.skipped})));}
 section('ML FAILURE PROBABILITY');
 if(p&&prob(p.failure_probability)){const n=Math.round(24*p.failure_probability);write('  '+pct(p.failure_probability)+'  ['+'#'.repeat(n)+'-'.repeat(24-n)+']  '+clean(p.model_mode||'unknown')+(calibrated?' (calibrated)':' (uncalibrated)'));write('  Alert threshold: '+pct(p.alert_threshold)+'  |  ML alert: '+(alert===null?'Unavailable':alert?'YES':'NO'));}
 else write('  Unavailable - '+(local?'local mode does not load trained models':clean(r.prediction_reason||'no model estimate returned')));
 if(treeAlert)write('  Random Forest / XGBoost advisory: review recommended (see --verbose).');
 if(verbose&&p?.breakdown){const labels={codebert:'CodeBERT',tfidf_baseline:'TF-IDF',xgboost:'XGBoost',static_analysis:'Static heuristic'};write('  Component scores (raw, not probabilities or ensemble weights):');for(const [k,v] of Object.entries(p.breakdown))if(Object.hasOwn(labels,k))write('    '+labels[k]+': '+pct(v));}
 if(verbose&&r.tree_comparison?.models){write('  Structural research comparators (advisory only; not gate inputs):');for(const [k,m] of Object.entries(r.tree_comparison.models)){const x=m.monotonic??m;write('    '+clean(k)+': '+pct(x.calibrated)+' | threshold '+pct(x.threshold)+' | '+(x.alert?'ALERT':'no alert'));}}
 if(verbose&&r.model_decision?.alerts){write('  Model alerts (advisory only):');for(const k of ['random_forest','xgboost'])if(typeof r.model_decision.alerts[k]==='boolean')write('    '+(k==='random_forest'?'Random Forest':'XGBoost')+': '+(r.model_decision.alerts[k]?'review recommended':'no alert'));}
 section('FINDINGS  |  '+counts.high+' HIGH  '+counts.medium+' MEDIUM  '+counts.low+' LOW');
 if(!diff)write('  New: '+findings.length+'  |  Existing: '+existing.length+'  |  Resolved: '+resolved.length);
 if(!findings.length&&!existing.length&&!resolved.length)write('  No findings in the analyzed scope.');
 const draw=(label,items)=>{if(!items.length)return;write('  '+label+':');for(const [i,f] of items.slice(0,40).entries()){
 const sev=String(f.severity||'unknown').toUpperCase();write(style('    '+(i+1)+'. ['+clean(sev)+'] '+clean(f.file)+(Number.isInteger(f.line)?':'+f.line:':? (file-level)'),sev==='HIGH'?'1;31':sev==='MEDIUM'?'1;33':'36',color));
 write('       Rule: '+clean(f.rule||'unknown')+(f.stage?' | Stage: '+clean(f.stage):''));
 write('       Why:  '+clean(f.message||'Review the indicated file.'));
 const fix=f.fix||p?.suggested_fixes?.find(x=>x.file===f.file&&x.line===f.line&&(!x.rule||x.rule===f.rule))?.message||fixes[f.rule];
 write('       Fix:  '+clean(fix||'Inspect the finding and run the appropriate project tests.'));
 }if(items.length>40)write('    ... '+(items.length-40)+' more findings; use --json for the full returned report.');};
 draw('INTRODUCED',findings);draw('EXISTING',existing);draw('RESOLVED',resolved);
 if(r.impact_paths?.length){section('POTENTIAL DEPENDENCY IMPACT');for(const x of r.impact_paths.slice(0,10))write('  '+x.via.map(clean).join(' -> '));if(r.impact_paths.length>10)write('  ... more impact paths in --json');}
 section('NEXT STEP');
 write('  '+(counts.high?'Fix the indicated locations, stage the fixes and scan again.':empty?'Stage only the files you intend to commit.':incomplete?'Use a smaller scan or inspect omitted files.':noSupported?'Review excluded files and run the project checks.':'Run relevant tests and review the staged diff before committing.'));
 if(diff)write('  Diff-only: whole-file syntax and repository dependencies are not checked.');
 if(local)write('  Offline: lightweight rules only; use a trusted backend for AST and ML.');
 write('  Advisory result, not a guarantee of CI success. No code was executed.');
 if(verbose&&r.limitations?.length&&!local)for(const l of r.limitations)write('  Scope: '+clean(l));
 if(!verbose)write('  Use --verbose for model scores and scope details.');
 return out.join('\n');
}
export function printReport(r,verbose=false,plain=false){console.log(formatReport(r,{verbose,color:!plain&&!!process.stdout.isTTY&&!Object.hasOwn(process.env,'NO_COLOR')&&process.env.TERM!=='dumb'}))}
