"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { Bot, Lock, Mail, UserRound } from "lucide-react";
import { useAuth } from "@/components/auth/AuthProvider";
import { Button } from "@/components/ui/Button";
import { Card, CardBody, CardHeader } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Spinner";

export default function RegisterPage() {
  const router = useRouter();
  const { user, loading: authLoading, register } = useAuth();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!authLoading && user) {
      router.replace("/dashboard");
    }
  }, [authLoading, router, user]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!email.trim() || password.length < 8 || submitting) {
      if (password.length < 8) {
        setError("Password must be at least 8 characters.");
      }
      return;
    }

    setSubmitting(true);
    setError(null);

    try {
      await register(email.trim(), password, fullName.trim());
      router.replace("/dashboard");
    } catch (registerError) {
      setError(registerError instanceof Error ? registerError.message : "Unable to register.");
    } finally {
      setSubmitting(false);
    }
  };

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background p-6">
        <Spinner label="Checking session" />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto grid size-12 place-items-center rounded-xl bg-accent text-accent-foreground">
            <Bot className="size-6" aria-hidden="true" />
          </div>
          <h1 className="mt-4 text-2xl font-semibold text-foreground">Create your NEXUS AI account</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Your progress, roadmaps, documents, and threads stay private to your account.
          </p>
        </div>

        <Card>
          <CardHeader>
            <h2 className="font-semibold text-foreground">Sign Up</h2>
          </CardHeader>
          <CardBody>
            <form className="space-y-4" onSubmit={handleSubmit}>
              <div>
                <label htmlFor="register-name" className="text-sm font-medium text-foreground">
                  Full Name
                </label>
                <div className="relative mt-2">
                  <UserRound className="pointer-events-none absolute left-3 top-3.5 size-4 text-muted-foreground" />
                  <input
                    id="register-name"
                    type="text"
                    value={fullName}
                    onChange={(event) => setFullName(event.target.value)}
                    placeholder="Alex Morgan"
                    className="h-11 w-full rounded-lg border border-border bg-background/70 pl-9 pr-3 text-sm text-foreground outline-none placeholder:text-muted-foreground"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="register-email" className="text-sm font-medium text-foreground">
                  Email
                </label>
                <div className="relative mt-2">
                  <Mail className="pointer-events-none absolute left-3 top-3.5 size-4 text-muted-foreground" />
                  <input
                    id="register-email"
                    type="email"
                    required
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                    placeholder="you@example.com"
                    className="h-11 w-full rounded-lg border border-border bg-background/70 pl-9 pr-3 text-sm text-foreground outline-none placeholder:text-muted-foreground"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="register-password" className="text-sm font-medium text-foreground">
                  Password
                </label>
                <div className="relative mt-2">
                  <Lock className="pointer-events-none absolute left-3 top-3.5 size-4 text-muted-foreground" />
                  <input
                    id="register-password"
                    type="password"
                    required
                    minLength={8}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    placeholder="At least 8 characters"
                    className="h-11 w-full rounded-lg border border-border bg-background/70 pl-9 pr-3 text-sm text-foreground outline-none placeholder:text-muted-foreground"
                  />
                </div>
              </div>

              {error ? (
                <div className="rounded-lg border border-danger/30 bg-danger/[0.08] p-3 text-sm text-danger">
                  {error}
                </div>
              ) : null}

              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Creating account..." : "Create Account"}
              </Button>
            </form>

            <p className="mt-5 text-center text-sm text-muted-foreground">
              Already have an account?{" "}
              <Link href="/login" className="font-medium text-accent hover:underline">
                Sign in
              </Link>
            </p>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}
