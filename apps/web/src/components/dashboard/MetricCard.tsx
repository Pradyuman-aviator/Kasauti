import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function MetricCard({ label, value, detail }: { label: string; value: string; detail: string }) {
  return (
    <Card className="metric-card">
      <CardHeader><CardTitle>{label}</CardTitle></CardHeader>
      <CardContent>
        <p className="metric-value">{value}</p>
        <p className="text-sm text-muted-foreground">{detail}</p>
      </CardContent>
    </Card>
  );
}
