import { Navigate, Outlet, useParams } from "react-router";
import { methodSchema } from "../domain/schemas";
import { SessionProvider } from "../session/SessionProvider";
import { AppShell } from "./AppShell";

/** Корень экрана методологии: проверяет параметр адреса и поднимает проверку. */
export function MethodLayout() {
  const method = methodSchema.safeParse(useParams().method);
  if (!method.success || method.data !== "current") return <Navigate to="/current" replace />;
  return (
    <SessionProvider key={method.data} method={method.data}>
      <AppShell>
        <Outlet />
      </AppShell>
    </SessionProvider>
  );
}
