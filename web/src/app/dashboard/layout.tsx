import type { Metadata } from "next";

export const metadata: Metadata = { title: "The queue — SlopGate" };

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return children;
}
