import React, { Suspense, lazy, useEffect, useState } from 'react';
import { TEAM_MEMBERS } from './store';

const TasksApp = lazy(() => import('tasks/TasksApp'));
const AnalyticsApp = lazy(() => import('analytics/AnalyticsApp'));

type View = 'home' | 'tasks' | 'analytics';

type Toast = { id: number; message: string };

const ROUTES: { path: string; view: View; label: string }[] = [
  { path: '/', view: 'home', label: 'Overview' },
  { path: '/tasks', view: 'tasks', label: 'Tasks' },
  { path: '/analytics', view: 'analytics', label: 'Analytics' },
];

function viewFromPath(pathname: string): View {
  if (pathname === '/' || pathname === '') return 'home';
  if (pathname.startsWith('/tasks')) return 'tasks';
  if (pathname.startsWith('/analytics')) return 'analytics';
  return 'home';
}

function pathFromView(view: View): string {
  return ROUTES.find((r) => r.view === view)?.path ?? '/';
}

const Fallback: React.FC<{ name: string }> = ({ name }) => (
  <div className="fallback">
    <span className="spinner" />
    Loading {name} module…
  </div>
);

const Home: React.FC<{ onNavigate: (v: View) => void }> = ({ onNavigate }) => {
  const [counts, setCounts] = useState({ total: 0, done: 0, inProgress: 0 });

  useEffect(() => {
    const store = window.__DEMO__?.store;
    if (!store) return;
    return store.subscribe((tasks) => {
      setCounts({
        total: tasks.length,
        done: tasks.filter((t) => t.status === 'done').length,
        inProgress: tasks.filter((t) => t.status === 'in_progress').length,
      });
    });
  }, []);

  return (
    <div className="home-layout">
      <div className="hero-section">
        <h1 className="hero-title">Micro-Frontend Architecture</h1>
        <p className="hero-subtitle">
          A reference implementation demonstrating independently deployable
          frontend microservices using Webpack Module Federation, AWS
          CodePipeline, and Amazon CloudFront.
        </p>
        <div className="hero-actions">
          <button className="btn btn-primary" onClick={() => onNavigate('tasks')}>
            Open Kanban Board
          </button>
          <button className="btn btn-secondary" onClick={() => onNavigate('analytics')}>
            View Analytics
          </button>
        </div>
      </div>

      <div className="stats-section">
        <div className="stat-card">
          <div className="stat-icon">📋</div>
          <div className="stat-value">{counts.total}</div>
          <div className="stat-label">Total Tasks</div>
        </div>
        <div className="stat-card">
          <div className="stat-icon">⚡</div>
          <div className="stat-value">{counts.inProgress}</div>
          <div className="stat-label">In Progress</div>
        </div>
        <div className="stat-card">
          <div className="stat-icon">✓</div>
          <div className="stat-value">{counts.done}</div>
          <div className="stat-label">Completed</div>
        </div>
      </div>

      <div className="info-grid">
        <div className="card">
          <div className="card-header">
            <span className="card-icon">📦</span>
            <h2>Webpack Module Federation</h2>
          </div>
          <p>
            Module Federation is a Webpack 5 feature that allows multiple
            independent builds to form a single application at runtime. Each
            micro-frontend is built, tested, and deployed independently through
            its own CI/CD pipeline while sharing common dependencies like React.
          </p>
          <ul className="feature-list">
            <li>Independent deployment cycles per team</li>
            <li>Shared dependencies loaded once, not duplicated</li>
            <li>Runtime integration — no rebuild of the shell needed</li>
            <li>Lazy loading of remote modules on demand</li>
          </ul>
        </div>

        <div className="card">
          <div className="card-header">
            <span className="card-icon">☁️</span>
            <h2>AWS Architecture</h2>
          </div>
          <p>
            Each micro-frontend is deployed to Amazon S3 behind a shared
            CloudFront distribution. AWS CodePipeline orchestrates the build,
            test, and deploy stages using CodeBuild with automated security
            scanning.
          </p>
          <ul className="feature-list">
            <li>S3 + CloudFront for global low-latency delivery</li>
            <li>CodePipeline with build, test, and deploy stages</li>
            <li>Automated Security Helper (ASH) scanning</li>
            <li>CloudFront cache invalidation on deploy</li>
          </ul>
        </div>

        <div className="card">
          <div className="card-header">
            <span className="card-icon">🔗</span>
            <h2>How It Works</h2>
          </div>
          <p>
            The shell application loads remote entry manifests from{' '}
            <code>/tasks/remoteEntry.js</code> and{' '}
            <code>/analytics/remoteEntry.js</code> at runtime. These paths
            resolve relative to the current domain, making the architecture
            portable across environments.
          </p>
          <ul className="feature-list">
            <li>Shell hosts navigation and shared state</li>
            <li>Remotes expose React components via federation</li>
            <li>Shared store enables cross-app communication</li>
            <li>Path-based routing maps to S3 folder structure</li>
          </ul>
        </div>
      </div>
    </div>
  );
};

const App: React.FC = () => {
  const [view, setView] = useState<View>(() =>
    viewFromPath(window.location.pathname)
  );
  const [toasts, setToasts] = useState<Toast[]>([]);

  useEffect(() => {
    const onPop = () => setView(viewFromPath(window.location.pathname));
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  useEffect(() => {
    const onToast = (e: Event) => {
      const message = (e as CustomEvent<string>).detail;
      const id = Date.now() + crypto.getRandomValues(new Uint32Array(1))[0] / 4294967296;
      setToasts((prev) => [...prev, { id, message }]);
      setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, 2600);
    };
    window.addEventListener('demo:toast', onToast);
    return () => window.removeEventListener('demo:toast', onToast);
  }, []);

  const navigate = (next: View) => {
    const path = pathFromView(next);
    if (window.location.pathname !== path) {
      window.history.pushState({ view: next }, '', path);
    }
    setView(next);
  };

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          DemoApp
          <span className="brand-sub">Micro-Frontend Demo</span>
        </div>
        <nav className="nav">
          {ROUTES.map((r) => (
            <button
              key={r.view}
              className={view === r.view ? 'active' : ''}
              onClick={() => navigate(r.view)}
            >
              {r.label}
            </button>
          ))}
        </nav>
        <div className="topbar-right">
          <div className="avatars" title={TEAM_MEMBERS.join(', ')}>
            {TEAM_MEMBERS.map((name) => (
              <div key={name} className="avatar">
                {name[0]}
              </div>
            ))}
          </div>
        </div>
      </header>

      <main className="content">
        {view === 'home' && <Home onNavigate={navigate} />}
        {view === 'tasks' && (
          <Suspense fallback={<Fallback name="tasks" />}>
            <TasksApp />
          </Suspense>
        )}
        {view === 'analytics' && (
          <Suspense fallback={<Fallback name="analytics" />}>
            <AnalyticsApp />
          </Suspense>
        )}
      </main>

      <div className="toast-wrap">
        {toasts.map((t) => (
          <div key={t.id} className="toast">
            {t.message}
          </div>
        ))}
      </div>
    </div>
  );
};

export default App;
