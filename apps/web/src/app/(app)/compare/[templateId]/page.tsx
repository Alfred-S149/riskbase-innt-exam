import type { Metadata } from "next"
import { notFound } from "next/navigation"
import { ComparisonGrid } from "@/features/compare"
import { loadCompareData } from "@/features/compare/queries"

export const metadata: Metadata = {
  title: "Compare · Riskbase",
}

export default async function CompareTemplatePage({ params }: { params: Promise<{ templateId: string }> }) {
  const { templateId } = await params
  const compare = await loadCompareData(templateId)
  if (!compare) notFound()

  return <ComparisonGrid key={compare.data.id} {...compare} />
}
