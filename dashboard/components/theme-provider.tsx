"use client";

import { ThemeProvider as NextThemeProvider } from "next-themes";
import type { ComponentProps } from "react";

/** Apply the system theme until the operator chooses a preference. */
export function ThemeProvider(props: ComponentProps<typeof NextThemeProvider>) {
  return <NextThemeProvider {...props} />;
}
