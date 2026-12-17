import type { Metadata, Viewport } from "next";
import { Inter, Space_Grotesk, Instrument_Serif, Noto_Sans_Devanagari, Noto_Serif_Devanagari } from "next/font/google";
import { AppRouterCacheProvider } from "@mui/material-nextjs/v16-appRouter";
import { MuiProvider } from "@/components/providers/mui-provider";
import "leaflet/dist/leaflet.css";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const grotesk = Space_Grotesk({ subsets: ["latin"], variable: "--font-space-grotesk", display: "swap" });
const serif = Instrument_Serif({ subsets: ["latin"], weight: "400", style: ["normal", "italic"], variable: "--font-serif-accent", display: "swap" });

const deva = Noto_Sans_Devanagari({ subsets: ["devanagari"], weight: ["400", "500", "600"], variable: "--font-deva", display: "swap" });
const devaSerif = Noto_Serif_Devanagari({ subsets: ["devanagari"], weight: ["400", "500"], variable: "--font-deva-serif", display: "swap" });

export const metadata: Metadata = {
  title: { default: "Fog Mode · See beyond the fog", template: "%s · Fog Mode" },
  description:
    "Fog Mode estimates whether a two-train winter connection on the Delhi–Patna corridor will hold, shows what to take instead, and alerts you when that changes. Built on AWS.",
};

export const viewport: Viewport = { themeColor: "#f3eee2", colorScheme: "light" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${inter.variable} ${grotesk.variable} ${serif.variable} ${deva.variable} ${devaSerif.variable}`}>
      <body className="min-h-dvh bg-obsidian text-winter antialiased">
        <AppRouterCacheProvider options={{ enableCssLayer: true }}>
          <MuiProvider>
            <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-md focus:bg-signal focus:px-3 focus:py-2 focus:text-obsidian">
              Skip to content
            </a>
            {children}
          </MuiProvider>
        </AppRouterCacheProvider>
      </body>
    </html>
  );
}
