import "@/App.css";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ThemeProvider } from "next-themes";
import { Toaster } from "@/components/ui/sonner";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { QuickAddProvider } from "@/context/QuickAddContext";
import AppShell from "@/components/layout/AppShell";
import Login from "@/pages/Login";
import Dashboard from "@/pages/Dashboard";
import EntityList from "@/pages/EntityList";
import EntityDetail from "@/pages/EntityDetail";
import Pipeline from "@/pages/Pipeline";
import Commissions from "@/pages/Commissions";
import FollowUps from "@/pages/FollowUps";
import Research from "@/pages/Research";
import ResearchLibrary from "@/pages/ResearchLibrary";
import Settings from "@/pages/Settings";
import ComingSoon from "@/pages/ComingSoon";

const ENTITY_KEYS = ["partners", "companies", "contacts", "opportunities"];

function Protected({ children }) {
  const { user } = useAuth();
  if (user === null) return <div className="min-h-screen grid place-items-center text-sm text-muted-foreground" data-testid="auth-loading">Loading LendDesk…</div>;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

function App() {
  return (
    <ThemeProvider attribute="class" defaultTheme="system" enableSystem>
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route element={<Protected><QuickAddProvider><AppShell /></QuickAddProvider></Protected>}>
              <Route index element={<Dashboard />} />
              <Route path="followups" element={<FollowUps />} />
              {ENTITY_KEYS.map((k) => (
                <Route key={k} path={k}>
                  <Route index element={<EntityList key={k} entityKey={k} />} />
                  <Route path=":id" element={<EntityDetail key={k} entityKey={k} />} />
                </Route>
              ))}
              <Route path="pipeline" element={<Pipeline />} />
              <Route path="commissions" element={<Commissions />} />
              <Route path="research" element={<Research />} />
              <Route path="research/library" element={<ResearchLibrary />} />
              <Route path="outreach" element={<ComingSoon page="outreach" />} />
              <Route path="lenders" element={<ComingSoon page="lenders" />} />
              <Route path="reports" element={<ComingSoon page="reports" />} />
              <Route path="settings" element={<Settings />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </AuthProvider>
      </BrowserRouter>
      <Toaster position="top-right" richColors />
    </ThemeProvider>
  );
}

export default App;
