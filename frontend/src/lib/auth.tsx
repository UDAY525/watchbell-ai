import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { z } from "zod";
import { apiRequest, setAccessToken, silentRefresh } from "./api";
import {
  AuthConfigSchema,
  AuthResponseSchema,
  UserProfileSchema,
  type AuthConfig,
  type UserProfile,
} from "./schemas";

interface AuthContextValue {
  user: UserProfile | null;
  authConfig: AuthConfig | null;
  loading: boolean;
  setSessionFromAuth: (accessToken: string, profile: UserProfile) => void;
  setUserProfile: (profile: UserProfile) => void;
  loginWithGoogleDev: (email: string, displayName: string) => Promise<void>;
  loginWithGoogleToken: (idToken: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authConfig, setAuthConfig] = useState<AuthConfig | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    const profile = await apiRequest("/api/v1/users/me", UserProfileSchema);
    setUser(profile);
  }, []);

  const setSessionFromAuth = useCallback((accessToken: string, profile: UserProfile) => {
    setAccessToken(accessToken);
    setUser(profile);
  }, []);

  const setUserProfile = useCallback((profile: UserProfile) => {
    setUser(profile);
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const cfg = await apiRequest("/api/v1/auth/config", AuthConfigSchema, {
          skipAuth: true,
          retryOn401: false,
        });
        if (active) setAuthConfig(cfg);
      } catch {
        // ignore config fetch error
      }
      const token = await silentRefresh();
      if (!active) return;
      if (token) {
        try {
          const profile = await apiRequest("/api/v1/users/me", UserProfileSchema);
          if (active) setUser(profile);
        } catch {
          setAccessToken(null);
          if (active) setUser(null);
        }
      }
      if (active) setLoading(false);
    })();
    return () => {
      active = false;
    };
  }, []);

  const loginWithGoogleDev = useCallback(async (email: string, displayName: string) => {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
    const data = await apiRequest("/api/v1/auth/google/dev", AuthResponseSchema, {
      method: "POST",
      body: { email, display_name: displayName, timezone: tz },
      skipAuth: true,
    });
    setAccessToken(data.access_token);
    setUser(data.user);
  }, []);

  const loginWithGoogleToken = useCallback(async (idToken: string) => {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
    const data = await apiRequest("/api/v1/auth/google", AuthResponseSchema, {
      method: "POST",
      body: { id_token: idToken, timezone: tz },
      skipAuth: true,
    });
    setAccessToken(data.access_token);
    setUser(data.user);
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiRequest("/api/v1/auth/logout", z.void().optional(), {
        method: "POST",
        skipAuth: true,
      });
    } catch {
      // ignore logout error
    }
    setAccessToken(null);
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({
      user,
      authConfig,
      loading,
      setSessionFromAuth,
      setUserProfile,
      loginWithGoogleDev,
      loginWithGoogleToken,
      logout,
      refreshUser,
    }),
    [
      user,
      authConfig,
      loading,
      setSessionFromAuth,
      setUserProfile,
      loginWithGoogleDev,
      loginWithGoogleToken,
      logout,
      refreshUser,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
