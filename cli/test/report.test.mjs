import test from 'node:test';
import assert from 'node:assert/strict';
import {formatReport} from '../bin/report.mjs';
const r={mode:'server',git:{head:'STAGED_INDEX',base:'a'.repeat(40)},changes:{files:1,added:2,deleted:1,binary:0,entries:[{file:'src/app.py',added:2,deleted:1}]},coverage:{complete_supported_scope:true,head:{indexed:5,eligible:5,skipped:{}},base:{indexed:5,eligible:5,skipped:{}}},changed_count:1,impacted_count:0,introduced:[],counts:{introduced:0,pre_existing:0,resolved:0},prediction:{model_mode:'hybrid',failure_probability:.09152,alert_threshold:.122638,probability_calibrated:true},impact_paths:[]};
test('high static risk overrides low ML probability; exact file, line, reason, fix',()=>{
 const s=formatReport({...r,introduced:[{file:'src/app.py',line:7,rule:'python-syntax',severity:'high',message:'Python source cannot compile.',fix:'Correct the indicated syntax.'}]});
 assert.match(s,/OVERALL REVIEW RISK: HIGH/);assert.match(s,/ML FAILURE PROBABILITY/);assert.match(s,/9\.15%/);assert.match(s,/12\.26%/);assert.match(s,/ML alert: NO/);assert.match(s,/src\/app\.py:7/);assert.match(s,/Correct the indicated syntax/);assert.match(s,/Files: 1  \|  \+2 \/ -1 lines/);
});
test('uncalibrated, incomplete, no changes, and ML review have distinct decisions',()=>{
 assert.match(formatReport({...r,prediction:null,mode:'local'}),/OVERALL REVIEW RISK: UNKNOWN/);
 assert.match(formatReport({...r,coverage:{...r.coverage,complete_supported_scope:false}}),/INCOMPLETE/);
 assert.match(formatReport({...r,changes:{files:0,added:0,deleted:0,entries:[]},changed_count:0}),/NO CHANGES/);
 assert.match(formatReport({...r,prediction:{...r.prediction,failure_probability:.2}}),/OVERALL REVIEW RISK: MEDIUM/);
 assert.match(formatReport(r),/OVERALL REVIEW RISK: LOW/);
});
test('diff-only explains scope, escapes terminal control characters, preserves file-level unknown location',()=>{
 const s=formatReport({mode:'diff-only',prediction:{...r.prediction,errors:[{file:'bad\x1b[31m.py',line:null,rule:'secret',severity:'high',message:'Redacted'}]}});
 assert(!s.includes('\x1b'));assert.match(s,/file-level/);assert.match(s,/whole-file syntax/);
});

test('dual-model advisory agrees with server review even below primary threshold',()=>{
 const out=formatReport({...r,model_decision:{alerts:{random_forest:false,xgboost:true}}},{verbose:false});
 assert.match(out,/OVERALL REVIEW RISK: MEDIUM/);assert.match(out,/Random Forest \/ XGBoost advisory/);
});

test('terminal report distinguishes unavailable model probabilities and named advisory results',()=>{
 const out=formatReport({...r,prediction:null,mode:'local',model_decision:{alerts:{random_forest:false,xgboost:true}}},{verbose:true});
 assert.match(out,/ML FAILURE PROBABILITY/);assert.match(out,/Unavailable/);assert.match(out,/Random Forest: no alert/);assert.match(out,/XGBoost: review recommended/);assert(!out.includes('0.00%'));
});

test('terminal report lists introduced, existing and resolved findings with locations and fixes',()=>{
 const out=formatReport({...r,introduced:[{file:'new.py',line:2,rule:'suspicious-execution',severity:'medium',message:'Unsafe execution.'}],pre_existing:[{file:'old.py',line:4,rule:'merge-conflict',severity:'high',message:'Conflict remains.'}],resolved:[{file:'fixed.py',line:8,rule:'invalid-manifest',severity:'high',message:'Manifest was invalid.'}]});
 assert.match(out,/INTRODUCED:/);assert.match(out,/EXISTING:/);assert.match(out,/RESOLVED:/);assert.match(out,/old\.py:4/);assert.match(out,/Resolve the merge markers/);assert.match(out,/fixed\.py:8/);assert.match(out,/new\.py:2/);
});
