import type { RouteObject } from "react-router-dom";

import { Broken, NotFound } from "./pages/not-found";
import { StartPage } from "./pages/start";
import { Shell } from "./parts/shell";

export const routes: RouteObject[] = [
  {
    element: <Shell />,
    errorElement: <Broken />,
    children: [
      { path: "/", element: <StartPage /> },
      { path: "*", element: <NotFound /> },
    ],
  },
];
