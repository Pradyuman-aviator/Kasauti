import "@/dashboard/dashboard.css"
import { DashboardShell } from "@/dashboard/components/dashboard/dashboard-shell"
export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return <DashboardShell>{children}</DashboardShell>
}
