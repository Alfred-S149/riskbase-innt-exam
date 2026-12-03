"use client"

import { useRouter } from "next/navigation"
import { IconChevronRight, IconLayoutColumns } from "@tabler/icons-react"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { CountCell } from "@/components/ui/count-cell"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"
import type { CompareTemplateSummary } from "../overview"

/** Compare landing page: pick the template whose projects you want to compare. */
export function CompareTemplates({ templates }: { templates: CompareTemplateSummary[] }) {
  const router = useRouter()
  const active = templates.filter((t) => t.projects > 0)
  const idle = templates.filter((t) => !active.includes(t))

  return (
    <div className="flex flex-1 flex-col gap-6 p-8">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold text-foreground">Compare</h1>
        <p className="text-sm text-muted-foreground">
          Projects are compared within one template, on its criteria and weights. Choose a template to open the comparison.
        </p>
      </div>

      {active.length === 0 ? (
        <Empty className="border border-dashed">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <IconLayoutColumns />
            </EmptyMedia>
            <EmptyTitle>Nothing to compare yet</EmptyTitle>
            <EmptyDescription>Run a screening on a project with a template, and it shows up here.</EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button variant="outline" size="sm" onClick={() => router.push("/projects")}>
              Go to projects
            </Button>
          </EmptyContent>
        </Empty>
      ) : (
        <Card className="gap-0 py-0">
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="w-[380px]">Template</TableHead>
                <TableHead>Projects</TableHead>
                <TableHead className="w-56">Review progress</TableHead>
                <TableHead>
                  <HeadHint hint="Unreviewed information gaps and criteria marked for follow-up">Open</HeadHint>
                </TableHead>
                <TableHead>
                  <HeadHint hint="Dealbreaker criteria currently scored −2">DB</HeadHint>
                </TableHead>
                <TableHead>Last activity</TableHead>
                <TableHead className="w-10" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {active.map((t) => (
                <TableRow key={t.id} className="cursor-pointer" onClick={() => router.push(`/compare/${t.id}`)}>
                  <TableCell>
                    <div className="flex flex-col gap-0.5">
                      <span className="font-medium text-foreground">{t.name}</span>
                      {t.description && <span className="line-clamp-1 text-xs text-muted-foreground">{t.description}</span>}
                    </div>
                  </TableCell>
                  <TableCell className="tabular-nums">{t.projects}</TableCell>
                  <TableCell>
                    <Progress reviewed={t.reviewed} total={t.total} />
                  </TableCell>
                  <TableCell>
                    <CountCell count={t.open} dot="bg-indicator-gap" />
                  </TableCell>
                  <TableCell>
                    <CountCell count={t.dealbreakers} dot="bg-destructive" />
                  </TableCell>
                  <TableCell className="text-muted-foreground">{t.lastActivity ?? "—"}</TableCell>
                  <TableCell>
                    <IconChevronRight className="size-4 text-muted-foreground" aria-hidden="true" />
                  </TableCell>
                </TableRow>
              ))}
              {idle.map((t) => (
                <TableRow key={t.id} className="hover:bg-transparent">
                  <TableCell>
                    <span className="text-muted-foreground">{t.name}</span>
                  </TableCell>
                  <TableCell colSpan={6} className="text-xs text-muted-foreground">
                    No screenings yet
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
    </div>
  )
}

function Progress({ reviewed, total }: { reviewed: number; total: number }) {
  const share = total ? reviewed / total : 0
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs text-muted-foreground tabular-nums">
        <span className="font-medium text-foreground">{reviewed}</span> of {total} reviewed
      </span>
      <span className="block h-1 w-full overflow-hidden rounded-full bg-muted" aria-hidden="true">
        <span className={cn("block h-full rounded-full bg-foreground/60")} style={{ width: `${share * 100}%` }} />
      </span>
    </div>
  )
}

function HeadHint({ hint, children }: { hint: string; children: React.ReactNode }) {
  return (
    <Tooltip>
      <TooltipTrigger render={<span />} className="cursor-help">
        {children}
      </TooltipTrigger>
      <TooltipContent>{hint}</TooltipContent>
    </Tooltip>
  )
}
