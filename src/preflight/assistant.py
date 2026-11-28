import os
from typing import Protocol

class Provider(Protocol):
    def explain(self, findings: list, risk: str) -> str: ...

class RulesProvider:
    def explain(self, findings, risk):
        if not findings:
            return 'No concrete static finding. Statistical risk is not proof of a CI failure; run relevant tests.'
        return 'Potential CI issues: ' + '; '.join(dict.fromkeys(f['message'] for f in findings))

class OpenAIProvider:
    def explain(self, findings, risk):
        import requests
        # Only allow-listed rule IDs and severities leave the process, not source code, paths or secrets.
        signals = [{'rule': f['rule'], 'severity': f['severity']} for f in findings]
        url = os.getenv('PREFLIGHT_LLM_BASE_URL', 'https://api.openai.com/v1').rstrip('/')
        r = requests.post(url+'/chat/completions', headers={'Authorization': 'Bearer '+os.environ['OPENAI_API_KEY']}, json={'model':os.getenv('PREFLIGHT_LLM_MODEL','gpt-4o-mini'),'messages':[{'role':'system','content':'Explain possible CI issues conservatively in two sentences. Never claim verification.'},{'role':'user','content':str({'risk':risk,'signals':signals})}], 'max_tokens':200}, timeout=8)
        r.raise_for_status()
        return r.json()['choices'][0]['message']['content']


def explain(findings, risk):
    provider = RulesProvider()
    if os.getenv('PREFLIGHT_ENABLE_LLM','').lower() in ('1','true') and os.getenv('OPENAI_API_KEY'):
        try: return OpenAIProvider().explain(findings,risk)
        except Exception: pass
    return provider.explain(findings,risk)
