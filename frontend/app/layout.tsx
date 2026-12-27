import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "BOMEKI AI TRADING BOT",
  description: "Automated multi-market trading for Binance and MetaTrader 5",
};

// Applied before first paint so the chosen theme never flashes.
const themeBoot = `try{var t=localStorage.getItem('bomeki_theme');
if(t!=='light'&&t!=='dark'){t='dark';}
document.documentElement.dataset.theme=t;}catch(e){document.documentElement.dataset.theme='dark';}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: themeBoot }} /></head>
      <body className="bg-terminal-bg text-terminal-text antialiased">{children}</body>
    </html>
  );
}
