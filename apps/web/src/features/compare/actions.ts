"use server"

import { revalidatePath } from "next/cache"
import type { Database } from "@riskbase/db-types"
import type { FactValue } from "@/features/templates/key-facts"
import { createProject } from "@/features/projects/actions"
import { createClient } from "@/lib/supabase/server"

type Enums = Database["public"]["Enums"]
type Result<T = undefined> = { ok: true; value?: T } | { ok: false; error: string }

const fail = (error: { message: string } | null | undefined): Result<never> => ({
  ok: false,
  error: error?.message ?? "Something went wrong",
})

export async function saveFieldReview(input: {
  screeningId: string
  fieldId: string
  status: Enums["review_status"]
  score: number
  aiScore: number | null
  rationale: string
}): Promise<Result> {
  const supabase = await createClient()
  const { error } = await supabase.from("field_reviews").upsert({
    screening_id: Number(input.screeningId),
    schema_field_id: Number(input.fieldId),
    status: input.status,
    score: input.score,
    ai_score: input.aiScore,
    rationale: input.rationale,
  })
  if (error) return fail(error)
  revalidatePath("/compare")
  return { ok: true }
}

export async function reopenFieldReview(input: { screeningId: string; fieldId: string }): Promise<Result> {
  const supabase = await createClient()
  const { error } = await supabase
    .from("field_reviews")
    .delete()
    .eq("screening_id", Number(input.screeningId))
    .eq("schema_field_id", Number(input.fieldId))
  if (error) return fail(error)
  revalidatePath("/compare")
  return { ok: true }
}

export async function addEvidence(input: {
  screeningId: string
  fieldId: string
  documentId: string
  page: number
  quote: string
}): Promise<Result> {
  const supabase = await createClient()
  const { error } = await supabase.from("evidence").insert({
    screening_id: Number(input.screeningId),
    schema_field_id: Number(input.fieldId),
    document_id: Number(input.documentId),
    page: input.page,
    quote: input.quote,
  })
  if (error) return fail(error)
  revalidatePath("/compare")
  return { ok: true }
}

export async function saveAssessment(input: {
  screeningId: string
  conclusion: string
  recommendation: Enums["recommendation"] | null
  status: Enums["assessment_status"]
}): Promise<Result> {
  const supabase = await createClient()
  const { error } = await supabase.from("screening_assessments").upsert({
    screening_id: Number(input.screeningId),
    conclusion: input.conclusion,
    recommendation: input.recommendation,
    status: input.status,
  })
  // The database enforces the finalisation rules; pass its explanation through.
  if (error) return fail(error)
  revalidatePath("/compare")
  return { ok: true }
}

/** Sets the reviewer's value for a key fact; null clears it so the AI's value shows again. */
export async function setFactValue(input: {
  screeningId: string
  fieldId: string
  key: string
  value: FactValue | null
}): Promise<Result> {
  const supabase = await createClient()
  const match = {
    screening_id: Number(input.screeningId),
    schema_field_id: Number(input.fieldId),
    property_key: input.key,
    source: "reviewer" as const,
  }
  const { error } =
    input.value === null
      ? await supabase.from("fact_values").delete().match(match)
      : await supabase.from("fact_values").upsert({ ...match, value: input.value })
  // The database checks the value against the criterion's schema.
  if (error) return fail(error)
  revalidatePath("/compare")
  return { ok: true }
}

/**
 * Adds a project to a template's comparison by creating an (empty) screening.
 * AI extraction is triggered separately once that pipeline exists; until then
 * every criterion is open for manual assessment.
 */
export async function addProjectToComparison(input: { templateId: string; projectId: string }): Promise<Result> {
  const supabase = await createClient()
  const templateId = Number(input.templateId)

  const { data: existing, error: lookupError } = await supabase
    .from("screenings")
    .select("id")
    .eq("project_id", input.projectId)
    .eq("schema_template_id", templateId)
    .limit(1)
  if (lookupError) return fail(lookupError)
  if (existing.length > 0) return { ok: false, error: "This project is already in the comparison" }

  const { data: claims } = await supabase.auth.getClaims()
  const { error } = await supabase.from("screenings").insert({
    project_id: input.projectId,
    schema_template_id: templateId,
    status: "draft",
    created_by: claims?.claims.sub ?? null,
  })
  if (error) return fail(error)
  revalidatePath("/compare")
  revalidatePath(`/projects/${input.projectId}`)
  return { ok: true }
}

/** Creates a new project and adds it to the template's comparison in one go. */
export async function createProjectInComparison(input: { templateId: string; name: string }): Promise<Result> {
  const created = await createProject(input.name)
  if (!created.ok) return created
  return addProjectToComparison({ templateId: input.templateId, projectId: created.value!.id })
}

/**
 * Starts an AI screening run in the Riskbase API (api/). The user's own access token is
 * forwarded, so the API checks their rights before doing anything.
 */
export async function runScreening(screeningId: string): Promise<Result> {
  const apiUrl = process.env.RISKBASE_API_URL
  if (!apiUrl) return { ok: false, error: "The AI service isn't configured (RISKBASE_API_URL)" }

  const supabase = await createClient()
  const {
    data: { session },
  } = await supabase.auth.getSession()
  if (!session) return { ok: false, error: "You're signed out" }

  let res: Response
  try {
    res = await fetch(`${apiUrl.replace(/\/$/, "")}/v1/screenings/${encodeURIComponent(screeningId)}/runs`, {
      method: "POST",
      headers: { Authorization: `Bearer ${session.access_token}` },
      cache: "no-store",
    })
  } catch {
    return { ok: false, error: "Couldn't reach the AI service" }
  }
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { detail?: string } | null
    return { ok: false, error: body?.detail ?? `AI service error (${res.status})` }
  }
  revalidatePath("/compare")
  return { ok: true }
}

/** Locks a criterion so AI re-runs skip it and keep its current result. */
export async function lockField(input: { screeningId: string; fieldId: string }): Promise<Result> {
  const supabase = await createClient()
  const { error } = await supabase
    .from("field_locks")
    .upsert(
      { screening_id: Number(input.screeningId), schema_field_id: Number(input.fieldId) },
      { onConflict: "screening_id,schema_field_id", ignoreDuplicates: true },
    )
  if (error) return fail(error)
  revalidatePath("/compare")
  return { ok: true }
}

export async function unlockField(input: { screeningId: string; fieldId: string }): Promise<Result> {
  const supabase = await createClient()
  const { error } = await supabase
    .from("field_locks")
    .delete()
    .eq("screening_id", Number(input.screeningId))
    .eq("schema_field_id", Number(input.fieldId))
  if (error) return fail(error)
  revalidatePath("/compare")
  return { ok: true }
}
