import { progressOf, sourcesOf } from "@/features/compare/assessment"
import {
  finalScore,
  formatScore,
  isDealbreaker,
  scopeScore,
  type CellFacts,
  type CellReview,
  type ProspectAssessment,
  type Recommendation,
  type SourceRef,
  type TemplateCategory,
  type TemplateField,
  type TemplateScreening,
} from "@/features/screenings"
import type { FactValue } from "@/features/templates/key-facts"

/**
 * Builds the standard Markdown report for a project from its screenings. No AI: every
 * number, finding and quote comes from the screening data, and every source is numbered so
 * the team can trace it. The team edits the result afterwards.
 */

export type ReportLanguage = "da" | "en"

export interface ReportScreening {
  templateName: string
  screening: TemplateScreening
  categories: TemplateCategory[]
  /** fieldId → review */
  reviews: Record<string, CellReview>
  /** fieldId → sources a reviewer added */
  addedSources: Record<string, SourceRef[]>
  facts: CellFacts
  assessment?: ProspectAssessment
}

export interface ReportInput {
  projectName: string
  language: ReportLanguage
  generatedAt: string
  documents: { name: string; pages?: number; description?: string }[]
  screenings: ReportScreening[]
}

// ─── Labels ──────────────────────────────────────────────────────────────────

const LABELS = {
  da: {
    title: "Due diligence-rapport",
    generated: "Udarbejdet",
    draft: "Udkast",
    summary: "Resumé",
    screening: "Screening",
    score: "Score",
    reviewed: "Reviewet",
    dealbreakers: "Dealbreakers",
    openItems: "Åbne punkter",
    recommendation: "Anbefaling",
    conclusion: "Konklusion",
    noScreenings: "Projektet har endnu ingen screeninger.",
    noDealbreakers: "Ingen dealbreakers.",
    noOpenItems: "Ingen åbne punkter.",
    notYetAssessed: "Endnu ikke vurderet",
    notScreenedShort: "Ikke screenet",
    notScreened: "Ikke screenet endnu. Ingen kriterier er vurderet af AI eller teamet.",
    weight: "vægt",
    criterion: "Kriterie",
    finding: "Fund",
    status: "Status",
    keyFacts: "Nøgletal",
    sources: "Kilder",
    dataRoom: "Datarum",
    noDocuments: "Ingen dokumenter i datarummet.",
    pages: "sider",
    page: "s.",
    verified: "verificeret i PDF",
    unverified: "ikke verificeret (scannet side)",
    addedBy: "tilføjet af",
    notAssessed: "Ikke vurderet",
    notStated: "Ikke oplyst i materialet.",
    aiProposal: "AI-forslag",
    accepted: "Accepteret",
    overridden: "Justeret",
    manual: "Manuel vurdering",
    followUp: "Afventer information",
    by: "af",
    recommendations: { go: "Go", hold: "Hold", no_go: "No go" },
    finalAssessment: "endelig",
    draftAssessment: "udkast",
  },
  en: {
    title: "Due diligence report",
    generated: "Prepared",
    draft: "Draft",
    summary: "Summary",
    screening: "Screening",
    score: "Score",
    reviewed: "Reviewed",
    dealbreakers: "Dealbreakers",
    openItems: "Open items",
    recommendation: "Recommendation",
    conclusion: "Conclusion",
    noScreenings: "The project has no screenings yet.",
    noDealbreakers: "No dealbreakers.",
    noOpenItems: "No open items.",
    notYetAssessed: "Not assessed yet",
    notScreenedShort: "Not screened",
    notScreened: "Not screened yet. No criteria have been assessed by the AI or the team.",
    weight: "weight",
    criterion: "Criterion",
    finding: "Finding",
    status: "Status",
    keyFacts: "Key facts",
    sources: "Sources",
    dataRoom: "Data room",
    noDocuments: "No documents in the data room.",
    pages: "pages",
    page: "p.",
    verified: "verified in PDF",
    unverified: "not verified (scanned page)",
    addedBy: "added by",
    notAssessed: "Not assessed",
    notStated: "Not stated in the material.",
    aiProposal: "AI proposal",
    accepted: "Accepted",
    overridden: "Adjusted",
    manual: "Manual assessment",
    followUp: "Awaiting information",
    by: "by",
    recommendations: { go: "Go", hold: "Hold", no_go: "No go" },
    finalAssessment: "final",
    draftAssessment: "draft",
  },
} satisfies Record<ReportLanguage, Record<string, unknown>>

type Labels = (typeof LABELS)[ReportLanguage]

// ─── Report ──────────────────────────────────────────────────────────────────

export function reportTitle(projectName: string, language: ReportLanguage): string {
  return `${LABELS[language].title}: ${projectName}`
}

export function buildProjectReport(input: ReportInput): string {
  const t = LABELS[input.language]
  const sources = new SourceList(t)

  const sections = [
    `# ${reportTitle(input.projectName, input.language)}`,
    `${t.generated} ${input.generatedAt} · ${t.draft}`,
    summarySection(input, t),
    ...input.screenings.flatMap((s) => screeningSections(s, t, sources, input.screenings.length > 1)),
    sources.section(),
    dataRoomSection(input, t),
  ]
  return sections.filter(Boolean).join("\n\n") + "\n"
}

function summarySection(input: ReportInput, t: Labels): string {
  if (input.screenings.length === 0) return `## ${t.summary}\n\n${t.noScreenings}`

  const rows = input.screenings.map((s) => {
    if (!hasAnyAssessment(s)) return [s.templateName, "–", "–", "–", "–", t.notScreenedShort]
    const fields = allFields(s)
    const progress = progressOf(s.screening, fields, s.reviews)
    const score = scopeScore(s.screening, fields, s.reviews)
    const recommendation = s.assessment?.recommendation
    return [
      s.templateName,
      score === null ? "–" : score.toFixed(2),
      `${progress.reviewed}/${progress.total}`,
      String(dealbreakers(s).length),
      String(openItems(s).length),
      recommendation ? recommendationLabel(recommendation, s.assessment!, t) : "–",
    ]
  })
  const table = markdownTable([t.screening, t.score, t.reviewed, t.dealbreakers, t.openItems, t.recommendation], rows)

  const conclusions = input.screenings
    .filter((s) => s.assessment?.conclusion.trim())
    .map((s) => quoteBlock(`**${t.conclusion}${input.screenings.length > 1 ? ` (${s.templateName})` : ""}:** ${s.assessment!.conclusion.trim()}`))

  return [`## ${t.summary}`, table, ...conclusions].join("\n\n")
}

function screeningSections(s: ReportScreening, t: Labels, sources: SourceList, showTemplate: boolean): string[] {
  const suffix = showTemplate ? ` (${s.templateName})` : ""
  if (!hasAnyAssessment(s)) return [`## ${s.templateName}\n\n${t.notScreened}`]

  const breakers = dealbreakers(s)
  const breakerList = breakers.length
    ? breakers.map((f) => `- **${f.name}** (${formatScore(-2)}): ${findingText(s, f, t)}${sources.cite(sourcesFor(s, f))}`).join("\n")
    : t.noDealbreakers

  // Gaps and follow-ups get a line each; criteria nobody has looked at are listed together.
  const open = openItems(s)
  const gaps = open.filter((f) => s.screening.results[f.id] || s.reviews[f.id])
  const unassessed = open.filter((f) => !s.screening.results[f.id] && !s.reviews[f.id])
  const openLines = [
    ...gaps.map((f) => `- **${f.name}:** ${gapText(s, f, t)}`),
    ...(unassessed.length ? [`- **${t.notYetAssessed} (${unassessed.length}):** ${unassessed.map((f) => f.name).join(", ")}`] : []),
  ]
  const openList = openLines.length ? openLines.join("\n") : t.noOpenItems

  return [
    `## ${t.dealbreakers}${suffix}\n\n${breakerList}`,
    `## ${t.openItems}${suffix}\n\n${openList}`,
    ...s.categories.filter((c) => c.fields.length).map((c) => categorySection(s, c, t, sources)),
  ]
}

function categorySection(s: ReportScreening, category: TemplateCategory, t: Labels, sources: SourceList): string {
  const score = scopeScore(s.screening, category.fields, s.reviews)
  const meta = [
    category.weight !== undefined ? `${t.weight} ${category.weight.toFixed(2)}` : null,
    `${t.score.toLowerCase()} ${score === null ? "–" : score.toFixed(2)}`,
  ].filter(Boolean)

  const rows = category.fields.map((f) => {
    const score = finalScore(s.screening.results[f.id], s.reviews[f.id])
    const finding = isOpen(s, f) ? gapText(s, f, t) : findingText(s, f, t)
    return [f.name, score === null ? "–" : formatScore(score), finding + sources.cite(sourcesFor(s, f)), statusText(s.reviews[f.id], t)]
  })

  const facts = category.fields
    .map((f) => ({ field: f, values: factLines(s.facts[f.id]) }))
    .filter((x) => x.values.length)
    .map((x) => `- **${x.field.name}:** ${x.values.join("; ")}`)

  return [
    `## ${category.name} (${meta.join(" · ")})`,
    markdownTable([t.criterion, t.score, t.finding, t.status], rows),
    facts.length ? `**${t.keyFacts}**\n\n${facts.join("\n")}` : "",
  ]
    .filter(Boolean)
    .join("\n\n")
}

function dataRoomSection(input: ReportInput, t: Labels): string {
  if (!input.documents.length) return `## ${t.dataRoom}\n\n${t.noDocuments}`
  const list = input.documents.map((d) => {
    const pages = d.pages ? ` (${d.pages} ${t.pages})` : ""
    const note = d.description ? `: ${d.description}` : ""
    return `- ${d.name}${pages}${note}`
  })
  return `## ${t.dataRoom}\n\n${list.join("\n")}`
}

// ─── Criteria ────────────────────────────────────────────────────────────────

function hasAnyAssessment(s: ReportScreening): boolean {
  return Object.keys(s.screening.results).length > 0 || Object.keys(s.reviews).length > 0
}

function allFields(s: ReportScreening): TemplateField[] {
  return s.categories.flatMap((c) => c.fields)
}

function dealbreakers(s: ReportScreening): TemplateField[] {
  return allFields(s).filter((f) => isDealbreaker(f, s.screening.results[f.id], s.reviews[f.id]))
}

/** Unreviewed gaps, criteria awaiting information, and criteria nobody has assessed. */
function isOpen(s: ReportScreening, field: TemplateField): boolean {
  const review = s.reviews[field.id]
  if (review) return review.status === "follow_up"
  const result = s.screening.results[field.id]
  return !result || result.isGap
}

function openItems(s: ReportScreening): TemplateField[] {
  return allFields(s).filter((f) => isOpen(s, f))
}

function findingText(s: ReportScreening, field: TemplateField, t: Labels): string {
  const review = s.reviews[field.id]
  const text = review?.rationale.trim() || s.screening.results[field.id]?.extractedContent.trim()
  return cell(text || t.notAssessed)
}

function gapText(s: ReportScreening, field: TemplateField, t: Labels): string {
  const review = s.reviews[field.id]
  if (review?.status === "follow_up" && review.rationale.trim()) return cell(review.rationale)
  const result = s.screening.results[field.id]
  return cell(result?.extractedContent.trim() || (result ? t.notStated : t.notAssessed))
}

function statusText(review: CellReview | undefined, t: Labels): string {
  if (!review) return t.aiProposal
  const label = { accepted: t.accepted, overridden: t.overridden, manual: t.manual, follow_up: t.followUp }[review.status]
  return cell(`${label} · ${review.reviewer}`)
}

function recommendationLabel(value: Recommendation, assessment: ProspectAssessment, t: Labels): string {
  const state = assessment.status === "final" ? t.finalAssessment : t.draftAssessment
  return `${t.recommendations[value]} (${state})`
}

function sourcesFor(s: ReportScreening, field: TemplateField): SourceRef[] {
  return sourcesOf(s.screening, field.id, s.addedSources)
}

/** Key facts as "key: value", the reviewer's value winning over the AI's. */
function factLines(facts: Record<string, { ai?: FactValue; reviewer?: { value: FactValue } }> | undefined): string[] {
  return Object.entries(facts ?? {})
    .map(([key, entry]) => [key, entry.reviewer?.value ?? entry.ai] as const)
    .filter(([, value]) => value !== undefined && value !== null)
    .map(([key, value]) => `${key}: ${formatFact(value!)}`)
}

function formatFact(value: FactValue): string {
  if (Array.isArray(value)) return value.map(formatFact).join(", ")
  if (typeof value === "object") return JSON.stringify(value)
  if (typeof value === "boolean") return value ? "✓" : "✗"
  return cell(String(value))
}

// ─── Sources ─────────────────────────────────────────────────────────────────

/** Numbers each distinct source once and collects them for the source list at the end. */
class SourceList {
  private entries: string[] = []
  private index = new Map<string, number>()

  constructor(private t: Labels) {}

  cite(sources: SourceRef[]): string {
    const refs = sources.map((s) => this.add(s))
    return refs.length ? ` ${[...new Set(refs)].map((n) => `[${n}]`).join("")}` : ""
  }

  section(): string {
    if (!this.entries.length) return ""
    return `## ${this.t.sources}\n\n${this.entries.map((e, i) => `${i + 1}. ${e}`).join("\n")}`
  }

  private add(source: SourceRef): number {
    const key = `${source.documentName}|${source.page ?? ""}|${source.quote}`
    const existing = this.index.get(key)
    if (existing) return existing

    const location = source.page ? `${source.documentName}, ${this.t.page} ${source.page}` : source.documentName
    const quote = source.quote ? `: "${oneLine(source.quote)}"` : ""
    const marks = [
      source.verified === true ? `✓ ${this.t.verified}` : null,
      source.verified === null ? `⚠ ${this.t.unverified}` : null,
      source.addedBy ? `${this.t.addedBy} ${source.addedBy}` : null,
    ].filter(Boolean)
    this.entries.push(`${location}${quote}${marks.length ? ` (${marks.join(", ")})` : ""}`)
    this.index.set(key, this.entries.length)
    return this.entries.length
  }
}

// ─── Markdown helpers ────────────────────────────────────────────────────────

function markdownTable(header: string[], rows: string[][]): string {
  const line = (cells: string[]) => `| ${cells.join(" | ")} |`
  return [line(header), line(header.map(() => "---")), ...rows.map(line)].join("\n")
}

/** Text that's safe inside a table cell: one line, pipes escaped. */
function cell(text: string): string {
  return oneLine(text).replace(/\|/g, "\\|")
}

function oneLine(text: string): string {
  return text.replace(/\s+/g, " ").trim()
}

function quoteBlock(text: string): string {
  return text
    .split("\n")
    .map((line) => `> ${line}`)
    .join("\n")
}
