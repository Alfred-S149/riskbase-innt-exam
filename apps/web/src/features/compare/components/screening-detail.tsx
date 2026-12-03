"use client"

import { useState } from "react"
import dynamic from "next/dynamic"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { toast } from "sonner"
import { IconChevronRight, IconSparkles } from "@tabler/icons-react"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { type CellReview, type FieldResult, type Score, type SourceRef, type TemplateField } from "@/features/screenings"
import { cn } from "@/lib/utils"
import { reopenFieldReview, saveFieldReview } from "../actions"
import type { CompareData } from "../queries"
import { SCORE_TITLE } from "./score-chip"

// pdf.js needs the browser: load the viewer only on the client, when a source is opened.
const DocumentViewer = dynamic(() => import("./document-viewer").then((m) => m.DocumentViewer), { ssr: false })

/** "" = not assessed; "gap" = information gap; otherwise a score. */
type Choice = "" | "gap" | `${Score}`

const OPTIONS: { value: Choice; label: string }[] = [
  { value: "-2", label: `−2 ${SCORE_TITLE[-2]}` },
  { value: "-1", label: `−1 ${SCORE_TITLE[-1]}` },
  { value: "0", label: `0 ${SCORE_TITLE[0]}` },
  { value: "1", label: `+1 ${SCORE_TITLE[1]}` },
  { value: "2", label: `+2 ${SCORE_TITLE[2]}` },
  { value: "gap", label: "Information gap" },
  { value: "", label: "Clear" },
]

// Same tints as the score pills, so a row reads at a glance.
const TONE: Record<Exclude<Choice, "">, string> = {
  "-2": "bg-score-n2-bg text-score-n2 dark:bg-score-n2-bg",
  "-1": "bg-score-n1-bg text-score-n1 dark:bg-score-n1-bg",
  "0": "bg-score-0-bg text-score-0 dark:bg-score-0-bg",
  "1": "bg-score-p1-bg text-score-p1 dark:bg-score-p1-bg",
  "2": "bg-score-p2-bg text-score-p2 dark:bg-score-p2-bg",
  gap: "bg-muted text-foreground dark:bg-muted",
}

const ROW = "grid grid-cols-1 md:grid-cols-[minmax(200px,2fr)_minmax(220px,3fr)_180px_minmax(0,4fr)]"

export type ScreeningDetailProps = Pick<CompareData, "data" | "projects" | "currentUser" | "initialReviews"> & {
  screeningId: string
}

/**
 * One screening, criterion by criterion: what the criterion asks, what the material says
 * about it, and the project developer's own score and assessment.
 */
export function ScreeningDetail({ screeningId, data, projects, currentUser, initialReviews }: ScreeningDetailProps) {
  const screening = data.screenings.find((s) => s.id === screeningId)!
  const [reviews, setReviews] = useState<Record<string, CellReview>>(initialReviews[screeningId] ?? {})
  const [viewer, setViewer] = useState<{ documentName: string; focus?: { page: number; quote: string } } | null>(null)
  const fields = data.categories.flatMap((c) => c.fields)
  const total = fields.length
  const assessed = Object.keys(reviews).length
  const documents = projects[screening.projectId]?.documents ?? []

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 flex-col gap-0.5 px-8 pt-6 pb-4">
        <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-base">
          <Link href="/compare" className="text-muted-foreground transition-colors hover:text-foreground">
            Compare
          </Link>
          <IconChevronRight className="size-3.5 text-muted-foreground/60" aria-hidden="true" />
          <Link href={`/compare/${data.id}`} className="text-muted-foreground transition-colors hover:text-foreground">
            {data.name}
          </Link>
          <IconChevronRight className="size-3.5 text-muted-foreground/60" aria-hidden="true" />
          <h1 aria-current="page" className="truncate font-semibold text-foreground">
            {screening.project}
          </h1>
        </nav>
        <span className="text-xs text-muted-foreground">
          {assessed} of {total} criteria reviewed
        </span>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-8 pb-8">
        <div className="flex flex-col gap-8">
          {data.categories.map((category) => (
            <section key={category.id} className="flex flex-col gap-2">
              <h2 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">{category.name}</h2>
              {/* One table per category: rows share borders instead of being separate cards. */}
              <div className="divide-y divide-border overflow-hidden rounded-xl border border-border bg-card">
                <div className={cn(ROW, "text-[11px] font-medium text-muted-foreground max-md:hidden")}>
                  <span className="px-4 py-2">Criterion</span>
                  <span className="flex items-center gap-1 border-l border-border px-3 py-2">
                    <IconSparkles className="size-3" />
                    From the material
                  </span>
                  <span className="border-l border-border px-3 py-2">Score</span>
                  <span className="border-l border-border px-3 py-2">Assessment</span>
                </div>
                {category.fields.map((field) => (
                  <CriterionRow
                    key={field.id}
                    screeningId={screeningId}
                    field={field}
                    result={screening.results[field.id]}
                    review={reviews[field.id]}
                    onOpenSource={(source) =>
                      setViewer({ documentName: source.documentName, focus: { page: source.page ?? 1, quote: source.quote } })
                    }
                    onChange={(review) =>
                      setReviews((prev) => {
                        const next = { ...prev }
                        if (review) next[field.id] = { ...review, reviewer: currentUser }
                        else delete next[field.id]
                        return next
                      })
                    }
                  />
                ))}
              </div>
            </section>
          ))}
        </div>
      </div>

      {viewer && (
        <DocumentViewer
          key={`${viewer.documentName}:${viewer.focus?.page ?? ""}:${viewer.focus?.quote ?? ""}`}
          documents={documents}
          documentName={viewer.documentName}
          focus={viewer.focus}
          citations={fields.flatMap((field) =>
            (screening.results[field.id]?.sources ?? []).map((source) => ({ fieldId: field.id, fieldName: field.name, source })),
          )}
          fields={fields}
          onSelectDocument={(documentName) => setViewer({ documentName })}
          // Citing evidence lives in the Compare grid's review panel; here the viewer is for reading.
          onCite={() => toast.message("Add evidence from the Compare grid's review panel")}
          onClose={() => setViewer(null)}
        />
      )}
    </div>
  )
}

/**
 * One score per criterion: the reviewer's once they've set it, otherwise the AI's. The
 * assessment text is the reviewer's own (the AI's text is in "From the material").
 */
function currentOf(review: CellReview | undefined, result: FieldResult | undefined): { choice: Choice; text: string } {
  if (review) {
    return { choice: review.status === "follow_up" ? "gap" : (String(review.score) as Choice), text: review.rationale }
  }
  if (result) return { choice: result.isGap ? "gap" : (String(result.score) as Choice), text: "" }
  return { choice: "", text: "" }
}

function CriterionRow({
  screeningId,
  field,
  result,
  review,
  onOpenSource,
  onChange,
}: {
  screeningId: string
  field: TemplateField
  result: FieldResult | undefined
  review: CellReview | undefined
  onOpenSource: (source: SourceRef) => void
  onChange: (review: CellReview | null) => void
}) {
  const router = useRouter()
  const current = currentOf(review, result)
  const [choice, setChoice] = useState<Choice>(current.choice)
  const [text, setText] = useState(current.text)
  const [needsText, setNeedsText] = useState(false)

  const aiScore = result && !result.isGap ? result.score : undefined

  async function save(nextChoice: Choice, nextText: string) {
    const rationale = nextText.trim()
    const ids = { screeningId, fieldId: field.id }

    if (nextChoice === "") {
      setNeedsText(false)
      if (!review) return
      // Clearing the review brings back the AI's score.
      setChoice(currentOf(undefined, result).choice)
      setText("")
      onChange(null)
      const res = await reopenFieldReview(ids)
      if (!res.ok) fail(res.error)
      return
    }

    const score: Score = nextChoice === "gap" ? (aiScore ?? 0) : (Number(nextChoice) as Score)
    const agrees = nextChoice !== "gap" && score === aiScore
    const status: CellReview["status"] =
      nextChoice === "gap" ? "follow_up" : agrees ? "accepted" : result ? "overridden" : "manual"

    // Agreeing with the AI needs no explanation; everything else does.
    if (!agrees && !rationale) {
      setNeedsText(true)
      return
    }
    setNeedsText(false)
    if (review && review.status === status && review.score === score && review.rationale === rationale) return

    onChange({ status, score, rationale, reviewer: "", reviewedAt: "" })
    const res = await saveFieldReview({ ...ids, status, score, aiScore: aiScore ?? null, rationale })
    if (!res.ok) fail(res.error)
  }

  function fail(error?: string) {
    toast.error("Couldn't save", { description: error })
    router.refresh()
  }

  const description = field.reviewQuestion && field.reviewQuestion !== field.name ? field.reviewQuestion : undefined
  const sources = result?.sources ?? []

  return (
    <div className={cn(ROW, "transition-colors focus-within:bg-muted/30")}>
      <div className="flex flex-col gap-0.5 px-4 py-3">
        <span className="text-sm font-semibold text-foreground">{field.name}</span>
        {description && <span className="text-xs leading-relaxed text-muted-foreground">{description}</span>}
      </div>

      {/* What the material says about the criterion, to read before assessing. No score: the
          developer forms their own view. (Prototype: shows the AI's finding until a briefing exists.) */}
      <div className="flex flex-col gap-2 border-border bg-muted/30 px-3 py-3 md:border-l">
        {result?.extractedContent ? (
          <p className="text-sm leading-relaxed whitespace-pre-line text-foreground/85">{result.extractedContent}</p>
        ) : (
          <p className="text-sm text-muted-foreground">{result ? "The material doesn't cover this." : "Not summarised yet."}</p>
        )}
        {sources.length > 0 && (
          <div className="flex flex-wrap gap-x-3 gap-y-1">
            {sources.map((source, i) => (
              <button
                key={i}
                type="button"
                onClick={() => onOpenSource(source)}
                title={source.quote}
                className="max-w-full truncate text-left text-[11px] font-medium text-primary hover:underline"
              >
                {source.documentName}
                {source.page ? `, p. ${source.page}` : ""}
              </button>
            ))}
          </div>
        )}
      </div>

      <Select
        items={OPTIONS}
        value={choice}
        onValueChange={(value: Choice | null) => {
          const next = value ?? ""
          setChoice(next)
          void save(next, text)
        }}
      >
        <SelectTrigger
          aria-label={`Score for ${field.name}`}
          className={cn(
            "h-auto! min-h-12 w-full items-start justify-between rounded-none py-3.5 border-0 border-border px-3 font-medium focus-visible:ring-inset md:border-l",
            choice ? TONE[choice] : "bg-transparent text-muted-foreground hover:bg-muted/50 dark:bg-transparent",
          )}
        >
          <SelectValue placeholder="Score" />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            {OPTIONS.map((o) => (
              <SelectItem key={o.value || "none"} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>

      <div className="flex flex-col border-border md:border-l">
        <Textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          onBlur={() => {
            if (choice !== "" && text !== current.text) void save(choice, text)
            else if (needsText && text.trim()) void save(choice, text)
          }}
          placeholder={choice === "gap" ? "What's missing from the material?" : "Assessment"}
          aria-label={`Assessment of ${field.name}`}
          aria-invalid={needsText || undefined}
          className="min-h-12 flex-1 resize-none rounded-none border-0 bg-transparent px-3 py-3 text-sm placeholder:text-muted-foreground/70 focus-visible:ring-0 aria-invalid:ring-0 dark:bg-transparent"
        />
        {needsText && <span className="px-3 pb-2 text-xs text-destructive">Write why to save this score.</span>}
      </div>
    </div>
  )
}
