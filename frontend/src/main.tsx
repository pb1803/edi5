import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import { RepositoryScanner, TreeBenchmark } from './RepositoryLab';
import { HistoryWorkspace, ExternalResearch } from './Workspace';
import './fresh.css';
import './polish.css';
import {
  GitBranch,
  GitCommitHorizontal,
  FileDiff,
  ChartNoAxesCombined,
  Terminal,
  PanelLeftClose,
  PanelLeftOpen,
  ExternalLink,
  Copy,
  Check,
  ShieldCheck,
  Activity,
  Menu,
  Moon,
  Sun,
} from 'lucide-react';
import * as Tabs from '@radix-ui/react-tabs';

type Health = {
  loaded: Record<string, boolean>;
  calibration_methods: Record<string, string>;
  run_id: string | null;
};
type Prediction = {
  failure_probability: number;
  probability_calibrated: boolean;
  model_mode: string;
  risk_level: string;
  risk_score: number;
  alert_threshold: number;
  errors: { file: string; line: number | null; rule: string; severity: string; message: string }[];
  suggested_fixes: { file: string; line: number | null; message: string }[];
};
type Theme = 'light' | 'dark';

const nav = ['Repositories', 'Single commit', 'Commit diff', 'Model research', 'CLI & integration'] as const;
const pageRoutes = ['repositories', 'single-commit', 'commit-diff', 'research', 'integrations'];

function pageFromHash() {
  const key = window.location.hash.slice(1).split('?')[0];
  return nav[pageRoutes.indexOf(key)] || nav[0];
}

function pct(n: number) {
  return (n * 100).toFixed(1) + '%';
}

function CommitDiff() {
  const [diff, setDiff] = useState('');
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<Prediction | null>(null);

  async function scan() {
    if (busy || !consent || !diff.trim()) return;
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const response = await fetch('/predict', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ diff }),
      });
      let data;
      try {
        data = await response.json();
      } catch {
        if (!response.ok) throw Error(`Prediction request failed (HTTP ${response.status}). Check server availability and try again.`);
        throw Error('Prediction service returned an unreadable JSON response.');
      }
      if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : `Prediction request failed (HTTP ${response.status}).`);
      setResult(data);
    } catch (error) {
      setError(String(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="page-title">
        <div className="eyebrow">ACTUAL GIT DIFF</div>
        <h1>Analyze staged changes</h1>
        <p>Paste the output of git diff --cached from your own public or non-confidential repository. No example code is inserted.</p>
      </div>
      <section className="panel">
        <label>
          Unified Git diff
          <textarea
            value={diff}
            disabled={busy}
            onChange={event => { setDiff(event.target.value); setResult(null); setError(''); }}
            rows={14}
            style={{ width: '100%', fontFamily: 'monospace' }}
            placeholder="Paste actual Git diff…"
            maxLength={300000}
          />
        </label>
        <p className="muted">Diff-only mode does not establish repository-wide coverage. For dependency impact, use Repository scanner or the CLI snapshot mode.</p>
        <label className="consent-label">
          <input type="checkbox" checked={consent} disabled={busy} onChange={event => setConsent(event.target.checked)} />
          I authorize sending this non-confidential source to the server.
        </label>
        <p>
          <button className="primary" disabled={!consent || !diff.trim() || busy} onClick={() => void scan()}>
            {busy ? 'Analyzing…' : 'Analyze actual diff'}
          </button>
        </p>
      </section>
      {error && <div className="error" role="alert">{error}</div>}
      {result && (
        <section className="panel">
          <h2>Prediction report</h2>
          <div className="stats">
            <div className="panel stat">
              <span>{result.probability_calibrated ? 'ML failure probability' : 'Uncalibrated model score'}</span>
              <b>{pct(result.failure_probability)}</b>
              <small>{result.model_mode} · {result.probability_calibrated ? 'calibrated' : 'not calibrated'}</small>
            </div>
            <div className="panel stat">
              <span>Overall review risk</span>
              <b>{result.risk_level}</b>
              <small>Combines review evidence; not the ML probability</small>
            </div>
            <div className="panel stat">
              <span>ML alert threshold</span>
              <b>{pct(result.alert_threshold)}</b>
            </div>
          </div>
          <h3>Static findings ({result.errors.length})</h3>
          {result.errors.map((finding, index) => (
            <div className={'finding ' + finding.severity} key={index}>
              <b>{finding.rule}</b>
              <small>{finding.file}:{finding.line ?? '—'}</small>
              <p>{finding.message}</p>
            </div>
          ))}
          <h3>Suggested changes</h3>
          {result.suggested_fixes.map((finding, index) => <p key={index}>{finding.file}: {finding.message}</p>)}
          <p className="note">A low ML failure probability or no findings does not prove CI will pass or that code is safe.</p>
        </section>
      )}
    </>
  );
}

function CodeSample({ children }: { children: string }) {
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(children);
      setCopied(true);
      setError(false);
      setTimeout(() => setCopied(false), 1700);
    } catch {
      setError(true);
    }
  }

  return (
    <div className="ui-code">
      <div className="ui-code-head">
        <span><Terminal size={14} /> Terminal</span>
        <button className="ui-copy" onClick={() => void copy()}>
          {copied ? <Check size={15} /> : <Copy size={15} />} {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre>{children}</pre>
      {error && <small role="status">Clipboard unavailable; select the command and copy it manually.</small>}
    </div>
  );
}

function CLI() {
  return (
    <>
      <div className="page-title">
        <div className="eyebrow">PREFLIGHT · DEVELOPER WORKFLOW</div>
        <h1>Review before you commit.</h1>
        <p>Preflight scans the actual staged Git index. Static analysis runs locally; server-based model analysis is an explicit opt-in.</p>
      </div>
      <div className="twocol integration-modes">
        <section className="panel mode-card">
          <span className="ui-icon-box"><ShieldCheck size={21} /></span>
          <h2>Local mode · offline static analysis</h2>
          <p>Analyze staged changes on your machine without sending source code to the server. No network is needed for the local static checks.</p>
          <CodeSample>{'preflight init --local\ngit add <files>\npreflight scan\npreflight check'}</CodeSample>
        </section>
        <section className="panel mode-card server-mode">
          <span className="ui-icon-box"><Activity size={21} /></span>
          <h2>Server mode · optional ML analysis</h2>
          <p>Requires a reachable UnifyCI server. Source is sent only after explicit authorization; do not upload private or secret-bearing code to the public demo.</p>
          <CodeSample>{'preflight init --server --send-source\npreflight scan\npreflight check'}</CodeSample>
        </section>
      </div>
      <section className="panel">
        <h2>Install from npm</h2>
        <p>Node.js 18 or newer and Git required. Published version 0.6.0.</p>
        <CodeSample>{'npm install -g @pb1803/preflight\npreflight --version'}</CodeSample>
        <p><a href="https://www.npmjs.com/package/@pb1803/preflight">View public npm package</a></p>

        <h2>Alternative: build from source</h2>
        <CodeSample>{'git clone -b repo-intelligence https://github.com/pb1803/edi5.git\ncd edi5/cli\nnpm pack\nnpm install -g ./pb1803-preflight-0.6.1.tgz'}</CodeSample>

        <h2>One-time configuration</h2>
        <CodeSample>{'preflight init --local\n# or for authorized public source only:\npreflight init --server --send-source'}</CodeSample>

        <h2>Daily workflow</h2>
        <CodeSample>{'git add <files>\npreflight scan\npreflight check\ngit commit -m "Implement feature"'}</CodeSample>

        <h2>VS Code integration</h2>
        <p>Use the candidate VSIX from the cross-platform release workflow. Review the actual staged index offline, or explicitly authorize a server scan.</p>
        <p><a href="https://github.com/pb1803/edi5/actions/workflows/release-matrix.yml">Verified package artifacts and editor tests</a></p>

        <h2>Optional pre-commit hook</h2>
        <CodeSample>{'preflight hook install\npreflight hook uninstall'}</CodeSample>
        <p>Use --verbose for model details and --json for machine-readable output. Exit 1 indicates high findings with check; 2 indicates incomplete/error. Server mode sends supported source only with authorization.</p>
        <p><a href="https://github.com/pb1803/edi5/tree/repo-intelligence/cli">CLI documentation</a> · <a href="/docs">API reference</a></p>
      </section>
    </>
  );
}

function Research() {
  return (
    <Tabs.Root defaultValue="external">
      <Tabs.List className="ui-tablist research-tabs" aria-label="Model research views">
        <Tabs.Trigger className="ui-tab" value="external">Independent evaluation</Tabs.Trigger>
        <Tabs.Trigger className="ui-tab" value="benchmark">Training & benchmarks</Tabs.Trigger>
      </Tabs.List>
      <Tabs.Content value="external"><ExternalResearch /></Tabs.Content>
      <Tabs.Content value="benchmark"><TreeBenchmark /></Tabs.Content>
    </Tabs.Root>
  );
}

function initialTheme(): Theme {
  try {
    const saved = localStorage.getItem('unifyci.theme');
    if (saved === 'light' || saved === 'dark') return saved;
  } catch {
    // Theme selection still works when browser storage is unavailable.
  }
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function App() {
  const [page, setPage] = useState<typeof nav[number]>(pageFromHash);
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [theme, setTheme] = useState<Theme>(initialTheme);

  useEffect(() => {
    fetch('/health/models')
      .then(response => {
        if (!response.ok) throw Error('Health unavailable');
        return response.json();
      })
      .then(setHealth)
      .catch(() => setHealthError(true));
  }, []);

  useEffect(() => {
    const change = () => {
      setPage(pageFromHash());
      setMobileOpen(false);
    };
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'dark' ? '#0b1118' : '#f6f7f3');
    try {
      localStorage.setItem('unifyci.theme', theme);
    } catch {
      // The selected theme remains active for this page session.
    }
  }, [theme]);

  const icons = [GitBranch, GitCommitHorizontal, FileDiff, ChartNoAxesCombined, Terminal];
  const ThemeIcon = theme === 'dark' ? Sun : Moon;

  return (
    <div className={'shell refined-shell ' + (collapsed ? 'is-collapsed' : '')} data-theme={theme}>
      <aside className={'sidebar ' + (mobileOpen ? 'mobile-open' : '')}>
        <div className="brand">
          <div className="brand-mark"><ShieldCheck size={25} /></div>
          <div className="brand-text"><b>UnifyCI</b><small>Developer intelligence</small></div>
          <button
            className="ui-icon-button collapse-toggle"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            onClick={() => setCollapsed(!collapsed)}
          >
            {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
          </button>
        </div>
        <div className="section-label">WORKSPACE</div>
        <nav className="refined-nav" aria-label="Main navigation">
          {nav.map((item, index) => {
            const Icon = icons[index];
            return (
              <button
                key={item}
                className={'nav ' + (item === page ? 'active' : '')}
                title={item}
                aria-label={item}
                aria-current={item === page ? 'page' : undefined}
                onClick={() => {
                  window.location.hash = pageRoutes[index];
                  setPage(item);
                  setMobileOpen(false);
                  window.scrollTo({ top: 0, behavior: 'auto' });
                }}
              >
                <Icon className="nav-icon" size={19} />
                <span className="nav-label">{item}</span>
              </button>
            );
          })}
        </nav>
        <div className="side-bottom">
          <div className="side-health">
            <span className="status">
              <i className={health ? 'online' : ''} />
              <span>{health ? 'Backend online' : healthError ? 'Health unavailable' : 'Checking backend'}</span>
            </span>
            <small>Read-only analysis<br />No CI success guarantee</small>
          </div>
          <a className="side-source" href="https://github.com/pb1803/edi5" target="_blank" rel="noreferrer">
            <ExternalLink size={14} /><span>Project source</span>
          </a>
        </div>
      </aside>

      <main>
        <div className="top">
          <div className="top-breadcrumb">
            <button
              className="ui-icon-button mobile-toggle"
              aria-label="Toggle navigation"
              aria-expanded={mobileOpen}
              onClick={() => setMobileOpen(!mobileOpen)}
            >
              <Menu size={20} />
            </button>
            <span>Workspace <b>/</b> {page}</span>
          </div>
          <div className="top-actions">
            <div className="pill" aria-live="polite">
              <Activity size={14} />
              <span>
                {health
                  ? Object.entries(health.loaded).filter(([, loaded]) => loaded).map(([name]) => name).join(' · ') || 'No models loaded'
                  : healthError ? 'Models unavailable' : 'Checking models'}
              </span>
            </div>
            <button
              className="ui-icon-button theme-toggle"
              aria-label={'Switch to ' + (theme === 'dark' ? 'light' : 'dark') + ' theme'}
              title={'Switch to ' + (theme === 'dark' ? 'light' : 'dark') + ' theme'}
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
            >
              <ThemeIcon size={18} />
            </button>
          </div>
        </div>

        <div hidden={page !== 'Repositories'}><HistoryWorkspace /></div>
        {page === 'Single commit' && <RepositoryScanner />}
        {page === 'Commit diff' && <CommitDiff />}
        {page === 'Model research' && <Research />}
        {page === 'CLI & integration' && <CLI />}

        <footer>
          <span>UnifyCI · powered by Preflight</span>
          <span><a href="/health/models">Model health</a> · <a href="/docs">API</a></span>
        </footer>
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
