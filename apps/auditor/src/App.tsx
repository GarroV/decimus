import { lazy, Suspense } from "react";
import { routerBase } from "./shared/miniHost";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import { EditorScreen } from "./features/walk/EditorScreen";
import { PhotoScreen } from "./features/walk/PhotoScreen";
import { ReportScreen } from "./features/report/ReportScreen";
import { ReviewScreen } from "./features/review/ReviewScreen";
import { WalkScreen } from "./features/walk/WalkScreen";
import { useI18n, I18nProvider } from "./i18n";
import { MethodLayout } from "./layout/MethodLayout";
import { RequireRun, Resume } from "./layout/Resume";

const CaptureScreen = lazy(() => import("./features/capture/CaptureScreen").then(m => ({default:m.CaptureScreen})));
function CaptureRoute() { const {t}=useI18n(); return <Suspense fallback={<p role="status">{t("capture.loading")}</p>}><CaptureScreen/></Suspense>; }

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <I18nProvider>
        <BrowserRouter basename={routerBase}>
          <Routes>
            <Route index element={<Navigate to="/current" replace />} />
            <Route path=":method" element={<MethodLayout />}>
              <Route index element={<Resume />} />
              <Route path="walk" element={<RequireRun><WalkScreen /></RequireRun>} />
              <Route path="walk/:zone" element={<RequireRun><WalkScreen /></RequireRun>} />
              <Route path="review" element={<RequireRun><ReviewScreen /></RequireRun>} />
              <Route path="report" element={<RequireRun allowSaved><ReportScreen /></RequireRun>} />
              <Route path="capture" element={<RequireRun><CaptureRoute /></RequireRun>} />
              <Route path="edit" element={<RequireRun><EditorScreen /></RequireRun>} />
              <Route path="photo/:recordId/:photoId" element={<RequireRun allowSaved><PhotoScreen /></RequireRun>} />
              <Route path="*" element={<Navigate to=".." replace />} />
            </Route>
            <Route path="*" element={<Navigate to="/current" replace />} />
          </Routes>
        </BrowserRouter>
      </I18nProvider>
    </QueryClientProvider>
  );
}
