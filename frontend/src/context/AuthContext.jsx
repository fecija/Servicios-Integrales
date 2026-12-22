import { createContext, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";

const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!localStorage.getItem("gi_token")) {
      setLoading(false);
      return;
    }
    api.get("/auth/me").then((r) => setUser(r.data)).catch(() => localStorage.removeItem("gi_token")).finally(() => setLoading(false));
  }, []);

  const signIn = (token, u) => {
    localStorage.setItem("gi_token", token);
    setUser(u);
  };
  const signOut = () => {
    localStorage.removeItem("gi_token");
    setUser(null);
  };
  const canWrite = user && ["admin", "editor"].includes(user.rol);
  const isAdmin = user?.rol === "admin";
  return <AuthCtx.Provider value={{ user, loading, signIn, signOut, canWrite, isAdmin }}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);
