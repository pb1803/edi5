"""Network-enabled, read-only verification against pinned public repo commits."""
import json
from pathlib import Path
from src.preflight.github_snapshot import fetch_pair
from src.preflight.repository import compare

REPOS={'pallets/click':'08b803cf32ceb2ae6a772c62d5da42757a897d44','openai/swarm':'6af0b4caf37dca4526dfd98e9fbd8ce36e7eeb22','paulmillr/noble-hashes':'d97e935e42ad0d8e1cd31ef5f7d34f23d2499def'}

def main():
    out={}
    for repo,sha in REPOS.items():
        try:
            _,base,head,a,b=fetch_pair(repo,sha);r=compare(a,b)
            assert head==sha and r['coverage']['head']['indexed']>0
            out[repo]={'status':'scanned','base':base,'head':head,'coverage':r['coverage'],'changed_count':r['changed_count'],'impacted_count':r['impacted_count'],'dependency_edges':r['dependency_edges'],'findings':r['counts'],'stage_counts':r['stage_counts']}
        except Exception as exc:out[repo]={'status':'failed','error':type(exc).__name__}
    print(json.dumps(out,indent=2));Path('public-scan-evidence.json').write_text(json.dumps(out,indent=2))
    if any(r['status']!='scanned' for r in out.values()):raise SystemExit(1)

if __name__=='__main__':main()
