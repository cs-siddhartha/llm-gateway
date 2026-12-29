import type { Metadata } from 'next';
import { appName } from '@/lib/shared';
import { Provider } from '@/components/provider';
import './global.css';

export const metadata: Metadata = {
  metadataBase: process.env.DOCS_SITE_URL ? new URL(process.env.DOCS_SITE_URL) : undefined,
  description: 'Set up AI Gateway and send text requests through OpenAI, Anthropic, and Gemini.',
  title: { default: appName, template: `%s | ${appName}` },
};

export default function Layout({ children }: LayoutProps<'/'>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="flex flex-col min-h-screen">
        <Provider>{children}</Provider>
      </body>
    </html>
  );
}
