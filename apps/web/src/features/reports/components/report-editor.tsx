"use client"

import { useEffect, useState, useTransition, type ComponentProps } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import { toast } from "sonner"
import {
  IconChevronLeft,
  IconDownload,
  IconFileText,
  IconHistory,
  IconLock,
  IconLockOpen,
  IconRefresh,
} from "@tabler/icons-react"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { cn } from "@/lib/utils"
import { generateReport, restoreReportVersion, saveReport, setReportStatus } from "../actions"
import type { ReportPageData, ReportVersion } from "../queries"

type View = "edit" | "split" | "preview"
type Result = { ok: true } | { ok: false; error: string }

const SOURCE_LABEL: Record<ReportVersion["source"], string> = {
  generated: "Generated from screenings",
  edited: "Edited",
  restored: "Restored",
}

export function ReportEditor({ data }: { data: ReportPageData }) {
  const router = useRouter()
  const { project, report, versions } = data
  const [title, setTitle] = useState(report?.title ?? "")
  const [markdown, setMarkdown] = useState(report?.markdown ?? "")
  const [view, setView] = useState<View>("split")
  const [confirmRegenerate, setConfirmRegenerate] = useState(false)
  const [pending, startTransition] = useTransition()

  const isFinal = report?.status === "final"
  const dirty = !!report && (title !== report.title || markdown !== report.markdown)

  // Warn before leaving with unsaved edits.
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener("beforeunload", warn)
    return () => window.removeEventListener("beforeunload", warn)
  }, [dirty])

  // After a write the page reloads; the editor remounts with the saved text (see `key` on the page).
  function run(action: () => Promise<Result>, success: string) {
    startTransition(async () => {
      const result = await action()
      if (!result.ok) {
        toast.error("Couldn't update the report", { description: result.error })
        return
      }
      toast.success(success)
      router.refresh()
    })
  }

  function regenerate() {
    setConfirmRegenerate(false)
    run(() => generateReport(project.id), "Report updated from the screenings")
  }

  function download() {
    const blob = new Blob([markdown], { type: "text/markdown;charset=utf-8" })
    const url = URL.createObjectURL(blob)
    const link = Object.assign(document.createElement("a"), { href: url, download: `${slugify(title || project.name)}.md` })
    link.click()
    URL.revokeObjectURL(url)
  }

  if (!report) {
    return (
      <Page projectId={project.id} projectName={project.name}>
        <Empty className="flex-1 border border-dashed">
          <EmptyHeader>
            <EmptyMedia variant="icon">
              <IconFileText />
            </EmptyMedia>
            <EmptyTitle>No report yet</EmptyTitle>
            <EmptyDescription>
              {data.screeningCount > 0
                ? "Generate a standard report from the project's screenings: summary, dealbreakers, open items, findings per category with numbered sources. You can edit everything afterwards."
                : "The project has no screenings yet. You can still generate a report skeleton with the data room, and fill it in yourself."}
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <Button disabled={pending} onClick={() => run(() => generateReport(project.id), "Report generated")}>
              {pending ? <Spinner data-icon="inline-start" /> : <IconFileText data-icon="inline-start" />}
              Generate report
            </Button>
          </EmptyContent>
        </Empty>
      </Page>
    )
  }

  return (
    <Page projectId={project.id} projectName={project.name}>
      {/* Title and status */}
      <div className="flex flex-wrap items-center gap-3">
        <Input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          disabled={isFinal}
          aria-label="Report title"
          className="h-9 min-w-72 flex-1 text-base font-semibold"
        />
        {isFinal ? (
          <Badge variant="secondary" className="gap-1">
            <IconLock data-icon="inline-start" />
            Final
          </Badge>
        ) : (
          <Badge variant="outline">Draft</Badge>
        )}
        <span className="text-xs text-muted-foreground">
          {dirty ? "Unsaved changes" : `Saved · ${report.updatedBy}, ${report.updatedAt}`}
        </span>
      </div>

      {/* Actions */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <ToggleGroup
            variant="outline"
            size="sm"
            value={[view]}
            onValueChange={(values: string[]) => values[0] && setView(values[0] as View)}
            aria-label="View"
          >
            <ToggleGroupItem value="edit">Edit</ToggleGroupItem>
            <ToggleGroupItem value="split">Split</ToggleGroupItem>
            <ToggleGroupItem value="preview">Preview</ToggleGroupItem>
          </ToggleGroup>

          <History versions={versions} disabled={isFinal || pending} onRestore={(id) => run(() => restoreReportVersion(project.id, id), "Version restored")} />

          <Button
            variant="outline"
            size="sm"
            disabled={isFinal || pending}
            onClick={() => setConfirmRegenerate(true)}
            title="Rebuild the report from the current screening data"
          >
            <IconRefresh data-icon="inline-start" />
            Update from data
          </Button>
          <Button variant="outline" size="sm" onClick={download}>
            <IconDownload data-icon="inline-start" />
            .md
          </Button>
          {isFinal ? (
            <Button variant="outline" size="sm" disabled={pending} onClick={() => run(() => setReportStatus(project.id, "draft"), "Report reopened")}>
              <IconLockOpen data-icon="inline-start" />
              Reopen
            </Button>
          ) : (
            <>
              <Button
                variant="outline"
                size="sm"
                disabled={pending || dirty}
                title={dirty ? "Save your changes first" : "Lock the report as final"}
                onClick={() => run(() => setReportStatus(project.id, "final"), "Report marked as final")}
              >
                <IconLock data-icon="inline-start" />
                Mark final
              </Button>
              <Button size="sm" disabled={!dirty || pending} onClick={() => run(() => saveReport(project.id, title, markdown), "Report saved")}>
                {pending && <Spinner data-icon="inline-start" />}
                Save
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Editor + preview */}
      <div className={cn("grid min-h-0 flex-1 gap-4", view === "split" && "lg:grid-cols-2")}>
        {view !== "preview" && (
          <textarea
            value={markdown}
            onChange={(e) => setMarkdown(e.target.value)}
            readOnly={isFinal}
            spellCheck
            aria-label="Report Markdown"
            className="min-h-[60vh] resize-none rounded-xl border border-border bg-card p-5 font-mono text-[13px] leading-relaxed text-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
          />
        )}
        {view !== "edit" && (
          <article className="min-h-[60vh] overflow-y-auto rounded-xl border border-border bg-card px-8 py-6">
            <MarkdownPreview markdown={markdown} />
          </article>
        )}
      </div>

      <AlertDialog open={confirmRegenerate} onOpenChange={setConfirmRegenerate}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Update the report from the screenings?</AlertDialogTitle>
            <AlertDialogDescription>
              The text is rebuilt from the current screening data and replaces what&apos;s in the editor
              {dirty ? ", including your unsaved changes" : ""}. The current saved version stays in the history, so
              you can restore it.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={regenerate}>Update report</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </Page>
  )
}

function Page({ projectId, projectName, children }: { projectId: string; projectName: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-5 p-8">
      <div className="flex flex-col gap-1">
        <Link
          href={`/projects/${projectId}`}
          className="flex w-fit items-center gap-1 text-sm text-muted-foreground transition-colors hover:text-foreground"
        >
          <IconChevronLeft className="size-3.5" />
          {projectName}
        </Link>
        <h1 className="text-2xl font-semibold text-foreground">Report</h1>
      </div>
      {children}
    </div>
  )
}

function History({
  versions,
  disabled,
  onRestore,
}: {
  versions: ReportVersion[]
  disabled: boolean
  onRestore: (id: string) => void
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger render={<Button variant="outline" size="sm" disabled={disabled || versions.length < 2} />}>
        <IconHistory data-icon="inline-start" />
        History
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-72">
        <DropdownMenuGroup>
          <DropdownMenuLabel>Restore an earlier version</DropdownMenuLabel>
          {versions.slice(1).map((v) => (
            <DropdownMenuItem key={v.id} onClick={() => onRestore(v.id)} className="flex-col items-start gap-0">
              <span className="text-sm">{SOURCE_LABEL[v.source]}</span>
              <span className="text-xs text-muted-foreground">
                {v.author} · {v.createdAt}
              </span>
            </DropdownMenuItem>
          ))}
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

/** The rendered report, styled with the app's tokens. */
function MarkdownPreview({ markdown }: { markdown: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        h1: (props) => <h1 className="mb-1 text-2xl font-semibold text-foreground" {...props} />,
        h2: (props) => <h2 className="mt-8 mb-3 border-b border-border pb-1.5 text-lg font-semibold text-foreground" {...props} />,
        h3: (props) => <h3 className="mt-6 mb-2 text-base font-semibold text-foreground" {...props} />,
        p: (props) => <p className="my-3 text-sm leading-relaxed text-foreground" {...props} />,
        ul: (props) => <ul className="my-3 list-disc space-y-1 pl-5 text-sm" {...props} />,
        ol: (props) => <ol className="my-3 list-decimal space-y-1 pl-5 text-sm" {...props} />,
        li: (props) => <li className="leading-relaxed" {...props} />,
        blockquote: (props) => (
          <blockquote className="my-4 border-l-2 border-primary/50 bg-muted/40 py-1 pl-4 text-sm [&_p]:my-1.5" {...props} />
        ),
        table: (props) => (
          <div className="my-4 overflow-x-auto rounded-lg border border-border">
            <table className="w-full border-collapse text-left text-sm" {...props} />
          </div>
        ),
        thead: (props) => <thead className="bg-muted/50" {...props} />,
        th: (props) => <th className="border-b border-border px-3 py-2 text-xs font-medium text-muted-foreground" {...props} />,
        td: (props: ComponentProps<"td">) => <td className="border-b border-border px-3 py-2 align-top" {...props} />,
        a: (props) => <a className="text-primary underline underline-offset-2" {...props} />,
        code: (props) => <code className="rounded bg-muted px-1 py-0.5 font-mono text-[12px]" {...props} />,
        hr: () => <hr className="my-6 border-border" />,
      }}
    >
      {markdown}
    </ReactMarkdown>
  )
}

function slugify(text: string): string {
  return (
    text
      .toLowerCase()
      .replace(/[æ]/g, "ae")
      .replace(/[ø]/g, "oe")
      .replace(/[å]/g, "aa")
      .normalize("NFKD")
      .replace(/[^\w\s-]/g, "")
      .trim()
      .replace(/[\s-]+/g, "-") || "report"
  )
}
