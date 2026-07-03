// The remote reads the shared store from window.__DEMO__ when embedded
// in the shell. When running standalone on :3001, it builds its own local
// store with seed data so the UI still works.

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

declare global {
  interface Window {
    __DEMO__?: { store: DemoStore; team: string[] };
  }
}

const STANDALONE_TEAM = ['Ava', 'Ben', 'Chen', 'Dara', 'Elif'];

function createStandaloneStore(): DemoStore {
  const now = Date.now();
  const day = 86_400_000;
  let tasks: Task[] = [
    {
      id: 't-1',
      title: 'Draft Kanban column layout',
      description: 'Stub the four columns and sample cards.',
      status: 'done',
      priority: 'medium',
      assignee: 'Ava',
      points: 3,
      createdAt: now - 5 * day,
      completedAt: now - 1 * day,
    },
    {
      id: 't-2',
      title: 'Hook up drag and drop',
      description: 'HTML5 DnD across columns with visual feedback.',
      status: 'in_progress',
      priority: 'high',
      assignee: 'Ben',
      points: 5,
      createdAt: now - 2 * day,
    },
    {
      id: 't-3',
      title: 'Wire shared store for MFEs',
      description: 'Read window.__DEMO__ or fall back to local store.',
      status: 'backlog',
      priority: 'high',
      assignee: 'Chen',
      points: 5,
      createdAt: now - 1 * day,
    },
  ];
  const listeners = new Set<(t: Task[]) => void>();
  const notify = () => listeners.forEach((l) => l(tasks));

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
      tasks = tasks.map((t) =>
        t.id === id
          ? {
              ...t,
              status,
              completedAt: status === 'done' ? Date.now() : undefined,
            }
          : t
      );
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

export function getStore(): { store: DemoStore; team: string[] } {
  if (typeof window !== 'undefined' && window.__DEMO__) {
    return window.__DEMO__;
  }
  return { store: createStandaloneStore(), team: STANDALONE_TEAM };
}

export function emitToast(message: string) {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('demo:toast', { detail: message }));
  }
}
