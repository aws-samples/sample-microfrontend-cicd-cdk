import React from 'react';
import { createRoot } from 'react-dom/client';
import { installGlobalStore } from './store';
import App from './App';
import './styles.css';

// Publish the shared store BEFORE mounting so remotes can consume it safely.
installGlobalStore();

const container = document.getElementById('root');
if (container) {
  createRoot(container).render(<App />);
}
