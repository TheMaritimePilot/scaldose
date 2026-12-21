// SCALDOSE Worker: serves the static site from public/ and answers /api/claude.
import { handleClaude, json } from "./claude.js";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/claude") {
      if (request.method !== "POST") return json({ error: "Gebruik POST." }, 405);
      return handleClaude(request, env);
    }
    return env.ASSETS.fetch(request);
  },
};
