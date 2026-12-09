import type { Metadata } from "next";
import { Toaster } from "sonner";
import "./globals.css";

export const metadata: Metadata = {
  title: "Quantum Nexus — Ecosystem Quantum Readiness",
  description:
    "Discover the exposure. Understand the impact. Prioritise the migration. Prove the readiness.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen antialiased">
        {children}
        <Toaster
          theme="dark"
          position="bottom-right"
          toastOptions={{ style: { background: "#172235", border: "1px solid #27364b", color: "#f8fafc" } }}
        />
      </body>
    </html>
  );
}
