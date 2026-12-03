"use client"

import { useState, useTransition } from "react"
import { useRouter } from "next/navigation"
import { toast } from "sonner"
import { IconFolder, IconPlus, IconSearch } from "@tabler/icons-react"
import { Input } from "@/components/ui/input"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Spinner } from "@/components/ui/spinner"
import { addProjectToComparison, createProjectInComparison } from "../actions"

/**
 * Last row of the grid: adds an existing project to this template's comparison,
 * or creates a new one. Either way an empty screening is created — criteria stay
 * open for manual assessment until AI extraction is run.
 */
export function AddProjectRow({
  templateId,
  templateName,
  availableProjects,
  stickyWidth,
  colSpan,
}: {
  templateId: string
  templateName: string
  availableProjects: { id: string; name: string }[]
  stickyWidth: number
  colSpan: number
}) {
  const router = useRouter()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState("")
  const [pending, startTransition] = useTransition()

  const q = query.trim().toLowerCase()
  const matches = availableProjects.filter((p) => p.name.toLowerCase().includes(q))
  const exact = availableProjects.some((p) => p.name.toLowerCase() === q)

  function run(action: () => Promise<{ ok: boolean; error?: string }>, name: string) {
    startTransition(async () => {
      const result = await action()
      if (!result.ok) {
        toast.error("Couldn't add project", { description: result.error })
        return
      }
      toast.success(`${name} added`, { description: "Criteria are empty until AI extraction is run, or fill them in manually." })
      setOpen(false)
      setQuery("")
      router.refresh()
    })
  }

  return (
    <tr>
      <td className="sticky left-0 z-20 border-b border-border bg-card p-0" style={{ width: stickyWidth, minWidth: stickyWidth }} colSpan={2}>
        <Popover open={open} onOpenChange={setOpen}>
          <PopoverTrigger
            render={
              <button
                type="button"
                className="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm text-muted-foreground transition-colors hover:bg-(--row-hover) hover:text-foreground"
              />
            }
          >
            <IconPlus className="size-4" />
            Add project
          </PopoverTrigger>
          <PopoverContent align="start" className="w-80 gap-0 p-0">
            <div className="relative border-b border-border">
              <IconSearch className="pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-muted-foreground" />
              <Input
                autoFocus
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && q && !exact && !pending) {
                    run(() => createProjectInComparison({ templateId, name: query }), query.trim())
                  }
                }}
                placeholder="Find or create a project"
                aria-label="Find or create a project"
                className="h-9 rounded-none border-0 pl-8 shadow-none focus-visible:ring-0"
              />
            </div>
            <div className="flex max-h-64 flex-col overflow-y-auto p-1" role="listbox" aria-label="Projects">
              {matches.length > 0 && (
                <span className="px-2 pt-1.5 pb-1 text-[11px] font-medium text-muted-foreground">
                  Not yet compared on {templateName}
                </span>
              )}
              {matches.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  role="option"
                  aria-selected={false}
                  disabled={pending}
                  onClick={() => run(() => addProjectToComparison({ templateId, projectId: p.id }), p.name)}
                  className="flex items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent disabled:opacity-50"
                >
                  <IconFolder className="size-4 text-muted-foreground" />
                  <span className="truncate">{p.name}</span>
                </button>
              ))}
              {matches.length === 0 && !q && (
                <span className="px-2 py-3 text-center text-xs text-muted-foreground">
                  All projects are in this comparison. Type a name to create a new one.
                </span>
              )}
              {q && !exact && (
                <button
                  type="button"
                  disabled={pending}
                  onClick={() => run(() => createProjectInComparison({ templateId, name: query }), query.trim())}
                  className="mt-0.5 flex items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent disabled:opacity-50"
                >
                  {pending ? <Spinner className="size-4" /> : <IconPlus className="size-4 text-muted-foreground" />}
                  <span className="truncate">
                    Create project “<span className="font-medium">{query.trim()}</span>”
                  </span>
                </button>
              )}
            </div>
          </PopoverContent>
        </Popover>
      </td>
      <td colSpan={colSpan} className="border-b border-border" />
    </tr>
  )
}
