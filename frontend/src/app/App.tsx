import { QueryClientProvider, type QueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate, Outlet, createBrowserRouter, type RouteObject } from "react-router";
import { RouterProvider } from "react-router/dom";
import { globalRoutes, projectRoutes, publicRoutes } from "./registry";
import { ProjectLayout, Shell } from "./Shell";
import { WakeGate } from "./WakeGate";
import { NotFound } from "../components/NotFound";
import { Empty } from "../components/states";
import { getSession, subscribeSession } from "../lib/session";

function Root() {
  return (
    <WakeGate>
      <Outlet />
    </WakeGate>
  );
}

function PageError() {
  return (
    <main className="centered">
      <Empty title="This page stopped working">
        <button type="button" className="button" onClick={() => window.location.reload()}>
          Reload
        </button>
      </Empty>
    </main>
  );
}

const notFound: RouteObject = { path: "*", element: <NotFound title="Page not found" /> };

export const routes: RouteObject[] = [
  {
    element: <Root />,
    errorElement: <PageError />,
    children: [
      ...publicRoutes,
      {
        element: <Shell />,
        children: [
          { index: true, element: <Navigate to="/projects?open=last" replace /> },
          ...globalRoutes,
          {
            path: "p/:projectSlug",
            element: <ProjectLayout />,
            children: [
              { index: true, element: <Navigate to="members" replace /> },
              ...projectRoutes,
              notFound,
            ],
          },
          notFound,
        ],
      },
    ],
  },
];

interface AppProps {
  queryClient: QueryClient;
  router: ReturnType<typeof createBrowserRouter>;
}

export function App({ queryClient, router }: AppProps) {
  useEffect(
    // Nothing one user loaded may be left for the next one.
    () =>
      subscribeSession(() => {
        if (!getSession()) queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== "health" });
      }),
    [queryClient],
  );
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}
