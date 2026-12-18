import { Action } from "@/components/shared/navigation"
import {
  Card,
  CardContent,
  CardDescription,
  CardTitle,
} from "@/dashboard-ui/card"
import { VerdictBadge } from "@/dashboard/components/dashboard/evidence-ui"
import { Cloud, ArrowRight } from "@/lib/icons"
import { reviewFor } from "@/lib/routes"
import { featuredReview as review } from "./review-record"

export function ReviewCard() {
  return (
    <Card>
      <CardContent className="flex flex-wrap items-center justify-between gap-4">
        <div className="grid gap-2">
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <Cloud aria-hidden size={16} />
            Recorded AWS review · {review.date} · Simulated traffic
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>AI second review</CardTitle>
            <VerdictBadge verdict={review.verdict} />
          </div>
          <CardDescription>
            The staging test required a human check. {review.name} agreed. No
            attestation was issued.
          </CardDescription>
        </div>
        <Action href={reviewFor(review.id)} variant="outline">
          Inspect AWS review <ArrowRight aria-hidden />
        </Action>
      </CardContent>
    </Card>
  )
}
