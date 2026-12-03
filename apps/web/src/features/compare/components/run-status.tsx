"use client"

import { IconAlertTriangle, IconSparkles } from "@tabler/icons-react"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import type { ScreeningRun } from "@/features/screenings"

export const isRunActive = (run: ScreeningRun | undefined) => run?.status === "queued" || run?.status === "running"

/**
 * AI run state under a project name: progress while running, the error when it failed,
 * and a start button for projects without AI results yet.
 */
export function RunStatus({
  run,
  hasResults,
  pending,
  onRun,
}: {
  run: ScreeningRun | undefined
  hasResults: boolean
  pending: boolean
  onRun: () => void
}) {
  if (pending || isRunActive(run)) {
    const progress = run && run.total > 0 ? ` ${run.done}/${run.total}` : ""
    return (
      <span className="flex items-center gap-1.5 text-xs text-muted-foreground" role="status">
        <Spinner className="size-3" />
        {run?.status === "running" ? `Screening…${progress}` : "Starting screening…"}
      </span>
    )
  }
  if (run?.status === "failed") {
    return (
      <span className="flex items-center gap-1.5 text-xs text-destructive" title={run.error}>
        <IconAlertTriangle className="size-3 shrink-0" />
        Screening failed
        <Button variant="link" size="xs" className="h-auto px-0 text-xs" onClick={onRun}>
          Retry
        </Button>
      </span>
    )
  }
  if (!hasResults) {
    return (
      <Button variant="outline" size="xs" className="w-fit" onClick={onRun}>
        <IconSparkles data-icon="inline-start" />
        Run AI screening
      </Button>
    )
  }
  return null
}
