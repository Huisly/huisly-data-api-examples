/**
 * A small client for the Huisly Data API: the `X-API-Key` header, JSON in and out, typed errors,
 * and a retry when the API asks for one (429 with `Retry-After`, or a 5xx). Neither is charged.
 * Reference: https://docs.huisly.nl/#description/errors
 */
import { setTimeout as sleep } from "node:timers/promises";

export const DEFAULT_BASE_URL = "https://api.huisly.nl";
/** Name your client: it helps Huisly support find your requests. */
export const USER_AGENT = "huisly-data-api-examples/0.1 (node)";

/** An error response: `{ "error": { "code", "message", "details"? } }`. Branch on `code`. */
export class HuislyApiError extends Error {
	override readonly name = "HuislyApiError";
	readonly status: number;
	readonly code: string;
	readonly details: unknown;
	/** The `X-Request-Id` header. Quote it to Huisly support. */
	readonly requestId: string | null;

	constructor(status: number, code: string, message: string, details: unknown, requestId: string | null) {
		super(`${status} ${code}: ${message}`);
		this.status = status;
		this.code = code;
		this.details = details;
		this.requestId = requestId;
	}
}

export interface ClientOptions {
	apiKey: string;
	baseUrl?: string;
	/** Retries after a 429 or a 5xx. Default 2. */
	maxRetries?: number;
	/** Longest wait between attempts, in seconds. Default 30. */
	maxWaitSeconds?: number;
	fetch?: typeof fetch;
	wait?: (milliseconds: number) => Promise<unknown>;
}

export interface HuislyClient {
	get<T>(path: string, query?: Record<string, string | undefined>): Promise<T>;
	post<T>(path: string, body: unknown): Promise<T>;
}

/** The API key from `HUISLY_API_KEY`. Keep keys on servers; never ship one to a browser. */
export function apiKeyFromEnv(env: NodeJS.ProcessEnv = process.env): string {
	const key = env["HUISLY_API_KEY"]?.trim();
	if (!key) {
		throw new Error("Set HUISLY_API_KEY to your API key (create one at https://www.huisly.nl/business).");
	}
	return key;
}

/** A client from `HUISLY_API_KEY`, and `HUISLY_API_BASE_URL` when set (the tests point it at a mock). */
export function clientFromEnv(env: NodeJS.ProcessEnv = process.env): HuislyClient {
	const baseUrl = env["HUISLY_API_BASE_URL"]?.trim();
	return createClient({ apiKey: apiKeyFromEnv(env), ...(baseUrl ? { baseUrl } : {}) });
}

export function createClient(options: ClientOptions): HuislyClient {
	const baseUrl = (options.baseUrl ?? DEFAULT_BASE_URL).replace(/\/+$/, "");
	const maxRetries = options.maxRetries ?? 2;
	const maxWaitSeconds = options.maxWaitSeconds ?? 30;
	const doFetch = options.fetch ?? fetch;
	const wait = options.wait ?? sleep;

	async function request<T>(method: "GET" | "POST", path: string, init: RequestInit): Promise<T> {
		for (let attempt = 0; ; attempt++) {
			const response = await doFetch(`${baseUrl}${path}`, {
				...init,
				method,
				redirect: "manual",
				headers: {
					"X-API-Key": options.apiKey,
					Accept: "application/json",
					"User-Agent": USER_AGENT,
					...(init.body === undefined ? {} : { "Content-Type": "application/json" }),
				},
				signal: AbortSignal.timeout(30_000),
			});
			if (response.ok) {
				return (await response.json()) as T;
			}
			const error = await toError(response);
			const retryable = response.status === 429 || response.status >= 500;
			if (!retryable || attempt >= maxRetries) {
				throw error;
			}
			const seconds = retryAfterSeconds(response.headers.get("retry-after")) ?? 2 ** attempt;
			if (seconds > maxWaitSeconds) throw error;
			await wait(seconds * 1000);
		}
	}

	return {
		get(path, query = {}) {
			const params = new URLSearchParams();
			for (const [name, value] of Object.entries(query)) {
				if (value !== undefined) params.set(name, value);
			}
			const search = params.size > 0 ? `?${params}` : "";
			return request("GET", `${path}${search}`, {});
		},
		post(path, body) {
			return request("POST", path, { body: JSON.stringify(body) });
		},
	};
}

/** `Retry-After` in seconds, or null. The API sends whole seconds. */
export function retryAfterSeconds(header: string | null): number | null {
	if (header === null || !/^\d+$/.test(header.trim())) return null;
	return Number(header);
}

async function toError(response: Response): Promise<HuislyApiError> {
	const requestId = response.headers.get("x-request-id");
	const text = await response.text();
	try {
		const body = JSON.parse(text) as {
			error?: { code?: unknown; message?: unknown; details?: unknown };
		};
		const { code, message, details } = body.error ?? {};
		if (typeof code === "string") {
			return new HuislyApiError(response.status, code, String(message ?? ""), details, requestId);
		}
	} catch {
		// Not JSON: a proxy or load balancer answered. Fall through.
	}
	return new HuislyApiError(response.status, "unexpected_response", text.slice(0, 200), undefined, requestId);
}
