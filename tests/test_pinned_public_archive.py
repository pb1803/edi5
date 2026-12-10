from src.preflight import github_snapshot as g

def test_explicit_full_shas_use_only_public_archive_endpoints(monkeypatch):
    urls=[]
    def fake(session,url,limit,deadline):
        urls.append(url)
        return b'archive'
    monkeypatch.setattr(g,'request',fake)
    monkeypatch.setattr(g,'from_zip',lambda data: data)
    a='a'*40;b='b'*40
    assert g.fetch_pair('owner/repo',b,a)==('owner/repo',a,b,b'archive',b'archive')
    assert urls==[f'https://codeload.github.com/owner/repo/zip/{a}',f'https://codeload.github.com/owner/repo/zip/{b}']
