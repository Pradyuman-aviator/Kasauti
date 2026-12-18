import { ReviewCard } from "@/dashboard/features/evidence/review-card"
import {
  EvidenceBadges,
  VerdictBadge,
  SourceLink,
} from "@/dashboard/components/dashboard/evidence-ui"
import { PageHeader } from "@/dashboard/components/dashboard/page-header"
import { Action } from "@/components/shared/navigation"
import { routes } from "@/lib/routes"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/dashboard-ui/card"

const source =
  "https://github.com/Pradyuman-aviator/Kasauti/blob/b0f4be52/docs/aws-evidence"
const events = [
  {
    title: "Baseline deployment",
    status: "Deployed",
    detail:
      "Step Functions verified the baseline, KMS signed the attestation, and AppConfig accepted the brokered deployment.",
    file: "run-20261217-124159.json",
  },
  {
    title: "Payment-policy refresh",
    status: "Blocked",
    detail:
      "The 154-edit candidate failed verification against the deployed baseline.",
    file: "run-20261217-125626.json",
  },
  {
    title: "Corrective repair",
    status: "Deployed",
    detail:
      "The repair retained 153 edits, passed verification, and was accepted by the deployment gate.",
    file: "run-20261217-125626.json",
  },
  {
    title: "Tampered direct deployment",
    status: "Refused",
    detail:
      "The AppConfig extension refused content without a matching attestation.",
    file: "iam-gate-and-stage2-20261217.md",
  },
]

export default function AwsEvidence() {
  return (
    <>
      <PageHeader
        title="AWS evidence"
        description="Follow recorded decisions from replay to enforcement on AWS."
      />
      <ReviewCard />
      <Card>
        <CardHeader>
          <CardTitle>Deployment decisions</CardTitle>
          <CardDescription>
            <time dateTime="2026-12-17">17 Dec 2026</time> ·{" "}
            <code>ap-south-1</code> · Recorded demo
          </CardDescription>
          <EvidenceBadges simulated />
        </CardHeader>
        <CardContent>
          <ol className="event-list">
            {events.map(({ title, status, detail, file }) => (
              <li key={title}>
                <div className="flex flex-wrap items-center gap-2">
                  <VerdictBadge verdict={status} />
                  <h2 className="font-semibold">{title}</h2>
                </div>
                <p className="my-2 text-sm text-muted-foreground">{detail}</p>
                <SourceLink href={`${source}/${file}`}>
                  {title} record
                </SourceLink>
              </li>
            ))}
          </ol>
          <div className="mt-5 flex flex-wrap gap-2">
            <Action href={routes.docs + "#enforcement"} variant="outline">
              Read the guide
            </Action>
            <Action href={routes.verifier}>Verify a signature</Action>
          </div>
        </CardContent>
      </Card>
    </>
  )
}
