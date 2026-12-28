"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useEffect, useState, type FormEvent } from "react";

import {
  ProviderSettings,
  type ProviderAction,
} from "@/components/provider-settings";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  listProviders,
  providers,
  type Provider,
  type ProviderId,
} from "@/lib/providers";

const providerIds = Object.keys(providers) as ProviderId[];
const themeOptions = [
  { value: "light", name: "Light", Icon: Sun },
  { value: "dark", name: "Dark", Icon: Moon },
  { value: "system", name: "System", Icon: Monitor },
] as const;

/** Offer the shadcn theme options without needing a server-side preference. */
function ThemeControl() {
  const { theme, setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  return (
    <div
      aria-label="Appearance"
      role="group"
      className="flex items-center gap-0.5 rounded-lg border bg-card p-0.5"
    >
      {themeOptions.map(({ value, name, Icon }) => (
        <Button
          key={value}
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label={`${name} theme`}
          aria-pressed={mounted && theme === value}
          title={`${name} theme`}
          className="text-muted-foreground aria-pressed:bg-accent aria-pressed:text-accent-foreground"
          onClick={() => setTheme(value)}
        >
          <Icon />
        </Button>
      ))}
    </div>
  );
}

/** Manage a local dashboard session and the selected provider. */
export function ProvidersDashboard() {
  const [selected, setSelected] = useState<ProviderId>("openai");
  const [token, setToken] = useState("");
  const [tokenInput, setTokenInput] = useState("");
  const [items, setItems] = useState<Provider[]>([]);
  const [unlocking, setUnlocking] = useState(false);
  const [pending, setPending] = useState<ProviderAction | null>(null);
  const [error, setError] = useState("");
  const selectedProvider = items.find((item) => item.id === selected);
  const configured = items.filter((item) => item.key_source).length;

  /** Verify the token before showing credential metadata. */
  async function unlock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setUnlocking(true);
    setError("");
    try {
      const secret = tokenInput.trim();
      setItems(await listProviders(secret));
      setToken(secret);
      setTokenInput("");
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Could not unlock settings.",
      );
    } finally {
      setUnlocking(false);
    }
  }

  return (
    <>
      <header className="border-b bg-card">
        <div className="mx-auto flex min-h-15 max-w-[76rem] items-center justify-between gap-4 px-4 sm:px-8">
          <span className="font-mono text-sm font-semibold tracking-tight">
            AI Gateway
          </span>
          <div className="flex items-center gap-2.5">
            {token && (
              <Button
                variant="ghost"
                size="sm"
                disabled={pending !== null}
                onClick={() => {
                  setToken("");
                  setItems([]);
                }}
              >
                Lock settings
              </Button>
            )}
            <ThemeControl />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[76rem] px-4 py-7 sm:px-8 sm:py-9">
        <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
          <h1 className="text-xl font-semibold tracking-tight">
            Model providers
          </h1>
          {token && (
            <Badge
              variant="outline"
              className="mt-0.5 px-2.5 py-1 font-mono text-muted-foreground"
            >
              {configured} / {items.length} configured
            </Badge>
          )}
        </div>

        <div className="grid items-start gap-5 md:grid-cols-[13rem_minmax(0,1fr)] lg:grid-cols-[15rem_minmax(0,1fr)]">
          <section
            aria-labelledby="providers-heading"
            className="rounded-lg border bg-card p-2"
          >
            <h2
              id="providers-heading"
              className="section-caption px-2.5 pb-2 pt-1.5"
            >
              Providers
            </h2>
            <div className="grid min-[390px]:grid-cols-3 md:grid-cols-1 gap-1">
              {providerIds.map((id) => {
                const provider = items.find((item) => item.id === id);
                return (
                  <Button
                    key={id}
                    variant="ghost"
                    aria-pressed={selected === id}
                    disabled={pending !== null}
                    onClick={() => setSelected(id)}
                    className="h-auto min-h-12 w-full justify-start gap-2 px-2.5 py-2 text-left aria-pressed:bg-accent aria-pressed:text-accent-foreground"
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium">{providers[id]}</span>
                      {provider && (
                        <span className="hidden font-mono text-[11px] text-muted-foreground md:block">
                          {provider.alias}
                        </span>
                      )}
                    </span>
                  </Button>
                );
              })}
            </div>
          </section>

          {token && selectedProvider ? (
            <ProviderSettings
              key={selected}
              provider={selectedProvider}
              token={token}
              pending={pending}
              setPending={setPending}
              refresh={() => listProviders(token).then(setItems)}
            />
          ) : (
            <section
              aria-labelledby="unlock-heading"
              className="rounded-lg border bg-card"
            >
              <div className="flex items-center gap-3 border-b px-5 py-4 sm:px-6">
                <div>
                  <h2 id="unlock-heading" className="text-sm font-semibold">
                    Provider settings
                  </h2>
                  <p className="text-xs text-muted-foreground">
                    {providers[selected]}
                  </p>
                </div>
                <Badge
                  variant="outline"
                  className="ml-auto text-muted-foreground"
                >
                  Locked
                </Badge>
              </div>
              <form onSubmit={unlock} className="max-w-lg space-y-4 p-5 sm:p-6">
                <p className="text-sm text-muted-foreground">
                  Enter your gateway token to view and edit provider
                  credentials.
                </p>
                <div className="space-y-2">
                  <Label htmlFor="gateway-token">Gateway token</Label>
                  <Input
                    id="gateway-token"
                    value={tokenInput}
                    onChange={(event) => setTokenInput(event.target.value)}
                    type="password"
                    autoComplete="current-password"
                    required
                    placeholder="Enter your gateway token"
                    aria-invalid={Boolean(error)}
                    aria-describedby={error ? "unlock-error" : undefined}
                  />
                  {error && (
                    <p
                      id="unlock-error"
                      role="alert"
                      className="text-sm text-destructive"
                    >
                      {error}
                    </p>
                  )}
                </div>
                <Button disabled={!tokenInput.trim() || unlocking}>
                  {unlocking ? "Unlocking…" : "Unlock settings"}
                </Button>
              </form>
            </section>
          )}
        </div>
      </main>
    </>
  );
}
