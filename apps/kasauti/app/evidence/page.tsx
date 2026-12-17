"use client";

import dynamic from "next/dynamic";

const Dashboard = dynamic(() => import("@/dashboard/Evidence"), { ssr: false });

export default function Page() {
  return <Dashboard />;
}
