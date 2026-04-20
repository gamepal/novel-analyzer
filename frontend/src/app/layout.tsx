import type { Metadata } from "next";
import SessionWatcher from "@/components/SessionWatcher";
import "./globals.css";

export const metadata: Metadata = {
  title: "Novel Outline Engine",
  description: "Novel framework extraction system — INTERNAL",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>
        <SessionWatcher />
        {children}
      </body>
    </html>
  );
}
