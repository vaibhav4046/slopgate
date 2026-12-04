import type { Metadata } from "next";

export const metadata: Metadata = { title: "Slop to Product — SlopGate" };

export default function RebuildLayout({ children }: { children: React.ReactNode }) {
  return children;
}
