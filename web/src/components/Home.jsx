import { Link } from 'react-router-dom'
import { FolderOpen, Sparkles } from 'lucide-react'

const STEPS = [
  ['Smart contract', 'ERC20, ERC721, ERC1155, DAO, DeFi, marketplace or custom; compiled with Hardhat when available.'],
  ['Security audit', 'The contract is reviewed for common vulnerabilities and a report is written next to it.'],
  ['Backend and frontend', 'An API server and a UI wired to the real contract ABI.'],
  ['Tests and integration', 'A Hardhat test suite, deploy scripts, config and a README.'],
]

export default function Home() {
  return (
    <div className="space-y-10">
      <section className="max-w-2xl space-y-4">
        <h1 className="text-4xl font-bold tracking-tight">Generate a complete DApp from one spec.</h1>
        <p className="text-lg text-gray-600 dark:text-gray-400">
          Six agents run in sequence over a shared context and produce a Solidity contract,
          a backend, a frontend, a test suite and a security audit, packaged as a project you
          can run.
        </p>
        <div className="flex flex-wrap gap-3 pt-2">
          <Link to="/generate" className="btn-primary">
            <Sparkles className="h-4 w-4" /> Create a DApp
          </Link>
          <Link to="/projects" className="btn-secondary">
            <FolderOpen className="h-4 w-4" /> Browse projects
          </Link>
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-2">
        {STEPS.map(([title, text], i) => (
          <div key={title} className="card">
            <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-primary-600">Stage {i + 1}</div>
            <h2 className="font-semibold">{title}</h2>
            <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">{text}</p>
          </div>
        ))}
      </section>
    </div>
  )
}
