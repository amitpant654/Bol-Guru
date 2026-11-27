import { fetchHealth } from "@/lib/health";
import { StatusView } from "./status-view";

// Render on every request so the page always reflects live health.
export const dynamic = "force-dynamic";

export default async function Home() {
  return <StatusView result={await fetchHealth()} />;
}
