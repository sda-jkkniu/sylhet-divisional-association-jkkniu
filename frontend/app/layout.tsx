import type { Metadata } from "next";
import { Inter, Noto_Sans_Bengali } from "next/font/google";
import "./globals.css";
import { LanguageProvider } from "@/lib/i18n/language-context";
import { AuthProvider } from "@/lib/auth/auth-context";
import { Header } from "@/components/layout/Header";
import { Footer } from "@/components/layout/Footer";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
});

const notoBengali = Noto_Sans_Bengali({
  variable: "--font-noto-bengali",
  subsets: ["bengali", "latin"],
  weight: ["400", "500", "600", "700"],
});

export const metadata: Metadata = {
  title: "সিলেট ডিভিশনাল এসোসিয়েশন – জাককানইবি | Sylhet Divisional Association – JKKNIU",
  description:
    "সিলেট ডিভিশনাল এসোসিয়েশন, জাতীয় কবি কাজী নজরুল ইসলাম বিশ্ববিদ্যালয় — অফিসিয়াল ওয়েবসাইট ও অ্যাসোসিয়েশন ম্যানেজমেন্ট সিস্টেম।",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="bn"
      className={`${inter.variable} ${notoBengali.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-page text-ink">
        <LanguageProvider>
          <AuthProvider>
            <Header />
            <div className="flex flex-1 flex-col">{children}</div>
            <Footer />
          </AuthProvider>
        </LanguageProvider>
      </body>
    </html>
  );
}
