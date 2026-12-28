"use client";

import { ChevronDown } from "lucide-react";
import { useState, type FormEvent } from "react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { gatewayRequest, providers, type Provider } from "@/lib/providers";

export type ProviderAction = "save" | "remove" | "test";

type Notice = {
  type: "success" | "error";
  message: string;
};

/** Edit a provider key and test the active route through the gateway. */
export function ProviderSettings({
  provider,
  token,
  refresh,
  pending,
  setPending,
}: {
  provider: Provider;
  token: string;
  refresh: () => Promise<void>;
  pending: ProviderAction | null;
  setPending: (action: ProviderAction | null) => void;
}) {
  const [key, setKey] = useState("");
  const [notice, setNotice] = useState<Notice | null>(null);
  const name = providers[provider.id];
  const keyPath = `/api/providers/${provider.id}/key`;
  const configured = Boolean(provider.key_source);

  /** Report action progress and errors without keeping saved keys in the browser. */
  async function run(
    action: ProviderAction,
    request: () => Promise<void>,
    message: string,
  ) {
    setPending(action);
    setNotice(null);
    try {
      await request();
      setNotice({ type: "success", message });
    } catch (failure) {
      setNotice({
        type: "error",
        message:
          failure instanceof Error ? failure.message : "The request failed.",
      });
    } finally {
      setPending(null);
    }
  }

  /** Store the new credential and refresh the status reported by FastAPI. */
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run(
      "save",
      async () => {
        await gatewayRequest(keyPath, token, {
          method: "PUT",
          body: JSON.stringify({ api_key: key.trim() }),
        });
        setKey("");
        await refresh();
      },
      "API key saved.",
    );
  }

  /** Clear the local override, which may reveal an environment credential. */
  function remove() {
    void run(
      "remove",
      async () => {
        await gatewayRequest(keyPath, token, { method: "DELETE" });
        await refresh();
      },
      "Saved key removed.",
    );
  }

  /** Send a small uncached chat request to the selected provider only. */
  function test() {
    void run(
      "test",
      async () => {
        await gatewayRequest("/chat", token, {
          method: "POST",
          body: JSON.stringify({
            model: provider.alias,
            messages: [{ role: "user", content: "Reply with OK." }],
            fallbacks: [],
            cache: false,
            max_tokens: 32,
          }),
        });
      },
      `${name} accepted the test request.`,
    );
  }

  return (
    <section
      aria-labelledby="provider-title"
      className="min-w-0 rounded-lg border bg-card"
    >
      <header className="flex items-center gap-3 border-b px-5 py-4 sm:px-6">
        <div className="min-w-0">
          <h2 id="provider-title" className="text-sm font-semibold">
            {name}
          </h2>
          <p className="break-all font-mono text-xs text-muted-foreground">
            {provider.model}
          </p>
        </div>
        <Badge
          variant="outline"
          className={
            configured ? "status-good ml-auto" : "ml-auto text-muted-foreground"
          }
        >
          {configured ? "Configured" : "Key required"}
        </Badge>
      </header>

      <div className="border-b px-5 py-5 sm:px-6">
        <h3 className="section-caption">Credentials</h3>
        <form className="mt-4 space-y-2.5" onSubmit={save}>
          <Label htmlFor="provider-api-key">
            {configured ? "Replace API key" : "API key"}
          </Label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Input
              id="provider-api-key"
              type="password"
              autoComplete="off"
              placeholder="Enter an API key"
              value={key}
              disabled={pending === "save"}
              maxLength={512}
              onChange={(event) => setKey(event.target.value)}
              aria-describedby="key-source"
              className="h-9 min-w-0 font-mono text-xs"
            />
            <Button
              className="shrink-0"
              disabled={!key.trim() || pending !== null}
            >
              {pending === "save" ? "Saving…" : "Save key"}
            </Button>
          </div>
          <p id="key-source" className="text-xs text-muted-foreground">
            {provider.key_source === "saved" &&
              "Using a key saved on this machine."}
            {provider.key_source === "environment" && (
              <>
                Using <code>{provider.key_name}</code> from the environment.
              </>
            )}
            {!configured && (
              <>
                Save a key here or set <code>{provider.key_name}</code> in your
                local environment.
              </>
            )}
          </p>
        </form>
        {provider.key_source === "saved" && (
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={pending !== null}
                className="mt-3 -ml-2 text-destructive"
              >
                Remove saved key
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>
                  Remove the saved {name} key?
                </AlertDialogTitle>
                <AlertDialogDescription>
                  Further requests will use the environment key if one is
                  available.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <AlertDialogAction variant="destructive" onClick={remove}>
                  Remove key
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        )}
      </div>

      <Collapsible defaultOpen className="border-b">
        <h3>
          <CollapsibleTrigger asChild>
            <Button
              type="button"
              variant="ghost"
              className="group h-11 w-full justify-between rounded-none px-5 sm:px-6"
            >
              <span className="section-caption">Request settings</span>
              <ChevronDown className="text-muted-foreground group-data-[state=closed]:-rotate-90" />
            </Button>
          </CollapsibleTrigger>
        </h3>
        <CollapsibleContent className="px-5 pb-5 sm:px-6">
          <dl className="divide-y rounded-md border bg-background px-3">
            <div className="grid gap-1 py-2.5 sm:grid-cols-[7rem_1fr]">
              <dt className="text-xs text-muted-foreground">Endpoint</dt>
              <dd className="min-w-0 break-all font-mono text-xs">
                {provider.endpoint}
              </dd>
            </div>
            <div className="grid gap-1 py-2.5 sm:grid-cols-[7rem_1fr]">
              <dt className="text-xs text-muted-foreground">Model alias</dt>
              <dd className="font-mono text-xs">{provider.alias}</dd>
            </div>
            <div className="grid gap-1 py-2.5 sm:grid-cols-[7rem_1fr]">
              <dt className="text-xs text-muted-foreground">Timeout</dt>
              <dd className="font-mono text-xs">{provider.timeout} s</dd>
            </div>
          </dl>
        </CollapsibleContent>
      </Collapsible>

      <div className="px-5 py-4 sm:px-6">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <Button
            variant="outline"
            size="sm"
            onClick={test}
            disabled={!configured || pending !== null}
          >
            {pending === "test" ? "Testing…" : "Send test request"}
          </Button>
          <p className="text-xs text-muted-foreground">
            Sends one chat request and records its usage.
          </p>
        </div>
        {notice && (
          <p
            role={notice.type === "error" ? "alert" : "status"}
            className={`mt-3 rounded-md border px-3 py-2 text-sm ${notice.type === "error" ? "status-error" : "status-good"}`}
          >
            {notice.message}
          </p>
        )}
      </div>
    </section>
  );
}
