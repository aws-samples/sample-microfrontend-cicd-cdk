// Lightweight shared store published by the shell for remotes to consume.
// Avoids having to share a state library across independently deployed apps.

export type TaskStatus = 'backlog' | 'in_progress' | 'review' | 'done';
export type TaskPriority = 'low' | 'medium' | 'high';

export interface Task {
  id: string;
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  assignee: string;
  points: number;
  createdAt: number;
  completedAt?: number;
}

export interface DemoStore {
  getTasks(): Task[];
  addTask(input: Omit<Task, 'id' | 'createdAt'>): Task;
  updateTask(id: string, patch: Partial<Task>): void;
  moveTask(id: string, status: TaskStatus): void;
  deleteTask(id: string): void;
  subscribe(listener: (tasks: Task[]) => void): () => void;
}

const TEAM = ['Ava', 'Ben', 'Chen', 'Dara', 'Elif'];

function seedTasks(): Task[] {
  const now = Date.now();
  const day = 24 * 60 * 60 * 1000;
  return [
    {
      id: 't-1001',
      title: 'Design onboarding flow',
      description: 'Wireframes for first-run experience and empty states.',
      status: 'done',
      priority: 'high',
      assignee: 'Ava',
      points: 5,
      createdAt: now - 8 * day,
      completedAt: now - 1 * day,
    },
    {
      id: 't-1002',
      title: 'Set up CodePipeline for shell app',
      description: 'CodeBuild -> S3 sync -> CloudFront invalidation.',
      status: 'in_progress',
      priority: 'high',
      assignee: 'Ben',
      points: 8,
      createdAt: now - 4 * day,
    },
    {
      id: 't-1003',
      title: 'Add analytics remote',
      description: 'Expose KPI widgets via Module Federation.',
      status: 'review',
      priority: 'medium',
      assignee: 'Chen',
      points: 5,
      createdAt: now - 3 * day,
    },
    {
      id: 't-1004',
      title: 'Write APG pattern draft',
      description: 'First pass on the pattern document and diagrams.',
      status: 'in_progress',
      priority: 'medium',
      assignee: 'Dara',
      points: 3,
      createdAt: now - 2 * day,
    },
    {
      id: 't-1005',
      title: 'Investigate remoteEntry caching',
      description: 'CloudFront TTL and cache-busting strategy for remotes.',
      status: 'backlog',
      priority: 'high',
      assignee: 'Elif',
      points: 5,
      createdAt: now - 1 * day,
    },
    {
      id: 't-1006',
      title: 'Add drag-and-drop to Kanban',
      description: 'Move cards across columns with HTML5 DnD.',
      status: 'done',
      priority: 'medium',
      assignee: 'Ava',
      points: 3,
      createdAt: now - 6 * day,
      completedAt: now - 2 * day,
    },
    {
      id: 't-1007',
      title: 'Wire shared store across MFEs',
      description: 'Expose a small store on window for remotes to subscribe.',
      status: 'done',
      priority: 'high',
      assignee: 'Ben',
      points: 5,
      createdAt: now - 5 * day,
      completedAt: now - 1 * day,
    },
    {
      id: 't-1008',
      title: 'Harden CSP for remote scripts',
      description: 'Allowlist CloudFront origins in the shell response headers.',
      status: 'backlog',
      priority: 'low',
      assignee: 'Chen',
      points: 2,
      createdAt: now - 1 * day,
    },
  ];
}

function loadTasks(): Task[] {
  return seedTasks();
}

function persist(_tasks: Task[]) {
  // In-memory only — state resets on page reload.
  // Integrate a backend API or database for persistent storage.
}

export function createStore(): DemoStore {
  let tasks: Task[] = loadTasks();
  const listeners = new Set<(tasks: Task[]) => void>();

  const notify = () => {
    persist(tasks);
    listeners.forEach((l) => l(tasks));
  };

  return {
    getTasks: () => tasks.slice(),
    addTask: (input) => {
      const task: Task = {
        ...input,
        id: `t-${Array.from(crypto.getRandomValues(new Uint8Array(4))).map(b => b.toString(36)).join('').slice(0, 6)}`,
        createdAt: Date.now(),
      };
      tasks = [task, ...tasks];
      notify();
      return task;
    },
    updateTask: (id, patch) => {
      tasks = tasks.map((t) => (t.id === id ? { ...t, ...patch } : t));
      notify();
    },
    moveTask: (id, status) => {
      tasks = tasks.map((t) => {
        if (t.id !== id) return t;
        return {
          ...t,
          status,
          completedAt: status === 'done' ? Date.now() : undefined,
        };
      });
      notify();
    },
    deleteTask: (id) => {
      tasks = tasks.filter((t) => t.id !== id);
      notify();
    },
    subscribe: (listener) => {
      listeners.add(listener);
      listener(tasks);
      return () => listeners.delete(listener);
    },
  };
}

export const TEAM_MEMBERS = TEAM;

declare global {
  interface Window {
    __DEMO__?: {
      store: DemoStore;
      team: string[];
    };
  }
}

export function installGlobalStore(): DemoStore {
  if (!window.__DEMO__) {
    window.__DEMO__ = { store: createStore(), team: TEAM };
  }
  return window.__DEMO__.store;
}
