"use server"

import { revalidatePath } from "next/cache"
import { createClient } from "@/lib/supabase/server"
import { buildProjectReport, reportTitle } from "./generate"
import { loadReportInput } from "./queries"

type Result = { ok: true } | { ok: false; error: string }
type Source = "generated" | "edited" | "restored"

const fail = (error: { message: string } | null | undefined): Result => ({
  ok: false,
  error: error?.message ?? "Something went wrong",
})

/**
 * Builds the standard report from the project's screenings. The first time it creates the
 * report; afterwards it replaces the text, and the previous text stays in the version history.
 */
export async function generateReport(projectId: string): Promise<Result> {
  const input = await loadReportInput(projectId)
  if (!input) return { ok: false, error: "Project not found" }
  return writeReport(projectId, reportTitle(input.projectName, input.language), buildProjectReport(input), "generated")
}

export async function saveReport(projectId: string, title: string, markdown: string): Promise<Result> {
  if (!title.trim()) return { ok: false, error: "Give the report a title" }
  return writeReport(projectId, title.trim(), markdown, "edited")
}

export async function restoreReportVersion(projectId: string, versionId: string): Promise<Result> {
  const supabase = await createClient()
  const { data, error } = await supabase
    .from("project_report_versions")
    .select("title, markdown")
    .eq("id", Number(versionId))
    .maybeSingle()
  if (error) return fail(error)
  if (!data) return { ok: false, error: "Version not found" }
  return writeReport(projectId, data.title, data.markdown, "restored")
}

export async function setReportStatus(projectId: string, status: "draft" | "final"): Promise<Result> {
  const supabase = await createClient()
  const { error } = await supabase.from("project_reports").update({ status }).eq("project_id", projectId)
  if (error) return fail(error)
  revalidatePath(`/projects/${projectId}/report`)
  return { ok: true }
}

/** Creates or updates the project's report and records the new text as a version. */
async function writeReport(projectId: string, title: string, markdown: string, source: Source): Promise<Result> {
  const supabase = await createClient()
  const { data: report, error } = await supabase
    .from("project_reports")
    .upsert({ project_id: projectId, title, markdown }, { onConflict: "project_id" })
    .select("id")
    .single()
  if (error) return fail(error)

  const { error: versionError } = await supabase
    .from("project_report_versions")
    .insert({ report_id: report.id, title, markdown, source })
  if (versionError) return fail(versionError)

  revalidatePath(`/projects/${projectId}/report`)
  return { ok: true }
}
