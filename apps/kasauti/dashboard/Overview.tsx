import Page from "./pages/Overview";
import { DashboardShell } from "./components/dashboard/DashboardShell";
import "@/dashboard/dashboard.css";

export default function Dashboard() {
  return <DashboardShell active="overview"><Page /></DashboardShell>;
}
