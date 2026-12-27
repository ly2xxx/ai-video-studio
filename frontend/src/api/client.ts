import { identity } from "./identity";
import type { ApiError } from "./schema";

/** The studio understood the request and refused it, or failed. `code` is one of the API's own. */
export class ApiProblem extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly field: string | null = null,
  ) {
    super(message);
    this.name = "ApiProblem";
  }
}

/** No answer came at all, or one that isn't the studio's. */
export class Unreachable extends Error {
  constructor(options?: ErrorOptions) {
    super("the studio doesn't answer", options);
    this.name = "Unreachable";
  }
}

interface Options {
  readonly json?: unknown;
  readonly form?: FormData;
  readonly signal?: AbortSignal | null;
}

export async function request(method: "GET" | "POST", path: string, options: Options = {}): Promise<Response> {
  const { name, token } = identity.get();
  const headers = new Headers();
  if (name) headers.set("X-Studio-Actor", encodeURIComponent(name));
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let body: BodyInit | null = options.form ?? null;
  if (options.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.json);
  }
  let answer: Response;
  try {
    // oxlint-disable-next-line unicorn/no-invalid-fetch-options -- a GET has no body
    answer = await fetch(`/api${path}`, { method, headers, body, signal: options.signal ?? null });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new Unreachable({ cause: error });
  }
  if (answer.ok) return answer;
  const problem = await readProblem(answer);
  if (problem instanceof ApiProblem && problem.status === 401) identity.askForToken();
  throw problem;
}

async function readProblem(answer: Response): Promise<ApiProblem | Unreachable> {
  try {
    const error = (await answer.json()) as ApiError;
    if (typeof error.code === "string") return new ApiProblem(answer.status, error.code, error.message, error.field);
  } catch {
    // A proxy in between answers with a page of its own.
  }
  return new Unreachable();
}
