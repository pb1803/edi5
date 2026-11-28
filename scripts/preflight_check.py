import json
import os
from pathlib import Path
import subprocess
import sys
import requests

# For direct script invocation, use the trusted repository root.
if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def git(*args):
    return subprocess.run(['git',*args],check=True,capture_output=True,text=True).stdout


def pr_diff(base=None,head=None):
    if head and base:
        return git('diff','--no-ext-diff',base+'...'+head,'--')
    return git('diff','--no-ext-diff','HEAD','--')


def context():
    base,head=os.getenv('PREFLIGHT_BASE_SHA'),os.getenv('PREFLIGHT_HEAD_SHA')
    path=os.getenv('GITHUB_EVENT_PATH')
    if path:
        event=json.loads(Path(path).read_text()); pr=event.get('pull_request',{})
        base=base or pr.get('base',{}).get('sha'); head=head or pr.get('head',{}).get('sha')
    return base,head


def full_files(base,head):
    # Only read Git objects; do not execute PR code.
    args=['diff','--name-only','-z','--diff-filter=ACMR']+([base+'...'+head] if base and head else ['HEAD'])+['--']
    result=[]; total=0
    for path in git(*args).split('\0'):
        if not path or not path.endswith(('.py','.yml','.yaml','.toml','.json','.txt')): continue
        try: content=git('show',f'{head}:{path}') if head else Path(path).read_text()
        except (OSError,subprocess.CalledProcessError,UnicodeError): continue
        if len(content)>200_000 or total+len(content)>500_000: continue
        result.append({'path':path,'content':content}); total+=len(content)
        if len(result)==50: break
    return result


def main():
    marker='<!-- preflight-v3 -->\n### ✈️ Preflight CI Risk Assessment\n\n'
    try:
        base,head=context(); diff=pr_diff(base,head)
        sources=[]; local_findings=[]
        if diff.strip() and len(diff)<=300_000:
            try: sources=full_files(base,head)
            except (OSError,subprocess.CalledProcessError): sources=[]
            try:
                from src.preflight.static import analyze
                local_findings=analyze(diff,sources)
            except ImportError:
                pass
        if not diff.strip(): body='No tracked changes to analyze.'
        elif len(diff)>300_000: body='Diff exceeds API limit; analyze smaller changes.'
        elif not os.getenv('PREFLIGHT_API_URL'): body='Prediction unavailable: set PREFLIGHT_API_URL to the serving endpoint.'
        else:
            response=requests.post(os.environ['PREFLIGHT_API_URL'].rstrip('/')+'/predict',json={'diff':diff,'files':sources},timeout=(5,45)); response.raise_for_status(); d=response.json()
            label='Calibrated estimate' if d.get('probability_calibrated') else 'Uncalibrated score'
            body=f"**{d['risk_level']} risk** · {label}: {float(d['failure_probability']):.1%} · Mode: {d.get('model_mode','legacy')}\n\n"
            for f in d.get('errors',[])[:20]:
                # Avoid mention/payload injection in PR comments; no source excerpts.
                safe=lambda x:str(x).replace('@','＠').replace('<','‹').replace('>','›').replace('`','')[:250]
                body+=f"- {safe(f['severity'])}: {safe(f['file'])}:{f.get('line') or '?'} — {safe(f['message'])}\n"
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError,requests.RequestException) as exc:
        body=f'Prediction unavailable ({type(exc).__name__}). Verify Git history, API configuration and service health.'
    if 'local_findings' in locals() and local_findings:
        body+='\n\nLocal static checks: '+str(len(local_findings))+' finding(s). Review the analysis API or IDE for details.'
    Path('comment.txt').write_text(marker+body+'\n',encoding='utf-8'); print(body); return 0

if __name__=='__main__': sys.exit(main())
