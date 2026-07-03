import React, { useEffect, useMemo, useState } from 'react';
import './styles.css';
import {
  emitToast,
  getStore,
  Task,
  TaskPriority,
  TaskStatus,
} from './storeClient';

const COLUMNS: { id: TaskStatus; label: string }[] = [
  { id: 'backlog', label: 'Backlog' },
  { id: 'in_progress', label: 'In Progress' },
  { id: 'review', label: 'In Review' },
  { id: 'done', label: 'Done' },
];

type PriorityFilter = 'all' | TaskPriority;

const initialDraft = (team: string[]): Omit<Task, 'id' | 'createdAt'> => ({
  title: '',
  description: '',
  status: 'backlog',
  priority: 'medium',
  assignee: team[0] ?? 'Ava',
  points: 3,
});

function labelFor(s: TaskStatus): string {
  return COLUMNS.find((c) => c.id === s)?.label ?? s;
}

function capitalize(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

const TasksApp: React.FC = () => {
  const { store, team } = useMemo(() => getStore(), []);
  const [tasks, setTasks] = useState<Task[]>(() => store.getTasks());
  const [query, setQuery] = useState('');
  const [priority, setPriority] = useState<PriorityFilter>('all');
  const [dragId, setDragId] = useState<string | null>(null);
  const [dropCol, setDropCol] = useState<TaskStatus | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [draft, setDraft] = useState(initialDraft(team));

  useEffect(() => store.subscribe(setTasks), [store]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return tasks.filter((t) => {
      if (priority !== 'all' && t.priority !== priority) return false;
      if (!q) return true;
      return (
        t.title.toLowerCase().includes(q) ||
        t.description.toLowerCase().includes(q) ||
        t.assignee.toLowerCase().includes(q)
      );
    });
  }, [tasks, query, priority]);

  const byColumn = useMemo(() => {
    const map: Record<TaskStatus, Task[]> = {
      backlog: [],
      in_progress: [],
      review: [],
      done: [],
    };
    for (const t of filtered) map[t.status].push(t);
    return map;
  }, [filtered]);

  const onDrop = (status: TaskStatus): void => {
    if (!dragId) return;
    const task = tasks.find((t) => t.id === dragId);
    if (task && task.status !== status) {
      store.moveTask(dragId, status);
      emitToast(`Moved "${task.title}" to ${labelFor(status)}`);
    }
    setDragId(null);
    setDropCol(null);
  };

  const createTask = (): void => {
    const title = draft.title.trim();
    if (!title) return;
    store.addTask({ ...draft, title });
    emitToast(`Created "${title}"`);
    setModalOpen(false);
    setDraft(initialDraft(team));
  };

  return (
    <div className="tasks">
      <div className="tasks-toolbar">
        <h2>Kanban Board</h2>
        <span className="meta">
          {tasks.length} tasks · {team.length} teammates
        </span>
        <input
          className="search"
          placeholder="Search title, description, or assignee…"
          value={query}
          onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
            setQuery(e.target.value)
          }
        />
        <div className="filter-group" role="group" aria-label="Priority filter">
          {(['all', 'high', 'medium', 'low'] as PriorityFilter[]).map((p) => (
            <button
              key={p}
              className={`filter ${priority === p ? 'active' : ''}`}
              onClick={() => setPriority(p)}
            >
              {p === 'all' ? 'All' : capitalize(p)}
            </button>
          ))}
        </div>
        <button className="new-btn" onClick={() => setModalOpen(true)}>
          + New Task
        </button>
      </div>

      <div className="board">
        {COLUMNS.map((col) => (
          <div
            key={col.id}
            className={`column c-${col.id} ${
              dropCol === col.id ? 'drop-target' : ''
            }`}
            onDragOver={(e: React.DragEvent<HTMLDivElement>) => {
              e.preventDefault();
              setDropCol(col.id);
            }}
            onDragLeave={() =>
              setDropCol((c) => (c === col.id ? null : c))
            }
            onDrop={(e: React.DragEvent<HTMLDivElement>) => {
              e.preventDefault();
              onDrop(col.id);
            }}
          >
            <div className="column-header">
              <div className="column-title">
                <span className="column-dot" />
                {col.label}
              </div>
              <span className="column-count">{byColumn[col.id].length}</span>
            </div>
            <div className="column-body">
              {byColumn[col.id].map((task) => (
                <article
                  key={task.id}
                  className={`card ${dragId === task.id ? 'dragging' : ''}`}
                  draggable
                  onDragStart={() => setDragId(task.id)}
                  onDragEnd={() => {
                    setDragId(null);
                    setDropCol(null);
                  }}
                >
                  <button
                    className="card-delete"
                    title="Delete task"
                    onClick={() => {
                      store.deleteTask(task.id);
                      emitToast(`Deleted "${task.title}"`);
                    }}
                  >
                    ×
                  </button>
                  <h3 className="card-title">{task.title}</h3>
                  {task.description ? (
                    <p className="card-desc">{task.description}</p>
                  ) : null}
                  <div className="card-foot">
                    <span className={`badge p-${task.priority}`}>
                      {capitalize(task.priority)}
                    </span>
                    <span className="points">{task.points} pts</span>
                    <span className="assignee" title={task.assignee}>
                      {task.assignee[0]}
                    </span>
                  </div>
                </article>
              ))}
              {byColumn[col.id].length === 0 ? (
                <div className="empty-col">Drop a card here</div>
              ) : null}
            </div>
          </div>
        ))}
      </div>

      {modalOpen ? (
        <div className="modal-backdrop" onClick={() => setModalOpen(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>New task</h3>
            <div className="field">
              <label>Title</label>
              <input
                autoFocus
                value={draft.title}
                onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                  setDraft({ ...draft, title: e.target.value })
                }
                placeholder="What needs doing?"
              />
            </div>
            <div className="field">
              <label>Description</label>
              <textarea
                value={draft.description}
                onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) =>
                  setDraft({ ...draft, description: e.target.value })
                }
                placeholder="Optional context for your teammate"
              />
            </div>
            <div className="row">
              <div className="field">
                <label>Status</label>
                <select
                  value={draft.status}
                  onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
                    setDraft({
                      ...draft,
                      status: e.target.value as TaskStatus,
                    })
                  }
                >
                  {COLUMNS.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Priority</label>
                <select
                  value={draft.priority}
                  onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
                    setDraft({
                      ...draft,
                      priority: e.target.value as TaskPriority,
                    })
                  }
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </div>
              <div className="field">
                <label>Points</label>
                <select
                  value={draft.points}
                  onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
                    setDraft({ ...draft, points: Number(e.target.value) })
                  }
                >
                  {[1, 2, 3, 5, 8, 13].map((p) => (
                    <option key={p} value={p}>
                      {p}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="field">
              <label>Assignee</label>
              <select
                value={draft.assignee}
                onChange={(e: React.ChangeEvent<HTMLSelectElement>) =>
                  setDraft({ ...draft, assignee: e.target.value })
                }
              >
                {team.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
            <div className="modal-actions">
              <button className="btn" onClick={() => setModalOpen(false)}>
                Cancel
              </button>
              <button
                className="btn btn-primary"
                disabled={!draft.title.trim()}
                onClick={createTask}
              >
                Create
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
};

export default TasksApp;
