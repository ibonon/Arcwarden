import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "ArcWarden Mission Control",
  description: "Premium demo UI for ArcWarden hackathon pitch"
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

