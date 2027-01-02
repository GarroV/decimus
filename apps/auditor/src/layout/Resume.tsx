import { Navigate, useLocation } from "react-router";
import { StartScreen } from "../features/start/StartScreen";
import { useSession } from "../session/SessionProvider";
import { paths } from "../shared/paths";

/** Корень методологии: нет проверки — старт, есть — возврат на то место, где остановились. */
export function Resume() {
  const { method, state,completion } = useSession();
  const run = state.run;
  if(completion.context&&completion.context.phase!=="open"&&completion.context.phase!=="completed")return <Navigate to={paths.review(method)} replace/>;
  if (!run) return <StartScreen />;
  if (run.saved) return <Navigate to={paths.report(method)} replace />;
  if (state.draft) return <Navigate to={paths.edit(method)} replace />;
  if (run.screen === "review") return <Navigate to={paths.review(method)} replace />;
  return <Navigate to={paths.walk(method, { zone: run.zone, tab: run.tab })} replace />;
}

/** Экраны проверки недоступны без неё; завершённая проверка открывается только как отчёт. */
export function RequireRun({ children, allowSaved = false }: { children: React.ReactNode; allowSaved?: boolean }) {
  const { method, state,completion } = useSession();const location=useLocation();
  if (!state.run) return <Navigate to={paths.start(method)} replace />;
  if(!allowSaved&&completion.context&&!["open","completed"].includes(completion.context.phase)&&!location.pathname.endsWith("/review")&&!(completion.context.phase==="conflict"&&location.pathname.endsWith("/capture")))return <Navigate to={paths.review(method)} replace/>;
  if (state.run.saved && !allowSaved) return <Navigate to={paths.report(method)} replace />;
  return children;
}
