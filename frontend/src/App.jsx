import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Signup from "./pages/Signup";
import VerifyOTP from "./pages/VerifyOTP";
import ForgotPassword from "./pages/ForgotPassword";
import Dashboard from "./pages/Dashboard";
import Organizations from "./pages/Organizations";
import Goals from "./pages/Goals";
import Projects from "./pages/Projects";
import Backlog from "./pages/Backlog";
import Tasks from "./pages/Tasks";
import Messages from "./pages/Messages";
import CalendarPage from "./pages/CalendarPage";
import Track from "./pages/Track";

function AuthGate({ requireAuth = true, children }) {
  const { user, loading } = useAuth();
  if (loading) return <div style={{ padding: "2rem" }}>Loading...</div>;
  if (requireAuth && !user) return <Navigate to="/login" replace />;
  if (!requireAuth && user) return <Navigate to="/organizations" replace />;
  return children;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<AuthGate requireAuth={false}><Login /></AuthGate>} />
          <Route path="/signup" element={<AuthGate requireAuth={false}><Signup /></AuthGate>} />
          <Route path="/verify-otp" element={<AuthGate requireAuth={false}><VerifyOTP /></AuthGate>} />
          <Route path="/forgot-password" element={<AuthGate requireAuth={false}><ForgotPassword /></AuthGate>} />
          <Route path="/organizations" element={<AuthGate><Organizations /></AuthGate>} />

          <Route path="/" element={<AuthGate><Layout /></AuthGate>}>
            <Route index element={<Navigate to="/organizations" replace />} />
            <Route path="dashboard" element={<Dashboard />} />
            <Route path="projects" element={<Projects />} />
            <Route path="backlog" element={<Backlog />} />
            <Route path="goals" element={<Goals />} />
            <Route path="tasks" element={<Tasks />} />
            <Route path="messages" element={<Messages />} />
            <Route path="calendar" element={<CalendarPage />} />
            <Route path="track" element={<Track />} />
          </Route>

          <Route path="*" element={<Navigate to="/organizations" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}
