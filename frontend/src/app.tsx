import type { RouteObject } from "react-router-dom";

import { BehindPage } from "./pages/behind";
import { FilmPage } from "./pages/film";
import { Broken, NotFound } from "./pages/not-found";
import { RunPage } from "./pages/run";
import { ScriptPage } from "./pages/script";
import { StartPage } from "./pages/start";
import { Shell } from "./parts/shell";

export const routes: RouteObject[] = [
  {
    element: <Shell />,
    errorElement: <Broken />,
    children: [
      { path: "/", element: <StartPage /> },
      {
        path: "/runs/:id",
        element: <RunPage />,
        children: [
          { index: true, element: <FilmPage /> },
          { path: "script", element: <ScriptPage /> },
          { path: "behind", element: <BehindPage /> },
        ],
      },
      { path: "*", element: <NotFound /> },
    ],
  },
];
