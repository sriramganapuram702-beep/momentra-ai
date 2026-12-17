"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiClientError } from "@/lib/api";

export interface AuthState {
  user: {
    id: string;
    email: string;
    full_name: string | null;
    role: "super_admin" | "photographer" | "attendee";
    status: string;
    is_email_verified: boolean;
    is_adult_declared: boolean | null;
    last_login_at: string | null;
    created_at: string;
  };
  photographer_profile: {
    id: string;
    studio_name: string;
    slug: string;
    bio: string | null;
    website_url: string | null;
    brand_primary_color: string;
    watermark_text: string | null;
    watermark_opacity: number;
    watermark_position: string;
    storage_used_bytes: number;
  } | null;
  subscription: {
    id: string;
    status: string;
    billing_cycle: string;
    plan: {
      code: string;
      name: string;
      max_events: number;
      max_storage_bytes: number;
      max_photos_per_event: number;
      max_collaborators: number;
      custom_branding_enabled: boolean;
      priority_processing_enabled: boolean;
    };
  } | null;
}

export function useAuth() {
  const queryClient = useQueryClient();

  const query = useQuery<AuthState | null>({
    queryKey: ["auth-me"],
    queryFn: async () => {
      try {
        return await api.get<AuthState>("/api/v1/auth/me");
      } catch (err) {
        if (err instanceof ApiClientError && err.status === 401) {
          return null;
        }
        throw err;
      }
    },
    retry: false,
  });

  const logout = async () => {
    await api.post("/api/v1/auth/logout");
    queryClient.setQueryData(["auth-me"], null);
    await queryClient.invalidateQueries({ queryKey: ["auth-me"] });
  };

  return {
    ...query,
    auth: query.data ?? null,
    user: query.data?.user ?? null,
    logout,
    refreshAuth: () => queryClient.invalidateQueries({ queryKey: ["auth-me"] }),
  };
}
