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
  subscribe(listener: (tasks: Task[]) => void): () => void;
  // writes omitted - analytics is read-only
}

declare global {
  interface Window {
    __DEMO__?: { store: DemoStore; team: string[] };
  }
}

const STANDALONE_TEAM = ['Ava', 'Ben', 'Chen', 'Dara', 'Elif'];

function seedStandalone(): Task[] {
  const now = Date.now();
  const day = 86_400_000;
  return [
    { id: 's1', title: 'Spec', description: '', status: 'done', priority: 'high', assignee: 'Ava', points: 5, createdAt: now - 7 * day, completedAt: now - 2 * day },
    { id: 's2', title: 'Design', description: '', status: 'done', priority: 'medium', assignee: 'Ben', points: 3, createdAt: now - 6 * day, completedAt: now - 2 * day },
    { id: 's3', title: 'Build shell', description: '', status: 'done', priority: 'high', assignee: 'Chen', points: 5, createdAt: now - 5 * day, completedAt: now - 1 * day },
    { id: 's4', title: 'Build tasks', description: '', status: 'in_progress', priority: 'high', assignee: 'Dara', points: 8, createdAt: now - 3 * day },
    { id: 's5', title: 'Build analytics', description: '', status: 'in_progress', priority: 'medium', assignee: 'Elif', points: 5, createdAt: now - 2 * day },
    { id: 's6', title: 'Wire shared store', description: '', status: 'review', priority: 'high', assignee: 'Ava', points: 3, createdAt: now - 2 * day },
    { id: 's7', title: 'CodePipeline draft', description: '', status: 'backlog', priority: 'medium', assignee: 'Ben', points: 5, createdAt: now - 1 * day },
  ];
}

function createStandaloneStore(): DemoStore {
  const tasks = seedStandalone();
  const listeners = new Set<(t: Task[]) => void>();
  return {
    getTasks: () => tasks.slice(),
    subscribe: (listener) => {
      listeners.add(listener);
      listener(tasks);
      return () => listeners.delete(listener);
    },
  };
}

export function getStore(): { store: DemoStore; team: string[] } {
  if (typeof window !== 'undefined' && window.__DEMO__) {
    return window.__DEMO__;
  }
  return { store: createStandaloneStore(), team: STANDALONE_TEAM };
}
