import type { RouteObject } from "react-router-dom";

import { FilmPage } from "./pages/film";
import { Broken, NotFound } from "./pages/not-found";
import { RunPage } from "./pages/run";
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
        ],
      },
      { path: "*", element: <NotFound /> },
    ],
  },
];
