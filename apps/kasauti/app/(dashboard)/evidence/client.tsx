"use client"

import dynamic from "next/dynamic"

const Dashboard = dynamic(() => import("@/dashboard/evidence"), { ssr: false })

export default function Page() {
  return <Dashboard />
}
