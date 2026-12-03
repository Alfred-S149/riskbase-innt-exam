import { createClient } from "@/lib/supabase/server"

/** One row on the Compare landing page: a template and how far its screenings have come. */
export interface CompareTemplateSummary {
  id: string
  name: string
  description: string
  projects: number
  /** Project × criterion assessments, as counted in the grid (empty cells included). */
  total: number
  reviewed: number
  /** Unreviewed gaps plus reviews marked for follow-up. */
  open: number
  dealbreakers: number
  /** Formatted on the server, e.g. "10 Nov 2026". */
  lastActivity: string | null
}

const formatDay = (value: string | null) =>
  value ? new Date(value).toLocaleDateString("en-GB", { dateStyle: "medium", timeZone: "Europe/Copenhagen" }) : null

/**
 * Templates the user can compare on, with review progress. Read with the user's
 * rights (RLS). Counts follow the same rules as the grid (see progressOf / isDealbreaker).
 */
export async function listCompareTemplates(): Promise<CompareTemplateSummary[]> {
  const supabase = await createClient()

  const { data: templates, error } = await supabase
    .from("schema_templates")
    .select("id, name, description, screenings(id, project_id, created_at), schema_categories(schema_field(id, is_dealbreaker))")
    .order("name")
  if (error) throw error

  const screeningIds = templates.flatMap((t) => t.screenings.map((s) => s.id))
  const [resultsRes, reviewsRes] = screeningIds.length
    ? await Promise.all([
        supabase.from("screening_field_results").select("screening_id, schema_field_id, ai_score, is_gap").in("screening_id", screeningIds),
        supabase.from("field_reviews").select("screening_id, schema_field_id, score, status, reviewed_at").in("screening_id", screeningIds),
      ])
    : [{ data: [], error: null }, { data: [], error: null }]
  if (resultsRes.error) throw resultsRes.error
  if (reviewsRes.error) throw reviewsRes.error

  const key = (screeningId: number | null, fieldId: number | null) => `${screeningId}:${fieldId}`
  const reviews = new Map(reviewsRes.data!.map((r) => [key(r.screening_id, r.schema_field_id), r]))

  return templates.map((t) => {
    const ids = new Set(t.screenings.map((s) => s.id))
    const fields = t.schema_categories.flatMap((c) => c.schema_field)
    const fieldIds = new Set(fields.map((f) => f.id))
    const dealbreakerFields = new Set(fields.filter((f) => f.is_dealbreaker).map((f) => f.id))

    const total = t.screenings.length * fields.length
    let reviewed = 0
    let open = 0
    let dealbreakers = 0
    let lastActivity = t.screenings.reduce<string | null>((max, s) => (!max || s.created_at > max ? s.created_at : max), null)

    // Reviews also cover empty cells filled in manually, so count them on their own.
    for (const review of reviewsRes.data!) {
      if (!ids.has(review.screening_id) || !fieldIds.has(review.schema_field_id)) continue
      if (review.status !== "follow_up") reviewed++
      if (!lastActivity || review.reviewed_at > lastActivity) lastActivity = review.reviewed_at
    }

    const resultKeys = new Set<string>()
    for (const result of resultsRes.data!) {
      if (!ids.has(result.screening_id!) || !fieldIds.has(result.schema_field_id!)) continue
      resultKeys.add(key(result.screening_id, result.schema_field_id))
      const review = reviews.get(key(result.screening_id, result.schema_field_id))
      if (review ? review.status === "follow_up" : result.is_gap) open++
      const score = review ? review.score : result.is_gap ? null : Math.round(result.ai_score ?? 0)
      if (score === -2 && dealbreakerFields.has(result.schema_field_id!)) dealbreakers++
    }
    // Follow-ups and dealbreakers on manually filled cells (no AI result).
    for (const review of reviewsRes.data!) {
      if (!ids.has(review.screening_id) || !fieldIds.has(review.schema_field_id)) continue
      if (resultKeys.has(key(review.screening_id, review.schema_field_id))) continue
      if (review.status === "follow_up") open++
      if (review.score === -2 && dealbreakerFields.has(review.schema_field_id)) dealbreakers++
    }

    return {
      id: String(t.id),
      name: t.name ?? "Untitled template",
      description: t.description ?? "",
      projects: new Set(t.screenings.map((s) => s.project_id).filter(Boolean)).size,
      total,
      reviewed,
      open,
      dealbreakers,
      lastActivity: formatDay(lastActivity),
    }
  })
}
