import Page from "./pages/Benchmarks";
import { DashboardShell } from "./components/dashboard/DashboardShell";
import "@/dashboard/dashboard.css";

export default function Dashboard() {
  return <DashboardShell active="benchmarks"><Page /></DashboardShell>;
}
