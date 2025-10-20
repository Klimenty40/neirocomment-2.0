export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const channel = url.searchParams.get("c");
    const postId = url.searchParams.get("p");
    const variantId = url.searchParams.get("v");
    if (!channel || !postId) {
      return new Response("Missing parameters", { status: 400 });
    }
    const target = `https://t.me/${channel}/${postId}`;
    const meta = await buildMeta(request, channel, postId, variantId);
    if (env.CLICKS && typeof env.CLICKS.put === "function") {
      const key = `click:${Date.now()}:${variantId || "anon"}`;
      ctx.waitUntil(env.CLICKS.put(key, JSON.stringify(meta)));
    }
    return Response.redirect(target, 302);
  },
};

async function buildMeta(request, channel, postId, variantId) {
  const headers = request.headers;
  const ip = headers.get("cf-connecting-ip") || "";
  const ua = headers.get("user-agent") || "";
  const country = headers.get("cf-ipcountry") || "";
  const hash = ip ? await sha256(ip) : null;
  return {
    channel,
    postId,
    variantId,
    ua,
    country,
    hash,
    ts: new Date().toISOString(),
  };
}

async function sha256(input) {
  const encoder = new TextEncoder();
  const data = encoder.encode(input);
  const digest = await crypto.subtle.digest("SHA-256", data);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
