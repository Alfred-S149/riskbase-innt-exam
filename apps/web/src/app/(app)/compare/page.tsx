import type { Metadata } from "next"
import { redirect } from "next/navigation"
import { CompareTemplates } from "@/features/compare"
import { listCompareTemplates } from "@/features/compare/overview"

export const metadata: Metadata = {
  title: "Compare · Riskbase",
}

export default async function ComparePage({
  searchParams,
}: {
  searchParams: Promise<{ template?: string }>
}) {
  // Old links used /compare?template=<id>.
  const { template } = await searchParams
  if (template) redirect(`/compare/${encodeURIComponent(template)}`)

  const templates = await listCompareTemplates()
  return <CompareTemplates templates={templates} />
}
