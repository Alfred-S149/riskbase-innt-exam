"use client"

import { IconCheck, IconLock, IconPencil, IconPlus, IconRefreshAlert, IconUser } from "@tabler/icons-react"
import { isDealbreaker, type CellReview, type FieldResult, type TemplateField } from "@/features/screenings"
import { cn } from "@/lib/utils"
import { SCORE_TITLE, ScoreDot } from "./score-chip"

interface FieldCellProps {
  cellId: string
  field: TemplateField
  result: FieldResult | undefined
  review: CellReview | undefined
  /** Explicitly locked against AI re-runs (reviewed cells are kept anyway). */
  locked?: boolean
  selected: boolean
  onSelect: () => void
}

export function FieldCell({ cellId, field, result, review, locked, selected, onSelect }: FieldCellProps) {
  const base =
    "flex size-full min-h-full scroll-mt-24 scroll-ml-[340px] flex-col justify-start gap-1.5 px-4 py-3 text-left outline-none transition-colors"

  // Nothing from the AI and nobody has assessed it yet: invite a manual assessment.
  if (!result && !review) {
    return (
      <button
        type="button"
        data-cell={cellId}
        onClick={onSelect}
        aria-label={`Assess ${field.name} manually`}
        className={cn(
          base,
          "group/empty min-h-16 justify-center hover:bg-accent focus-visible:bg-accent",
          selected && "bg-accent ring-2 ring-primary/60 ring-inset"
        )}
      >
        {/* Empty stays blank so filled cells stand out; the action shows on hover or keyboard focus. */}
        <span className="hidden items-center gap-1 text-[11px] text-muted-foreground group-hover/empty:flex group-focus-visible/empty:flex">
          <IconPlus className="size-3" />
          Add manually
        </span>
      </button>
    )
  }

  const isGap = review ? review.status === "follow_up" : !!result?.isGap
  const dealbreaker = isDealbreaker(field, result, review)
  const score = isGap ? null : (review?.score ?? result!.score)
  const title = dealbreaker ? "Dealbreaker" : isGap ? "Information gap" : SCORE_TITLE[score!]
  const summary = review?.rationale || (isGap ? field.gapInstruction : result?.extractedContent)

  // Only what a person did, and what is critical, gets an icon; an unreviewed AI
  // proposal is the default state and stays unmarked.
  const marks = [
    review?.status === "accepted" && { icon: IconCheck, label: "Reviewed — agreed with the AI" },
    review?.status === "overridden" && { icon: IconPencil, label: "Reviewed — score adjusted" },
    review?.status === "manual" && { icon: IconUser, label: "Assessed manually" },
    locked && { icon: IconLock, label: "Locked: AI re-runs keep this result" },
    // A re-run changed the AI's score after this was reviewed: worth a second look.
    review &&
      result &&
      !result.isGap &&
      review.aiScoreAtReview != null &&
      review.aiScoreAtReview !== result.score && { icon: IconRefreshAlert, label: "AI score changed since review" },
  ].filter(Boolean) as { icon: typeof IconCheck; label: string }[]

  return (
    <button
      type="button"
      data-cell={cellId}
      onClick={onSelect}
      aria-pressed={selected}
      className={cn(
        base,
        "hover:bg-accent focus-visible:bg-accent",
        selected && "bg-accent ring-2 ring-primary/60 ring-inset"
      )}
    >
      {/* Dot + short title on one line, the description underneath. */}
      <span className="flex items-center gap-2">
        <ScoreDot score={score} reviewed={!!review} gap={isGap} />
        <span className="truncate text-[13px] leading-[1.4] font-semibold text-foreground">{title}</span>
        {marks.length > 0 && (
          <span className="ml-auto flex shrink-0 items-center gap-1">
            {marks.map(({ icon: Icon, label }) => (
              <Icon key={label} className="size-3 text-muted-foreground" aria-label={label}>
                <title>{label}</title>
              </Icon>
            ))}
          </span>
        )}
      </span>
      {summary && <span className="line-clamp-3 text-[13px] leading-[1.45] text-foreground/80">{summary}</span>}
    </button>
  )
}
