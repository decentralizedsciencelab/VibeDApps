import { useState } from 'react'
import { ChevronDown, ChevronRight, File, Folder, FolderOpen } from 'lucide-react'

// Turn the API's flat path list into a nested tree, directories first.
function buildTree(entries) {
  const root = { name: '', path: '', type: 'directory', children: new Map() }
  for (const entry of entries) {
    const parts = entry.path.split('/')
    let node = root
    parts.forEach((part, i) => {
      const path = parts.slice(0, i + 1).join('/')
      if (!node.children.has(part)) {
        node.children.set(part, {
          name: part,
          path,
          type: i === parts.length - 1 ? entry.type : 'directory',
          children: new Map(),
        })
      }
      node = node.children.get(part)
    })
  }
  const sortChildren = (node) =>
    [...node.children.values()]
      .sort((a, b) => (a.type === b.type ? a.name.localeCompare(b.name) : a.type === 'directory' ? -1 : 1))
      .map((child) => ({ ...child, children: sortChildren(child) }))
  return sortChildren(root)
}

function Node({ node, depth, expanded, toggle, selected, onSelect }) {
  const isDir = node.type === 'directory'
  const isOpen = expanded.has(node.path)
  const isSelected = selected === node.path
  return (
    <li>
      <button
        type="button"
        onClick={() => (isDir ? toggle(node.path) : onSelect(node.path))}
        className={`flex w-full items-center gap-1 rounded px-1 py-0.5 text-left text-sm hover:bg-gray-100 dark:hover:bg-gray-800 ${
          isSelected ? 'bg-primary-50 text-primary-700 dark:bg-primary-900/40 dark:text-primary-200' : ''
        }`}
        style={{ paddingLeft: `${depth * 0.9 + 0.25}rem` }}
      >
        {isDir ? (
          <>
            {isOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
            {isOpen ? <FolderOpen className="h-4 w-4 text-amber-500" /> : <Folder className="h-4 w-4 text-amber-500" />}
          </>
        ) : (
          <>
            <span className="w-3.5" />
            <File className="h-4 w-4 text-gray-400" />
          </>
        )}
        <span className="truncate">{node.name}</span>
      </button>
      {isDir && isOpen && node.children.length > 0 && (
        <ul>
          {node.children.map((child) => (
            <Node key={child.path} node={child} depth={depth + 1} expanded={expanded}
                  toggle={toggle} selected={selected} onSelect={onSelect} />
          ))}
        </ul>
      )}
    </li>
  )
}

export default function FileTree({ entries, selected, onSelect }) {
  const tree = buildTree(entries)
  const [expanded, setExpanded] = useState(() => new Set(tree.filter((n) => n.type === 'directory').map((n) => n.path)))

  const toggle = (path) =>
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(path)) next.delete(path)
      else next.add(path)
      return next
    })

  if (entries.length === 0) return <p className="text-sm text-gray-500">No files.</p>

  return (
    <ul className="font-mono">
      {tree.map((node) => (
        <Node key={node.path} node={node} depth={0} expanded={expanded}
              toggle={toggle} selected={selected} onSelect={onSelect} />
      ))}
    </ul>
  )
}
