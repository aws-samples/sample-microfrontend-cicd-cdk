import React from 'react';
import { createRoot } from 'react-dom/client';
import TasksApp from './TasksApp';

const container = document.getElementById('root');
if (container) {
  createRoot(container).render(
    <div style={{ padding: 24 }}>
      <TasksApp />
    </div>
  );
}
