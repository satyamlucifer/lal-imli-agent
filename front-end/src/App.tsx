import { Routes, Route, NavLink, useLocation } from 'react-router-dom'
import { Cpu, BarChart2, Database, Activity, Zap } from 'lucide-react'
import InstrumentationPage from './pages/InstrumentationPage'
import AnalyticsPage from './pages/AnalyticsPage'
import ContextPage from './pages/ContextPage'
import TracesPage from './pages/TracesPage'

const NAV = [
  { to: '/',              label: 'Instrumentation', icon: Cpu },
  { to: '/analytics',     label: 'Analytics',       icon: BarChart2 },
  { to: '/context',       label: 'Context Layer',   icon: Database },
  { to: '/traces',        label: 'Traces',          icon: Activity },
]

export default function App() {
  return (
    <div className="app-shell">
      {/* ── Top bar ── */}
      <header className="topbar">
        <Zap size={20} color="var(--accent-primary)" />
        <span className="topbar-logo">Lal Imli</span>
        <span className="topbar-subtitle">Agentic Analytics · Click-a-thon 2026</span>
      </header>

      {/* ── Sidebar ── */}
      <nav className="sidebar">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
          >
            <Icon size={16} />
            {label}
          </NavLink>
        ))}
      </nav>

      {/* ── Main ── */}
      <main className="main-content">
        <Routes>
          <Route path="/"           element={<InstrumentationPage />} />
          <Route path="/analytics"  element={<AnalyticsPage />} />
          <Route path="/context"    element={<ContextPage />} />
          <Route path="/traces"     element={<TracesPage />} />
        </Routes>
      </main>
    </div>
  )
}
