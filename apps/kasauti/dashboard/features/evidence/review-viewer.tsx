import { useEffect, useRef, useState } from "react"
import { VerdictBadge } from "@/dashboard/components/dashboard/evidence-ui"
import {
  ErrorPanel,
  LoadingPanel,
} from "@/dashboard/components/dashboard/load-state"
import { Button } from "@/dashboard-ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/dashboard-ui/card"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/dashboard-ui/tabs"
import { Cloud, Right, Warning } from "@/lib/icons"
import { sample } from "./review-example"
import {
  loadReview,
  parseRun,
  publishedReviews,
  recordPath,
  type Run,
  type Finding,
} from "./review-record"

function Findings({
  items,
  limitation,
}: {
  items: Finding[]
  limitation?: string
}) {
  return (
    <dl className="divide-y">
      {items.map(({ topic, text, cites }, i) => (
        <div
          key={i}
          className="grid gap-1 py-3 sm:grid-cols-[8rem_minmax(0,1fr)] sm:gap-4"
        >
          <dt className="font-medium">
            {topic.includes(".")
              ? topic
              : topic[0].toUpperCase() + topic.slice(1).replaceAll("_", " ")}
          </dt>
          <dd className="grid min-w-0 gap-2">
            {topic === "coverage" && limitation && (
              <p className="flex items-start gap-2 rounded-lg border bg-muted/50 p-3">
                <Warning aria-hidden size={17} className="mt-0.5 shrink-0" />
                <span>
                  <strong>Coverage limitation. </strong>
                  {limitation}
                </span>
              </p>
            )}
            <span>{text}</span>
            {cites?.length ? (
              <div className="flex flex-wrap gap-1">
                {cites.map((cite, index) => (
                  <code
                    key={index}
                    className="max-w-full rounded bg-muted px-1.5 py-0.5 text-xs"
                  >
                    {cite}
                  </code>
                ))}
              </div>
            ) : null}
          </dd>
        </div>
      ))}
    </dl>
  )
}

function usageText(value: Run["reviewUsage"]) {
  return value
    ? value.input + " input · " + value.output + " output"
    : undefined
}

const titles: Record<string, string> = {
  REVIEW_REQUIRED: "Human review required",
  PASS: "Engine checks passed",
  BLOCKED: "Deployment blocked",
  INCONCLUSIVE: "Insufficient evidence",
}
const statusText: Record<string, string> = {
  unavailable: "Unavailable",
  disabled: "Disabled",
  rejected: "Rejected",
  missing: "Not recorded",
  ok: "Completed",
}

function RunDetail({
  run,
  source,
  recorded,
}: {
  run: Run
  source: string
  recorded: boolean
}) {
  const meta = recorded
    ? publishedReviews.find((item) => item.id === run.id)
    : undefined
  const decision =
    run.decision === "agree"
      ? "Agreed"
      : run.decision === "escalate"
        ? "Requested review"
        : statusText[run.status]
  const reason = run.forced
    ? "The staging test forced human review."
    : run.engine !== run.final
      ? "The AI reviewer requested a human check before signing."
      : run.engine === "REVIEW_REQUIRED"
        ? "The engine required human review."
        : "The engine verdict stands."
  const signing =
    run.signed === undefined
      ? "Signing status unknown"
      : run.signed
        ? "Attestation issued"
        : "No attestation issued"
  const details = [
    ["Source", source],
    ["Run ID", run.id],
    ["Environment", meta?.environment],
    ["Region", meta?.region],
    ["Recorded", meta?.date],
    ["Review model", run.model],
    ["Review tokens", usageText(run.reviewUsage)],
    ["Summary model", run.summaryModel],
    ["Summary tokens", usageText(run.summaryUsage)],
    ["Signing", signing],
  ]
  return (
    <Card className="min-w-0 wrap-anywhere">
      <CardHeader className="gap-2">
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          {meta && <Cloud size={16} aria-hidden />}
          <span className="font-medium text-foreground">{source}</span>
          {meta && (
            <span>
              · {meta.environment} · {meta.date} · {run.requests} simulated
              requests
            </span>
          )}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="text-xl">{titles[run.final]}</CardTitle>
          <span className="text-xs text-muted-foreground">{signing}</span>
        </div>
        <p>
          {reason}
          {run.decision === "agree" && " The AI reviewer agreed."}
        </p>
      </CardHeader>
      <CardContent className="grid min-w-0 gap-5">
        <ol
          aria-label="Decision flow"
          className="grid gap-3 rounded-xl border bg-muted/30 p-4 sm:grid-cols-3"
        >
          {[
            ["Engine", <VerdictBadge key="engine" verdict={run.engine} />],
            [
              "AI second review",
              <span key="ai" className="font-semibold">
                {decision}
              </span>,
            ],
            ["Final verdict", <VerdictBadge key="final" verdict={run.final} />],
          ].map(([title, badge], i) => (
            <li
              key={i}
              className="relative flex min-w-0 flex-wrap items-center justify-between gap-2 sm:flex-col sm:items-start sm:justify-start sm:pl-3"
            >
              {i > 0 && (
                <Right
                  aria-hidden
                  size={14}
                  className="absolute top-4 -left-3 hidden text-muted-foreground sm:block"
                />
              )}
              <span className="text-xs font-medium text-muted-foreground">
                {title}
              </span>
              <div className="flex min-h-6 items-center">{badge}</div>
            </li>
          ))}
        </ol>
        {run.concerns.length > 0 && (
          <section>
            <h3 className="font-semibold">
              Open concerns from the AI reviewer
            </h3>
            <Findings items={run.concerns} />
          </section>
        )}
        <Tabs defaultValue="summary" className="min-w-0">
          <TabsList aria-label="Review record" className="w-full max-w-sm">
            <TabsTrigger value="summary">Summary</TabsTrigger>
            <TabsTrigger value="findings">Findings</TabsTrigger>
            <TabsTrigger value="details">Run details</TabsTrigger>
          </TabsList>
          <TabsContent value="summary">
            <p className="mt-2 text-xs text-muted-foreground">
              AI summary, not evidence
            </p>
            {run.summary.length ? (
              <Findings items={run.summary} />
            ) : (
              <p className="mt-3">
                Summary {statusText[run.explanationStatus].toLowerCase()}. The
                recorded verdict still applies.
              </p>
            )}
          </TabsContent>
          <TabsContent value="findings">
            <p className="mt-2 text-xs text-muted-foreground">
              AI second review, not evidence
              {meta && " · " + meta.name + " on Amazon Bedrock"}
            </p>
            {run.steps.length ? (
              <Findings items={run.steps} limitation={run.limitation} />
            ) : (
              <p className="mt-3">
                Review {statusText[run.status].toLowerCase()}. No accepted
                findings to show.
              </p>
            )}
          </TabsContent>
          <TabsContent value="details">
            <dl className="my-2 divide-y">
              {details.map(
                ([name, value]) =>
                  value && (
                    <div
                      key={name}
                      className="grid gap-1 py-2 sm:grid-cols-[9rem_minmax(0,1fr)]"
                    >
                      <dt className="text-muted-foreground">{name}</dt>
                      <dd>{value}</dd>
                    </div>
                  )
              )}
            </dl>
            {meta && (
              <a
                className="font-medium underline underline-offset-4"
                href={recordPath(meta.id)}
                download
              >
                Download sanitized JSON
              </a>
            )}
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  )
}

export function ReviewViewer({ id, retry }: { id: string; retry: () => void }) {
  const [record, setRecord] = useState<Run | null>()
  const [preview, setPreview] = useState<{ source: string; run: Run }>()
  const [invalid, setInvalid] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const known = publishedReviews.some((item) => item.id === id)
  useEffect(() => {
    if (!known) return
    const controller = new AbortController()
    loadReview(id, controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setRecord(data)
      },
      () => {
        if (!controller.signal.aborted) setRecord(null)
      }
    )
    return () => controller.abort()
  }, [id, known])
  if (!known)
    return (
      <p role="alert" className="rounded-xl border p-5">
        This run isn’t published. Choose a recorded AWS review or a scenario.
      </p>
    )
  const run = preview?.run ?? record
  return (
    <div className="grid min-w-0 gap-4">
      {run ? (
        <RunDetail
          key={preview?.source ?? id}
          run={run}
          source={preview?.source ?? "Recorded AWS review"}
          recorded={!preview}
        />
      ) : record === null ? (
        <ErrorPanel
          title="Review unavailable"
          message="Could not load the recorded AWS review."
          onRetry={retry}
        />
      ) : (
        <LoadingPanel message="Loading AWS review" />
      )}
      <div className="flex flex-wrap gap-2">
        {preview ? (
          <Button
            variant="outline"
            onClick={() => {
              setPreview(undefined)
              setInvalid(false)
            }}
          >
            Back to recorded review
          </Button>
        ) : (
          <Button
            variant="outline"
            onClick={() => {
              setInvalid(false)
              setPreview({
                source: "Simulated example · AI escalation",
                run: sample,
              })
            }}
          >
            Explore an escalation example
          </Button>
        )}
        <Button variant="ghost" onClick={() => input.current?.click()}>
          Open local JSON
        </Button>
        <input
          ref={input}
          type="file"
          hidden
          aria-label="Open review JSON"
          accept=".json,application/json"
          onChange={async (event) => {
            const file = event.target.files?.[0]
            event.target.value = ""
            if (!file) return
            try {
              if (file.size > 1024 * 1024) throw Error()
              const local = parseRun(await file.text())
              setPreview({ source: "Local file · " + file.name, run: local })
              setInvalid(false)
            } catch {
              setInvalid(true)
            }
          }}
        />
      </div>
      {invalid && (
        <p role="alert">
          Couldn’t open the file. Choose a valid Kasauti review export up to 1
          MB. The current view is unchanged.
        </p>
      )}
      <p className="text-xs text-muted-foreground">
        Local files stay in this browser. Viewing a review makes no model calls.
      </p>
    </div>
  )
}
