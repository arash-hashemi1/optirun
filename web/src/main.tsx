import React from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

function App() {
  return <main><p className="eyebrow">OPTIRUN · PID TUNING</p><h1>Find a better cruise controller.</h1><p>Your optimization runs and trial results will appear here.</p><button type="button">Create a run</button></main>
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>)
