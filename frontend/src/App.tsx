import { Link, NavLink, Route, Routes } from "react-router-dom";
import LandingPage from "./pages/LandingPage";
import AuditPage from "./pages/AuditPage";
import ComparePage from "./pages/ComparePage";

export default function App() {
  const nav = ({ isActive }: { isActive: boolean }) =>
    `rounded-md px-3 py-1.5 text-sm font-medium ${isActive ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:text-slate-900"}`;
  return (
    <div className="min-h-screen">
      <header className="no-print sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
          <Link to="/" className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">AI</span>
            <span className="font-semibold text-slate-900">Marketing Intelligence <span className="hidden text-slate-400 sm:inline">· SEO Audit</span></span>
          </Link>
          <nav className="flex gap-1">
            <NavLink to="/" end className={nav}>New audit</NavLink>
            <NavLink to="/compare" className={nav}>Compare</NavLink>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/audits/:id" element={<AuditPage />} />
          <Route path="/compare" element={<ComparePage />} />
        </Routes>
      </main>
    </div>
  );
}
