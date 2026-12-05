"""Versioned repository-aware features. Never use CI outcomes as inputs."""
from .diffs import clean_diff,features

SCHEMA_VERSION=1
NAMES=['files_with_additions','added_lines','deleted_lines','total_changed_lines','touches_test_with_additions','extensions_with_additions','diff_chars','head_supported_files','head_dependency_edges','changed_supported_files','transitive_impacted_files','impacted_tests','introduced_build','introduced_install','introduced_ci','introduced_security','introduced_runtime','introduced_high','introduced_medium','resolved_findings']


def vector(diff,report):
    if not report['coverage']['complete_supported_scope']:raise ValueError('complete supported-file coverage required for context model')
    stage=report['stage_counts'];sev=report['severity_counts']
    x=features(clean_diff(diff))+[report['coverage']['head']['eligible'],report['dependency_edges'],report['changed_count'],report['impacted_count'],sum(p.get('test',False) for p in report['impact_paths']),*[stage.get(k,0) for k in ('build','install','ci','security','runtime')],sev.get('high',0),sev.get('medium',0),report['counts']['resolved']]
    if len(x)!=len(NAMES):raise ValueError('context feature schema mismatch')
    return x
