import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import { Moon, Sun } from 'lucide-react'

const STORAGE_KEY = 'vibedapps-dark-mode'

function initialDarkMode() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (saved !== null) return JSON.parse(saved)
  } catch {
    // storage unavailable; fall through to the OS preference
  }
  return window.matchMedia('(prefers-color-scheme: dark)').matches
}

const linkClass = ({ isActive }) =>
  `rounded-md px-3 py-1.5 text-sm font-medium ${
    isActive
      ? 'bg-primary-600 text-white'
      : 'text-gray-600 hover:bg-gray-200 dark:text-gray-300 dark:hover:bg-gray-800'
  }`

export default function Layout() {
  const [darkMode, setDarkMode] = useState(initialDarkMode)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode)
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(darkMode))
    } catch {
      // storage unavailable; the toggle still works for this page
    }
  }, [darkMode])

  return (
    <div className="min-h-screen">
      <header className="border-b border-gray-200 bg-white dark:border-gray-800 dark:bg-gray-900">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <NavLink to="/" className="text-lg font-semibold tracking-tight">
            VibeDApps
          </NavLink>
          <nav className="flex items-center gap-1">
            <NavLink to="/" end className={linkClass}>Home</NavLink>
            <NavLink to="/generate" className={linkClass}>Generate</NavLink>
            <NavLink to="/projects" className={linkClass}>Projects</NavLink>
            <button
              type="button"
              onClick={() => setDarkMode((v) => !v)}
              className="ml-2 rounded-md p-2 text-gray-600 hover:bg-gray-200 dark:text-gray-300 dark:hover:bg-gray-800"
              aria-label={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8">
        <Outlet />
      </main>
    </div>
  )
}
