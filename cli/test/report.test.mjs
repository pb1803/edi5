import test from 'node:test';
import assert from 'node:assert/strict';
import {formatReport} from '../bin/report.mjs';
const r={mode:'server',git:{head:'STAGED_INDEX',base:'a'.repeat(40)},changes:{files:1,added:2,deleted:1,binary:0,entries:[{file:'src/app.py',added:2,deleted:1}]},coverage:{complete_supported_scope:true,head:{indexed:5,eligible:5,skipped:{}},base:{indexed:5,eligible:5,skipped:{}}},changed_count:1,impacted_count:0,introduced:[],counts:{introduced:0,pre_existing:0,resolved:0},prediction:{model_mode:'hybrid',failure_probability:.09152,alert_threshold:.122638,probability_calibrated:true},impact_paths:[]};
test('high static risk overrides low ML probability; exact file, line, reason, fix',()=>{
 const s=formatReport({...r,introduced:[{file:'src/app.py',line:7,rule:'python-syntax',severity:'high',message:'Python source cannot compile.',fix:'Correct the indicated syntax.'}]});
 assert.match(s,/RISK: HIGH/);assert.match(s,/9\.15%/);assert.match(s,/12\.26%/);assert.match(s,/ML alert: NO/);assert.match(s,/src\/app\.py:7/);assert.match(s,/Correct the indicated syntax/);assert.match(s,/Files: 1  \|  \+2 \/ -1 lines/);
});
test('uncalibrated, incomplete, no changes, and ML review have distinct decisions',()=>{
 assert.match(formatReport({...r,prediction:null,mode:'local'}),/RISK: UNKNOWN/);
 assert.match(formatReport({...r,coverage:{...r.coverage,complete_supported_scope:false}}),/INCOMPLETE/);
 assert.match(formatReport({...r,changes:{files:0,added:0,deleted:0,entries:[]},changed_count:0}),/NO CHANGES/);
 assert.match(formatReport({...r,prediction:{...r.prediction,failure_probability:.2}}),/RISK: MEDIUM/);
 assert.match(formatReport(r),/RISK: LOW/);
});
test('diff-only explains scope, escapes terminal control characters, preserves file-level unknown location',()=>{
 const s=formatReport({mode:'diff-only',prediction:{...r.prediction,errors:[{file:'bad\x1b[31m.py',line:null,rule:'secret',severity:'high',message:'Redacted'}]}});
 assert(!s.includes('\x1b'));assert.match(s,/file-level/);assert.match(s,/whole-file syntax/);
});

test('dual-model advisory agrees with server review even below primary threshold',()=>{
 const out=formatReport({...r,model_decision:{alerts:{random_forest:false,xgboost:true}}},{verbose:false});
 assert.match(out,/RISK: MEDIUM/);assert.match(out,/Structural model advisory/);
});
