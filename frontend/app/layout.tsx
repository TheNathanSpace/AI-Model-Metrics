import type { Metadata, Viewport } from "next";
import { Average_Sans, Mansalva, Sixtyfour } from "next/font/google";
import "./globals.scss";
import "tailwindcss";
import GlobalThemeProvider from "@/app/global-theme-provider";
import { AppRouterCacheProvider } from "@mui/material-nextjs/v13-appRouter";

const averageSans = Average_Sans({
    variable: "--font-average-sans",
    weight: "400",
});

const mansalva = Mansalva({
    variable: "--font-mansalva",
    weight: "400",
});

const sixtyFour = Sixtyfour({
    variable: "--font-sixtyfour",
});

export const metadata: Metadata = {
    title: "ai model metrics!!",
    description:
        "The goal is to consolidate multidimensional LLM metrics and benchmarks into a searchable platform.",
};

export const viewport: Viewport = {
    width: "device-width",
    initialScale: 1,
    viewportFit: "cover",
};

export default function RootLayout({
    children,
}: Readonly<{
    children: React.ReactNode;
}>) {
    return (
        <html
            lang="en"
            className={`${mansalva.variable} ${averageSans.variable} ${sixtyFour.variable} h-full antialiased`}
        >
            <body className="h-dvh w-full overflow-x-hidden">
                <div className="app-shell flex flex-col">
                    <AppRouterCacheProvider>
                        <GlobalThemeProvider>{children}</GlobalThemeProvider>
                    </AppRouterCacheProvider>
                </div>
            </body>
        </html>
    );
}
