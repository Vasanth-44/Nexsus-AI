"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { motion } from "framer-motion";
import { CheckCircle2, LogOut, Monitor, Moon, RefreshCw, Settings, Sun, UserRound, WifiOff } from "lucide-react";
import { useAuth } from "@/components/auth/AuthProvider";
import { checkApiHealth, getApiBaseUrl } from "@/lib/api";
import type { HealthResponse, ThemePreference } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Spinner";
import { useTheme } from "@/components/ui/ThemeProvider";
import { cn } from "@/lib/utils";

type ApiStatus = "checking" | "connected" | "offline";

const themeOptions: Array<{
  value: ThemePreference;
  label: string;
  icon: ReactNode;
}> = [
  { value: "dark", label: "Dark", icon: <Moon className="size-4" aria-hidden="true" /> },
  { value: "light", label: "Light", icon: <Sun className="size-4" aria-hidden="true" /> },
  { value: "system", label: "System", icon: <Monitor className="size-4" aria-hidden="true" /> }
];

export function SettingsClient() {
  const router = useRouter();
  const { user, logout } = useAuth();
  const { theme, setTheme } = useTheme();
  const [apiStatus, setApiStatus] = useState<ApiStatus>("checking");
  const [healthInfo, setHealthInfo] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const apiUrl = getApiBaseUrl();

  const refreshStatus = async () => {
    setApiStatus("checking");
    setHealthError(null);

    try {
      const health = await checkApiHealth();
      setApiStatus("connected");
      setHealthInfo(health);
    } catch (error) {
      setApiStatus("offline");
      setHealthInfo(null);
      setHealthError(
        error instanceof Error ? error.message : "Backend unreachable or waking up on Render."
      );
    }
  };

  useEffect(() => {
    void refreshStatus();
  }, []);

  return (
    <div className="space-y-6">
      <motion.section
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.24 }}
        className="rounded-lg border border-border/70 bg-panel/[0.68] p-5 backdrop-blur-xl sm:p-6"
      >
        <div className="flex items-start gap-4">
          <div className="grid size-12 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground">
            <Settings className="size-6" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-2xl font-semibold text-foreground sm:text-3xl">Settings</h2>
            <p className="mt-2 max-w-2xl text-muted-foreground">
              Review your authenticated account, backend health, and workspace appearance.
            </p>
          </div>
        </div>
      </motion.section>

      <section className="grid gap-6 xl:grid-cols-3">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-3">
              <UserRound className="size-5 text-accent" aria-hidden="true" />
              <h3 className="font-semibold text-foreground">Authenticated Account</h3>
            </div>
          </CardHeader>
          <CardBody className="space-y-3">
            <div className="rounded-lg border border-border bg-muted/35 p-3">
              <p className="text-xs text-muted-foreground">Name</p>
              <p className="mt-1 text-sm font-medium text-foreground">{user?.full_name || "—"}</p>
            </div>
            <div className="rounded-lg border border-border bg-muted/35 p-3">
              <p className="text-xs text-muted-foreground">Email</p>
              <p className="mt-1 truncate text-sm font-medium text-foreground">{user?.email}</p>
            </div>
            <div className="rounded-lg border border-border bg-muted/35 p-3">
              <p className="text-xs text-muted-foreground">Account ID (JWT verified)</p>
              <p className="mt-1 truncate font-mono text-xs text-muted-foreground">{user?.id}</p>
            </div>
            <Button
              variant="danger"
              onClick={() => {
                logout();
                router.replace("/login");
              }}
              icon={<LogOut className="size-4" aria-hidden="true" />}
            >
              Sign Out
            </Button>
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-3">
              {apiStatus === "connected" ? (
                <CheckCircle2 className="size-5 text-success" aria-hidden="true" />
              ) : apiStatus === "offline" ? (
                <WifiOff className="size-5 text-danger" aria-hidden="true" />
              ) : (
                <RefreshCw className="size-5 text-muted-foreground" aria-hidden="true" />
              )}
              <h3 className="font-semibold text-foreground">Backend</h3>
            </div>
          </CardHeader>
          <CardBody>
            <div className="space-y-2 rounded-lg border border-border bg-muted/35 p-3">
              <p className="text-sm text-muted-foreground">API Status</p>
              <div className="flex items-center gap-2">
                {apiStatus === "checking" ? (
                  <Spinner label="Checking" />
                ) : (
                  <span
                    className={cn(
                      "text-sm font-medium",
                      apiStatus === "connected" ? "text-success" : "text-danger"
                    )}
                  >
                    {apiStatus === "connected"
                      ? healthInfo?.database && healthInfo.database !== "unknown"
                        ? `Connected (DB: ${healthInfo.database})`
                        : "Connected"
                      : "Offline"}
                  </span>
                )}
              </div>
              {healthInfo && apiStatus === "connected" ? (
                <div className="space-y-1 pt-1 text-xs text-muted-foreground">
                  <div>
                    Storage: {healthInfo.storage || "unknown"} · Checkpointer:{" "}
                    {healthInfo.checkpointer || "unknown"}
                  </div>
                  <div>
                    Gemini: {healthInfo.llm_configured ? "Configured" : "Missing key"} · Tavily:{" "}
                    {healthInfo.tavily_configured ? "Configured" : "Missing key"}
                  </div>
                </div>
              ) : healthError ? (
                <p className="pt-1 text-xs text-danger">{healthError}</p>
              ) : null}
            </div>
            <p className="mt-3 break-all text-xs text-muted-foreground">{apiUrl}</p>
            <Button
              className="mt-4"
              variant="secondary"
              onClick={() => void refreshStatus()}
              icon={<RefreshCw className="size-4" aria-hidden="true" />}
            >
              Refresh Status
            </Button>
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <h3 className="font-semibold text-foreground">Appearance</h3>
          </CardHeader>
          <CardBody>
            <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Appearance theme">
              {themeOptions.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={theme === option.value}
                  onClick={() => setTheme(option.value)}
                  className={cn(
                    "flex h-20 flex-col items-center justify-center gap-2 rounded-lg border text-sm transition",
                    theme === option.value
                      ? "border-accent bg-accent text-accent-foreground"
                      : "border-border bg-muted/35 text-muted-foreground hover:text-foreground"
                  )}
                >
                  {option.icon}
                  {option.label}
                </button>
              ))}
            </div>
          </CardBody>
        </Card>
      </section>
    </div>
  );
}
