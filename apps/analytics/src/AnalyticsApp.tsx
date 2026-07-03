import React, { useEffect, useMemo, useState } from 'react';
import './styles.css';
import { getStore, Task, TaskStatus } from './storeClient';

const STATUS_META: Record<
  TaskStatus,
  { label: string; color: string }
> = {
  backlog: { label: 'Backlog', color: '#6b7394' },
  in_progress: { label: 'In Progress', color: '#4cc9f0' },
  review: { label: 'In Review', color: '#f4a261' },
  done: { label: 'Done', color: '#3ddc97' },
};

const DAYS = 7;

function dayBuckets(tasks: Task[]) {
  const buckets: { label: string; count: number; points: number }[] = [];
  const now = new Date();
  now.setHours(0, 0, 0, 0);
  for (let i = DAYS - 1; i >= 0; i--) {
    const start = new Date(now);
    start.setDate(start.getDate() - i);
    const end = new Date(start);
    end.setDate(end.getDate() + 1);
    const day = tasks.filter(
      (t) =>
        t.completedAt !== undefined &&
        t.completedAt >= start.getTime() &&
        t.completedAt < end.getTime()
    );
    buckets.push({
      label: start.toLocaleDateString(undefined, { weekday: 'short' }),
      count: day.length,
      points: day.reduce((s, t) => s + t.points, 0),
    });
  }
  return buckets;
}

const AnalyticsApp: React.FC = () => {
  const { store, team } = useMemo(() => getStore(), []);
  const [tasks, setTasks] = useState<Task[]>(() => store.getTasks());

  useEffect(() => store.subscribe(setTasks), [store]);

  const stats = useMemo(() => {
    const total = tasks.length;
    const done = tasks.filter((t) => t.status === 'done').length;
    const inProgress = tasks.filter((t) => t.status === 'in_progress').length;
    const review = tasks.filter((t) => t.status === 'review').length;
    const backlog = tasks.filter((t) => t.status === 'backlog').length;
    const donePoints = tasks
      .filter((t) => t.status === 'done')
      .reduce((s, t) => s + t.points, 0);
    const totalPoints = tasks.reduce((s, t) => s + t.points, 0);
    const completion = total === 0 ? 0 : Math.round((done / total) * 100);
    return {
      total,
      done,
      inProgress,
      review,
      backlog,
      donePoints,
      totalPoints,
      completion,
    };
  }, [tasks]);

  const buckets = useMemo(() => dayBuckets(tasks), [tasks]);
  const maxBucket = Math.max(1, ...buckets.map((b) => b.count));

  const byAssignee = useMemo(() => {
    const map = new Map<string, { points: number; completed: number }>();
    for (const m of team) map.set(m, { points: 0, completed: 0 });
    for (const t of tasks) {
      if (t.status !== 'done') continue;
      const cur = map.get(t.assignee) ?? { points: 0, completed: 0 };
      cur.points += t.points;
      cur.completed += 1;
      map.set(t.assignee, cur);
    }
    return Array.from(map.entries())
      .map(([name, v]) => ({ name, ...v }))
      .sort((a, b) => b.points - a.points);
  }, [tasks, team]);

  const topPoints = Math.max(1, ...byAssignee.map((b) => b.points));

  // Donut: each status takes a slice of the total.
  const donutGradient = useMemo(() => {
    const total = stats.total || 1;
    const order: TaskStatus[] = ['done', 'review', 'in_progress', 'backlog'];
    let acc = 0;
    const stops: string[] = [];
    for (const s of order) {
      const count =
        s === 'done'
          ? stats.done
          : s === 'review'
          ? stats.review
          : s === 'in_progress'
          ? stats.inProgress
          : stats.backlog;
      const start = (acc / total) * 360;
      acc += count;
      const end = (acc / total) * 360;
      stops.push(`${STATUS_META[s].color} ${start}deg ${end}deg`);
    }
    // If there are truly no tasks, show a neutral ring.
    if (stats.total === 0) return 'conic-gradient(#262e4a 0deg 360deg)';
    return `conic-gradient(${stops.join(', ')})`;
  }, [stats]);

  return (
    <div className="analytics">
      <div className="kpi-grid">
        <KPI
          label="Total tasks"
          value={stats.total}
          sub={`${stats.totalPoints} story points`}
          glow="rgba(124, 92, 255, 0.25)"
        />
        <KPI
          label="Completed"
          value={stats.done}
          sub={`${stats.donePoints} points delivered`}
          delta={{ text: `${stats.completion}% done`, kind: 'up' }}
          glow="rgba(61, 220, 151, 0.25)"
        />
        <KPI
          label="In Progress"
          value={stats.inProgress}
          sub={`${stats.review} in review`}
          glow="rgba(76, 201, 240, 0.25)"
        />
        <KPI
          label="Backlog"
          value={stats.backlog}
          sub="Awaiting pickup"
          glow="rgba(244, 162, 97, 0.25)"
        />
      </div>

      <div className="chart-row">
        <div className="panel">
          <h3>Throughput · last {DAYS} days</h3>
          <p className="panel-sub">Tasks completed per day</p>
          <div className="bars">
            {buckets.map((b, i) => (
              <div className="bar-col" key={i}>
                <div
                  className="bar"
                  data-value={b.count}
                  style={{
                    height: `${(b.count / maxBucket) * 100}%`,
                    minHeight: b.count === 0 ? 4 : undefined,
                    opacity: b.count === 0 ? 0.25 : 1,
                  }}
                />
                <div className="bar-label">{b.label}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="panel">
          <h3>Status breakdown</h3>
          <p className="panel-sub">Distribution across the workflow</p>
          <div className="donut-wrap">
            <div className="donut" style={{ background: donutGradient }}>
              <div className="donut-center">
                <div className="num">{stats.completion}%</div>
                <div className="lbl">complete</div>
              </div>
            </div>
            <div className="legend">
              {(['done', 'review', 'in_progress', 'backlog'] as TaskStatus[]).map((s) => {
                const count =
                  s === 'done'
                    ? stats.done
                    : s === 'review'
                    ? stats.review
                    : s === 'in_progress'
                    ? stats.inProgress
                    : stats.backlog;
                return (
                  <div className="legend-row" key={s}>
                    <div className="legend-label">
                      <span
                        className="legend-dot"
                        style={{ background: STATUS_META[s].color }}
                      />
                      {STATUS_META[s].label}
                    </div>
                    <div className="legend-value">{count}</div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      <div className="panel">
        <h3>Team leaderboard</h3>
        <p className="panel-sub">Story points delivered per teammate</p>
        <div className="leader-list">
          {byAssignee.map((m) => (
            <div className="leader" key={m.name}>
              <div className="leader-avatar">{m.name[0]}</div>
              <div>
                <div className="leader-name">{m.name}</div>
                <div className="leader-bar">
                  <div
                    className="leader-bar-fill"
                    style={{ width: `${(m.points / topPoints) * 100}%` }}
                  />
                </div>
              </div>
              <div className="leader-points">
                {m.points} pts · {m.completed} done
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

const KPI: React.FC<{
  label: string;
  value: number | string;
  sub?: string;
  delta?: { text: string; kind: 'up' | 'down' };
  glow?: string;
}> = ({ label, value, sub, delta, glow }) => (
  <div
    className="kpi"
    style={{ ['--kpi-glow' as never]: glow } as React.CSSProperties}
  >
    <div className="kpi-label">{label}</div>
    <div className="kpi-value">{value}</div>
    {sub && <div className="kpi-delta">{sub}</div>}
    {delta && <div className={`kpi-delta ${delta.kind}`}>{delta.text}</div>}
  </div>
);

export default AnalyticsApp;
