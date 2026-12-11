import { readFileSync } from "node:fs";
import { createServer, type IncomingHttpHeaders } from "node:http";
import type { AddressInfo } from "node:net";

const FIXTURES = new URL("../../fixtures/", import.meta.url);

export function fixture<T = unknown>(name: string): T {
	return JSON.parse(readFileSync(new URL(`${name}.json`, FIXTURES), "utf8")) as T;
}

export interface Reply {
	status?: number;
	body: unknown;
	headers?: Record<string, string>;
}

export interface RecordedRequest {
	method: string;
	url: URL;
	headers: IncomingHttpHeaders;
	body: unknown;
}

/** A local stand-in for the API that answers with the queued replies, in order. */
export async function mockApi(replies: Reply[]) {
	const requests: RecordedRequest[] = [];
	const queue = [...replies];
	const server = createServer(async (request, response) => {
		let text = "";
		for await (const chunk of request) text += chunk;
		requests.push({
			method: request.method ?? "",
			url: new URL(request.url ?? "/", "http://localhost"),
			headers: request.headers,
			body: text ? JSON.parse(text) : undefined,
		});
		const reply = queue.shift();
		if (reply === undefined) {
			response.writeHead(599).end("no reply queued");
			return;
		}
		const body = typeof reply.body === "string" ? reply.body : JSON.stringify(reply.body);
		response
			.writeHead(reply.status ?? 200, { "Content-Type": "application/json", ...reply.headers })
			.end(body);
	});
	await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
	const { port } = server.address() as AddressInfo;
	return {
		baseUrl: `http://127.0.0.1:${port}`,
		requests,
		remaining: () => queue.length,
		[Symbol.asyncDispose]: () => new Promise<void>((resolve) => server.close(() => resolve())),
	};
}
