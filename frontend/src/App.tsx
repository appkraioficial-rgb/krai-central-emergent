import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Show, SignIn, SignUp } from "@clerk/react";
import { Toaster } from "sonner";
import ClerkAuthProvider from "@/components/auth/ClerkAuthProvider";
import { LiveProvider } from "@/lib/live";
import Layout from "@/components/Layout";
import AuthShell from "@/components/AuthShell";
import Dashboard from "@/pages/Dashboard";
import Devices from "@/pages/Devices";
import DeviceControl from "@/pages/DeviceControl";
import Chat from "@/pages/Chat";
import Skills from "@/pages/Skills";
import SkillEditor from "@/pages/SkillEditor";
import Teach from "@/pages/Teach";
import Schedules from "@/pages/Schedules";
import RunDetail from "@/pages/RunDetail";
import Activity from "@/pages/Activity";

function Private() {
  return (
    <>
      <Show when="signed-in">
        <LiveProvider>
          <Layout />
        </LiveProvider>
      </Show>
      <Show when="signed-out"><Navigate to="/sign-in" replace /></Show>
    </>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ClerkAuthProvider>
        <Toaster theme="dark" position="top-center" offset={76} richColors closeButton />
        <Routes>
          <Route path="/sign-in/*" element={<AuthShell><SignIn routing="path" path="/sign-in" signUpUrl="/sign-up" withSignUp /></AuthShell>} />
          <Route path="/sign-up/*" element={<AuthShell><SignUp routing="path" path="/sign-up" signInUrl="/sign-in" /></AuthShell>} />
          <Route element={<Private />}>
            <Route path="/" element={<Dashboard />} />
            <Route path="/dispositivos" element={<Devices />} />
            <Route path="/pc/:id" element={<DeviceControl />} />
            <Route path="/chat" element={<Chat />} />
            <Route path="/habilidades" element={<Skills />} />
            <Route path="/habilidades/:id" element={<SkillEditor />} />
            <Route path="/ensenar" element={<Teach />} />
            <Route path="/tareas" element={<Schedules />} />
            <Route path="/ejecuciones/:id" element={<RunDetail />} />
            <Route path="/actividad" element={<Activity />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </ClerkAuthProvider>
    </BrowserRouter>
  );
}
