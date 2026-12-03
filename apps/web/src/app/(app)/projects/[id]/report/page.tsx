import type { Metadata } from "next"
import { notFound } from "next/navigation"
import { ReportEditor } from "@/features/reports/components/report-editor"
import { loadReportPage } from "@/features/reports/queries"

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const data = await loadReportPage((await params).id)
  return { title: data ? `Report · ${data.project.name} · Riskbase` : "Report · Riskbase" }
}

export default async function ProjectReportPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const data = await loadReportPage(id)
  if (!data) notFound()
  // Remount the editor whenever the saved report changes, so it starts from the saved text.
  return <ReportEditor key={data.report?.revision ?? "new"} data={data} />
}
