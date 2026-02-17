import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import AppLayout from "./components/layout/AppLayout";
import Dashboard from "./pages/Dashboard";
import Leads from "./pages/Leads";
import Pipeline from "./pages/Pipeline";
import Appointments from "./pages/Appointments";
import Demo from "./pages/Demo";
import Conversations from "./pages/Conversations";
import Profile from "./pages/Profile";
import FollowUps from "./pages/FollowUps";
import Settings from "./pages/Settings";
import NotFound from "./pages/NotFound";
import ErrorBoundary from "./components/ErrorBoundary";

const queryClient = new QueryClient();

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <BrowserRouter>
        <Routes>
          <Route element={<AppLayout />}>
            <Route path="/" element={<Dashboard />} />
            <Route
              path="/leads"
              element={
                <ErrorBoundary fallback={<div className="flex items-center justify-center py-20 text-destructive">⚠️ Request failed on /api/leads — check backend connection.</div>}>
                  <Leads />
                </ErrorBoundary>
              }
            />
            <Route
              path="/pipeline"
              element={
                <ErrorBoundary fallback={<div className="flex items-center justify-center py-20 text-muted-foreground">⚠️ Could not load pipeline data.</div>}>
                  <Pipeline />
                </ErrorBoundary>
              }
            />
            <Route path="/appointments" element={<Appointments />} />
            <Route path="/conversations" element={<Conversations />} />
            <Route path="/demo" element={<Demo />} />
            <Route path="/follow-ups" element={<FollowUps />} />
            <Route path="/profile" element={<Profile />} />
            <Route path="/settings" element={<Settings />} />
          </Route>
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
