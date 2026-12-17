import Page from "./pages/Evidence";
import { DashboardShell } from "./components/dashboard/DashboardShell";
import "@/dashboard/dashboard.css";

export default function Dashboard() {
  return <DashboardShell active="evidence"><Page /></DashboardShell>;
}
