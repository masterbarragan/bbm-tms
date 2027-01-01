import { expireSession, getSession } from "./session";

export const API_URL = import.meta.env.VITE_API_URL as string;

export interface FieldError {
  field: string;
  message: string;
}

/** Any failed call. `status` is 0 when no answer came back at all. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: FieldError[];

  constructor(status: number, code: string, message: string, details: FieldError[] = []) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }

  /** The server is asleep, starting or restarting, so trying again can help. */
  get isTemporary(): boolean {
    return [0, 502, 503, 504].includes(this.status);
  }
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  /** Further ones, such as an `Idempotency-Key`. */
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await send(path, options);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

/** For an answer that is a file. */
export async function requestFile(path: string, options: RequestOptions = {}): Promise<Blob> {
  return (await send(path, options)).blob();
}

async function send(path: string, options: RequestOptions): Promise<Response> {
  const token = getSession()?.token;
  const headers: Record<string, string> = { ...options.headers };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(API_URL + path, {
      method: options.method ?? "GET",
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    });
  } catch (error) {
    const signal = options.signal;
    const timedOut = (signal?.reason as Error | undefined)?.name === "TimeoutError";
    if (signal?.aborted && !timedOut) throw error;
    throw new ApiError(0, timedOut ? "timeout" : "unreachable", "The server did not answer. Check your connection and try again.");
  }

  if (response.ok) return response;

  const error = await toApiError(response);
  if (response.status === 401 && token) expireSession(token, (options.method ?? "GET") !== "GET");
  throw error;
}

async function toApiError(response: Response): Promise<ApiError> {
  try {
    const { error } = (await response.json()) as {
      error: { code: string; message: string; details: FieldError[] };
    };
    return new ApiError(response.status, error.code, error.message, error.details);
  } catch {
    // Not our error format, such as a gateway page while the server starts.
    return new ApiError(response.status, "http_error", "The server is not ready. Try again in a moment.");
  }
}
