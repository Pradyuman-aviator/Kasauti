import Page from "./pages/AwsEvidence";
import { DashboardShell } from "./components/dashboard/DashboardShell";
import "@/dashboard/dashboard.css";

export default function Dashboard() {
  return <DashboardShell active="aws-evidence"><Page /></DashboardShell>;
}
