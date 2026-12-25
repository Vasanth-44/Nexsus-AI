"use client";

import { useAuth } from "@/components/auth/AuthProvider";
import { DEFAULT_USER_ID } from "@/lib/storage";

export function useUserId() {
  const { user } = useAuth();
  return {
    userId: user?.id ?? DEFAULT_USER_ID
  };
}
