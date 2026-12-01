import localFont from "next/font/local";
import { Fraunces } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/contexts/AuthContext";
import { NotificationProvider } from "@/contexts/NotificationContext";
import Header from "../components/Header";
import NotificationContainer from "../components/NotificationContainer";
import { SpeedInsights } from '@vercel/speed-insights/next';

// Display / editorial face — Athena (self-hosted). Italic is synthesized (single weight demo).
const athena = localFont({
  src: "../../public/fonts/AthenaDemo.ttf",
  weight: "400",
  display: "swap",
  variable: "--font-athena",
});

// UI + body face — Aileron (public domain, Helvetica-like). Airy all-caps for chrome.
const aileron = localFont({
  src: [
    { path: "../../public/fonts/Aileron-Light.otf", weight: "300", style: "normal" },
    { path: "../../public/fonts/Aileron-Regular.otf", weight: "400", style: "normal" },
    { path: "../../public/fonts/Aileron-SemiBold.otf", weight: "600", style: "normal" },
  ],
  display: "swap",
  variable: "--font-aileron",
});

// Editorial italic accent — Fraunces (hero headline)
const fraunces = Fraunces({
  subsets: ["latin"],
  style: ["italic"],
  weight: ["400", "500"],
  variable: "--font-fraunces",
});

export const metadata = {
  title: "SwapCircle - College Student Clothes Swap Platform",
  description: "Swap your clothes with other college students. Buy for less, pay no seller fees, keep fashion circular.",
};

export default function RootLayout({ children }) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${athena.variable} ${aileron.variable} ${fraunces.variable}`}
    >
      <body suppressHydrationWarning className="antialiased">
        <AuthProvider>
          <NotificationProvider>
            <Header />
            {children}
            <NotificationContainer />
          </NotificationProvider>
        </AuthProvider>
        <SpeedInsights />
      </body>
    </html>
  );
}
