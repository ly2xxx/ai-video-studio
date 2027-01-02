import {
  keepPreviousData,
  QueryClient,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { needsWatching, pollEvery } from "../lib/polling";
import { ApiProblem, request } from "./client";
import type {
  ApproveScript,
  AuditTrail,
  EditScript,
  FilmLinks,
  FilmRun,
  FilmScript,
  ModelChoices,
  RejectScript,
  ResumeScene,
  ReviseScript,
  RunPage,
  RunSteps,
  RunTrace,
  RunView,
} from "./schema";

export type ReviewCommand = ApproveScript | EditScript | RejectScript | ReviseScript;

const PAGE = 20;

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: (failures, error) => failures < 2 && !(error instanceof ApiProblem && error.status < 500),
        staleTime: 1000,
      },
    },
  });
}

/** Milliseconds, or `false` once the studio has refused: it would say the same again, and ask for the token again. */
const unlessRefused = (error: unknown, pause: number | false) =>
  error instanceof ApiProblem && error.status < 500 ? false : pause;

async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  return (await request("GET", path, { signal })).json() as Promise<T>;
}

export function useModels() {
  return useQuery({
    queryKey: ["models"],
    queryFn: ({ signal }) => read<ModelChoices>("/models", signal),
    staleTime: Infinity,
  });
}

export function useRuns() {
  return useInfiniteQuery({
    queryKey: ["runs"],
    queryFn: ({ signal, pageParam }) =>
      read<RunPage>(`/runs?limit=${PAGE}${pageParam && `&before=${encodeURIComponent(pageParam)}`}`, signal),
    initialPageParam: "",
    getNextPageParam: ({ runs }) => (runs.length < PAGE ? undefined : runs.at(-1)?.id),
    refetchInterval: ({ state: { data, error } }) =>
      unlessRefused(error, data?.pages.some((page) => page.runs.some((run) => needsWatching(run.status))) ? 5000 : false),
  });
}

/** `decided` is the version whose review is saved, while the worker hasn't taken it up yet. */
export function useRun(id: string, decided: number | null) {
  return useQuery({
    queryKey: ["run", id],
    queryFn: ({ signal }) => read<RunView>(`/runs/${encodeURIComponent(id)}`, signal),
    refetchInterval: ({ state: { data, error } }) => unlessRefused(error, data ? pollEvery(data.run, decided) : 5000),
  });
}

export function useScript(id: string, version: number | null) {
  return useQuery({
    queryKey: ["script", id, version],
    queryFn: ({ signal }) => read<FilmScript>(`/runs/${encodeURIComponent(id)}/scripts/${version}`, signal),
    enabled: version !== null,
    staleTime: Infinity, // a version never changes
  });
}

/** What happened so far. Clips add to it without a change of the run, so it is read again and again while they do. */
export function useAudit(run: FilmRun) {
  return useQuery({
    queryKey: ["audit", run.id, run.updated_at],
    queryFn: ({ signal }) => read<AuditTrail>(`/runs/${encodeURIComponent(run.id)}/audit`, signal),
    placeholderData: keepPreviousData,
    refetchInterval: ({ state }) => unlessRefused(state.error, needsWatching(run.status) ? 2000 : false),
  });
}

export function useTrace(run: FilmRun, open: boolean) {
  return useQuery({
    queryKey: ["trace", run.id, run.updated_at],
    queryFn: ({ signal }) => read<RunTrace>(`/runs/${encodeURIComponent(run.id)}/trace`, signal),
    enabled: open,
    placeholderData: keepPreviousData,
    refetchInterval: ({ state }) => unlessRefused(state.error, needsWatching(run.status) ? 2000 : false),
  });
}

export function useSteps(run: FilmRun) {
  return useQuery({
    queryKey: ["steps", run.id, run.updated_at],
    queryFn: ({ signal }) => read<RunSteps>(`/runs/${encodeURIComponent(run.id)}/steps`, signal),
    placeholderData: keepPreviousData,
    refetchInterval: ({ state }) => unlessRefused(state.error, needsWatching(run.status) ? 2000 : false),
  });
}

const readFilmLinks = async (id: string, signal: AbortSignal | null = null) =>
  (await request("GET", `/runs/${encodeURIComponent(id)}/film`, { signal })).json() as Promise<FilmLinks>;

export function useFilmLinks(id: string) {
  return useQuery({
    queryKey: ["film", id],
    queryFn: ({ signal }) => readFilmLinks(id, signal),
    staleTime: Infinity, // a new link would start the film again; the player asks for one when its link has run out
    refetchOnWindowFocus: false,
  });
}

/** With a link of its own: the player's may have run out. */
export function useDownload(id: string) {
  return useMutation({
    mutationFn: () => readFilmLinks(id),
    onSuccess: ({ download_url: address }) => {
      const link = document.createElement("a");
      link.href = address;
      link.click();
    },
  });
}

/** Everything is read again, as somebody else. A film that plays keeps its link, or it would start again. */
export function useReadAgain() {
  const client = useQueryClient();
  return () =>
    client.invalidateQueries({ predicate: ({ queryKey, state }) => queryKey[0] !== "film" || state.status === "error" });
}

export function useCaptions(id: string) {
  return useQuery({
    queryKey: ["captions", id],
    queryFn: async ({ signal }) => (await request("GET", `/runs/${encodeURIComponent(id)}/captions`, { signal })).text(),
    staleTime: Infinity,
  });
}

export function useStartRun() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (form: FormData) => (await request("POST", "/runs", { form })).json() as Promise<FilmRun>,
    onSuccess: () => client.invalidateQueries({ queryKey: ["runs"] }),
  });
}

function useCommand<Command>(id: string, send: (command: Command) => Promise<Response>, onDone?: (command: Command) => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSuccess: (_, command) => onDone?.(command), // before the run is read again, which may show the next version already
    // Also after a refusal: it often means that somebody else was quicker.
    onSettled: () => client.invalidateQueries({ queryKey: ["run", id] }),
  });
}

export function useReview(id: string, onSaved: (command: ReviewCommand) => void) {
  const send = (command: ReviewCommand) =>
    request("POST", `/runs/${encodeURIComponent(id)}/review`, { json: command });
  return useCommand(id, send, onSaved);
}

export function useResumeScene(id: string) {
  return useCommand(id, ({ sceneId, ...change }: ResumeScene & { sceneId: string }) =>
    request("POST", `/runs/${encodeURIComponent(id)}/scenes/${encodeURIComponent(sceneId)}/resume`, { json: change }),
  );
}

export function useCancelRun(id: string) {
  return useCommand(id, () => request("POST", `/runs/${encodeURIComponent(id)}/cancel`));
}
