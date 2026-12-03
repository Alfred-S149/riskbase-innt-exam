import { formatTimestamp, loadCompareData } from "@/features/compare/queries"
import { createClient } from "@/lib/supabase/server"
import type { ReportInput, ReportLanguage, ReportScreening } from "./generate"

export interface ReportVersion {
  id: string
  source: "generated" | "edited" | "restored"
  author: string
  createdAt: string
}

export interface ProjectReport {
  id: string
  title: string
  markdown: string
  status: "draft" | "final"
  /** Exact time of the last write: changes whenever the saved report does. */
  revision: string
  updatedBy: string
  updatedAt: string
  finalizedAt?: string
}

export interface ReportPageData {
  project: { id: string; name: string }
  report: ProjectReport | null
  versions: ReportVersion[]
  screeningCount: number
}

/** The report page: the project, its report (if any) and the report's version history. */
export async function loadReportPage(projectId: string): Promise<ReportPageData | null> {
  const supabase = await createClient()
  const [projectRes, reportRes, screeningsRes, profilesRes] = await Promise.all([
    supabase.from("projects").select("id, name").eq("id", projectId).maybeSingle(),
    supabase.from("project_reports").select("*").eq("project_id", projectId).maybeSingle(),
    supabase.from("screenings").select("id", { count: "exact", head: true }).eq("project_id", projectId),
    supabase.from("profiles").select("id, full_name, email"),
  ])
  for (const res of [projectRes, reportRes, screeningsRes, profilesRes]) if (res.error) throw res.error
  if (!projectRes.data) return null

  const nameOf = (userId: string | null) => {
    const p = profilesRes.data!.find((x) => x.id === userId)
    return p?.full_name || p?.email || "Unknown"
  }
  const report = reportRes.data
  const versions = report
    ? (
        await supabase
          .from("project_report_versions")
          .select("id, source, created_by, created_at")
          .eq("report_id", report.id)
          .order("created_at", { ascending: false })
          .limit(50)
      ).data ?? []
    : []

  return {
    project: { id: projectRes.data.id, name: projectRes.data.name ?? "Untitled project" },
    screeningCount: screeningsRes.count ?? 0,
    report: report && {
      id: String(report.id),
      title: report.title,
      markdown: report.markdown,
      status: report.status,
      revision: report.updated_at,
      updatedBy: nameOf(report.updated_by),
      updatedAt: formatTimestamp(report.updated_at),
      finalizedAt: report.finalized_at ? formatTimestamp(report.finalized_at) : undefined,
    },
    versions: versions.map((v) => ({
      id: String(v.id),
      source: v.source as ReportVersion["source"],
      author: nameOf(v.created_by),
      createdAt: formatTimestamp(v.created_at),
    })),
  }
}

/**
 * Everything the generator needs, read with the user's rights. Uses the same loader as
 * Compare, so scores, findings and sources in the report match what the team sees there.
 */
export async function loadReportInput(projectId: string): Promise<ReportInput | null> {
  const supabase = await createClient()
  const [projectRes, screeningsRes, documentsRes] = await Promise.all([
    supabase.from("projects").select("id, name").eq("id", projectId).maybeSingle(),
    supabase
      .from("screenings")
      .select("id, schema_template_id, template:schema_templates(output_language)")
      .eq("project_id", projectId)
      .order("created_at"),
    supabase.from("documents").select("file_name, page_count, description").eq("project_id", projectId).order("created_at"),
  ])
  for (const res of [projectRes, screeningsRes, documentsRes]) if (res.error) throw res.error
  if (!projectRes.data) return null

  const screeningRows = screeningsRes.data!.filter((s) => s.schema_template_id != null)
  const templateIds = [...new Set(screeningRows.map((s) => String(s.schema_template_id)))]
  const compareData = await Promise.all(templateIds.map((id) => loadCompareData(id)))

  const screenings: ReportScreening[] = []
  for (const row of screeningRows) {
    const data = compareData.find((d) => d?.data.id === String(row.schema_template_id))
    const screening = data?.data.screenings.find((s) => s.id === String(row.id))
    if (!data || !screening) continue
    screenings.push({
      templateName: data.data.name,
      screening,
      categories: data.data.categories,
      reviews: data.initialReviews[screening.id] ?? {},
      addedSources: data.initialAddedSources[screening.id] ?? {},
      facts: data.initialFacts[screening.id] ?? {},
      assessment: data.initialAssessments[screening.id],
    })
  }

  const language = (screeningRows[0]?.template?.output_language as ReportLanguage | undefined) ?? "da"
  return {
    projectName: projectRes.data.name ?? "Untitled project",
    language: language === "en" ? "en" : "da",
    generatedAt: new Date().toLocaleDateString(language === "en" ? "en-GB" : "da-DK", {
      dateStyle: "long",
      timeZone: "Europe/Copenhagen",
    }),
    documents: documentsRes.data!.map((d) => ({
      name: d.file_name,
      pages: d.page_count ?? undefined,
      description: d.description ?? undefined,
    })),
    screenings,
  }
}
