import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TransCore Access Portal",
  description: "TransCore account access and software activation",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
