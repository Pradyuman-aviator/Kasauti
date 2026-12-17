"use client";

import dynamic from "next/dynamic";

const Dashboard = dynamic(() => import("@/dashboard/Overview"), { ssr: false });

export default function Page() {
  return <Dashboard />;
}
