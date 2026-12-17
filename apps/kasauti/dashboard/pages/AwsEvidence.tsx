import { EvidenceBadges, SourceLink } from "@/dashboard/components/dashboard/EvidenceUi";
import { PageHeader } from "@/dashboard/components/dashboard/PageHeader";
import { Badge } from "@/dashboard-ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/dashboard-ui/card";

const source = "https://github.com/Pradyuman-aviator/Kasauti/blob/b0f4be52/docs/aws-evidence";
const events = [
  { title: "Baseline deployment", status: "Deployed", detail: "Step Functions verified the baseline, KMS signed the attestation, and AppConfig accepted the brokered deployment.", file: "run-20261217-124159.json" },
  { title: "Payment-policy refresh", status: "Blocked", detail: "The 154-edit candidate failed verification against the deployed baseline.", file: "run-20261217-125626.json" },
  { title: "Corrective repair", status: "Deployed", detail: "The repair retained 153 edits, passed verification, and was accepted by the deployment gate.", file: "run-20261217-125626.json" },
  { title: "Tampered direct deployment", status: "Refused", detail: "The AppConfig extension refused content without a matching attestation.", file: "iam-gate-and-stage2-20261217.md" },
];

export default function AwsEvidence() {
  return (
    <>
      <PageHeader title="AWS evidence" description="Follow recorded decisions from replay to enforcement on AWS." />
      <Card>
        <CardHeader>
          <CardTitle>Deployment walkthrough</CardTitle>
          <CardDescription><time dateTime="2026-12-17">17 Dec 2026</time> · ap-south-1 · Recorded demo</CardDescription>
          <EvidenceBadges simulated />
        </CardHeader>
        <CardContent>
          <ol className="event-list">
            {events.map(({ title, status, detail, file }) => (
              <li key={title}>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="font-semibold">{title}</h2>
                  <Badge variant={status === "Deployed" ? "secondary" : "destructive"}>{status}</Badge>
                </div>
                <p className="my-2 text-sm text-muted-foreground">{detail}</p>
                <SourceLink href={`${source}/${file}`}>View recorded evidence</SourceLink>
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>
    </>
  );
}
