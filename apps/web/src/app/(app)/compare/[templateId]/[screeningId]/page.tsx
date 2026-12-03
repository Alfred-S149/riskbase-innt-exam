import type { Metadata } from "next"
import { notFound } from "next/navigation"
import { ScreeningDetail } from "@/features/compare"
import { loadCompareData } from "@/features/compare/queries"

export const metadata: Metadata = {
  title: "Screening · Riskbase",
}

export default async function ScreeningDetailPage({ params }: { params: Promise<{ templateId: string; screeningId: string }> }) {
  const { templateId, screeningId } = await params
  const compare = await loadCompareData(templateId)
  if (!compare || !compare.data.screenings.some((s) => s.id === screeningId)) notFound()

  return <ScreeningDetail key={screeningId} screeningId={screeningId} {...compare} />
}
