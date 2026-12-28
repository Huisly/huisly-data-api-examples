/** One page of developments with homes for sale in Amsterdam. Each run costs one credit. */
import { clientFromEnv, type HuislyClient } from "./client.ts";

interface ProjectPage {
	data: {
		slug: string;
		name: string | null;
		sourceUrl: string | null;
		unitTypes: { name: string | null; unitsAvailable: number | null }[];
	}[];
	pagination: { limit: number; nextCursor: string | null };
}

export function projects(client: HuislyClient, cursor?: string): Promise<ProjectPage> {
	return client.get("/data/v1/new-build-projects", {
		placeType: "municipality",
		placeSlug: "amsterdam-gsxxzjaz98rj",
		listingType: "for-sale",
		limit: "20",
		cursor,
	});
}

if (import.meta.main) {
	try {
		const page = await projects(clientFromEnv(), process.argv[2]);
		console.log(JSON.stringify(page, null, 2));
	} catch (error) {
		console.error(error instanceof Error ? error.message : error);
		process.exitCode = 1;
	}
}
