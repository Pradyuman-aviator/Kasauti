"use client";

import dynamic from "next/dynamic";

const Dashboard = dynamic(() => import("@/dashboard/AwsEvidence"), { ssr: false });

export default function Page() {
  return <Dashboard />;
}
