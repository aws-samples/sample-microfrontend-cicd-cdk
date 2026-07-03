import React from 'react';
import { createRoot } from 'react-dom/client';
import AnalyticsApp from './AnalyticsApp';

const container = document.getElementById('root');
if (container) {
  createRoot(container).render(
    <div style={{ padding: 24 }}>
      <AnalyticsApp />
    </div>
  );
}
