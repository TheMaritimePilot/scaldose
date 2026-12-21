// SCALDOSE: Claude for the AI advisor, the best-deployment button and the plan review.
// Cloudflare Pages Function at /api/claude. The browser runs the simulator tools itself and sends the
// conversation here; this function adds the model settings and the owner's API key.
// Settings (Cloudflare Pages > Settings > Variables and Secrets):
//   ANTHROPIC_API_KEY  secret, required
//   ACCESS_CODE        secret, required: the code testers type once in the browser
//   DAILY_LIMIT        optional, calls per day for everyone together (default 300); needs a KV binding named LIMITS
//   MODEL              optional, default claude-opus-5-5
//   EFFORT             optional, low | medium | high, default medium
import Anthropic from "@anthropic-ai/sdk";

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { "content-type": "application/json" } });

export async function onRequestPost({ request, env }) {
  if (!env.ANTHROPIC_API_KEY || !env.ACCESS_CODE) return json({ error: "Server niet ingesteld (API-sleutel of toegangscode ontbreekt)." }, 500);
  if ((request.headers.get("x-access-code") || "") !== env.ACCESS_CODE) return json({ error: "Verkeerde toegangscode." }, 401);

  const raw = await request.text();
  if (raw.length > 600_000) return json({ error: "Aanvraag te groot." }, 413);
  let body;
  try { body = JSON.parse(raw); } catch { return json({ error: "Ongeldige aanvraag." }, 400); }
  const { messages, tools } = body || {};
  if (!Array.isArray(messages) || !messages.length || messages.length > 80) return json({ error: "Ongeldige aanvraag." }, 400);
  if (tools != null && (!Array.isArray(tools) || tools.length > 12)) return json({ error: "Ongeldige aanvraag." }, 400);

  // optional shared daily cap, so a leaked code cannot run up the bill
  if (env.LIMITS) {
    const day = new Date().toISOString().slice(0, 10), key = "calls:" + day;
    const n = parseInt((await env.LIMITS.get(key)) || "0", 10);
    if (n >= parseInt(env.DAILY_LIMIT || "300", 10)) return json({ error: "Daglimiet bereikt." }, 429);
    await env.LIMITS.put(key, String(n + 1), { expirationTtl: 172800 });
  }

  const client = new Anthropic({ apiKey: env.ANTHROPIC_API_KEY });
  try {
    const params = {
      model: env.MODEL || "claude-opus-5-5",
      max_tokens: 8000,
      thinking: { type: "adaptive" },
      output_config: { effort: env.EFFORT || "medium" },
      cache_control: { type: "ephemeral" },
      messages,
      betas: ["server-side-fallback-2026-07-01"],
      fallbacks: "default", // on a policy decline the API retries on a fallback model within the same call
    };
    if (tools && tools.length) params.tools = tools;
    const res = await client.beta.messages.create(params);
    return json({ content: res.content, stop_reason: res.stop_reason, model: res.model, usage: res.usage });
  } catch (e) {
    const status = e?.status || 502;
    if (status === 429) return json({ error: "Te veel aanvragen bij Claude." }, 429);
    return json({ error: e?.error?.error?.message || e?.message || "Claude gaf een fout." }, status >= 400 && status < 600 ? status : 502);
  }
}

export const onRequest = () => json({ error: "Gebruik POST." }, 405);
