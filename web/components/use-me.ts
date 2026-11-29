"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, homeFor, type Me, type Role } from "@/lib/api";

// Loads the signed-in principal; redirects to /login when signed out, or to the right home
// when the role is not one this page serves. Authorization is enforced by the API; this only
// keeps the UI from showing pages that would fail.
export function useMe(roles: Role[]): Me | null {
  const router = useRouter();
  const [failure, setFailure] = useState<Error | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => {
    api<Me>("/api/auth/me")
      .then((m) => {
        if (m.role === "guardian" && m.onboarding_required) { router.replace("/signup"); return; }
        if (roles.includes(m.role)) setMe(m); else router.replace(homeFor(m));
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) router.replace("/login");
        else setFailure(new Error("Could not check your sign-in. Please try again."));
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  if (failure) throw failure;
  return me;
}
