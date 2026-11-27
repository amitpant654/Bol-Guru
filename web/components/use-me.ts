"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, homeFor, type Me, type Role } from "@/lib/api";

// Loads the signed-in principal; redirects to /login when signed out, or to the right home
// when the role is not one this page serves. Authorization is enforced by the API; this only
// keeps the UI from showing pages that would fail.
export function useMe(roles: Role[]): Me | null {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => {
    api<Me>("/api/auth/me")
      .then((m) => (roles.includes(m.role) ? setMe(m) : router.replace(homeFor(m))))
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) router.replace("/login");
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return me;
}
