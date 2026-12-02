// Local-only guard in front of FreeLLMAPI. Tailscale Funnel reaches this port,
// but only /v1 is proxied; the dashboard on 31415 stays private.
//
//   $env:RELAY_SECRET = "<32+ random chars>"
//   node scripts/freellmapi-proxy.mjs
import http from "node:http";
import crypto from "node:crypto";

const PORT = Number(process.env.PORT || 31416);
const TARGET = new URL(process.env.TARGET || "http://127.0.0.1:31415");
const SECRET = (process.env.RELAY_SECRET || "").trim();
const MAX_BODY = 25 * 1024 * 1024;
const TIMEOUT_MS = 60_000;
const ALLOWED = new Map([
  ["/v1/chat/completions", "POST"],
  ["/v1/audio/transcriptions", "POST"],
  ["/v1/models", "GET"],
]);

const LOOPBACK = new Set(["127.0.0.1", "localhost", "::1"]);
if (!LOOPBACK.has(TARGET.hostname)) {
  console.error("[freellmapi-proxy] TARGET must point to this machine");
  process.exit(1);
}
if (SECRET.length < 24) {
  console.error("[freellmapi-proxy] RELAY_SECRET must be at least 24 characters");
  process.exit(1);
}

function authorized(req) {
  const got = req.headers["x-relay-secret"];
  if (typeof got !== "string" || got.length !== SECRET.length) return false;
  return crypto.timingSafeEqual(Buffer.from(got), Buffer.from(SECRET));
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    req.on("data", (chunk) => {
      size += chunk.length;
      if (size > MAX_BODY) {
        const err = new Error("payload too large");
        err.status = 413;
        reject(err);
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on("end", () => resolve(Buffer.concat(chunks)));
    req.on("error", reject);
  });
}

function reply(res, status, text) {
  res.writeHead(status, { "content-type": "text/plain; charset=utf-8", "x-content-type-options": "nosniff" });
  res.end(text);
}

function forward(req, res, body) {
  const headers = { ...req.headers };
  delete headers.host;
  delete headers["x-relay-secret"];
  delete headers["content-length"];
  if (body.length || req.method !== "GET") headers["content-length"] = String(body.length);

  const upstream = http.request(
    {
      hostname: TARGET.hostname,
      port: TARGET.port || 80,
      path: req.url,
      method: req.method,
      headers,
    },
    (upstreamRes) => {
      res.writeHead(upstreamRes.statusCode || 502, {
        "content-type": upstreamRes.headers["content-type"] || "application/json",
        "cache-control": "no-store",
        "x-content-type-options": "nosniff",
      });
      upstreamRes.pipe(res);
      upstreamRes.on("end", () => {
        console.log(`[freellmapi-proxy] ${req.method} ${req.url?.split("?")[0]} -> ${upstreamRes.statusCode}`);
      });
    },
  );

  upstream.setTimeout(TIMEOUT_MS, () => {
    upstream.destroy(new Error("upstream timeout"));
    if (!res.headersSent) reply(res, 504, "upstream timeout");
  });
  upstream.on("error", (err) => {
    console.error("[freellmapi-proxy] upstream error", err.message);
    if (!res.headersSent) reply(res, 502, "upstream unavailable");
    else res.destroy();
  });
  res.on("close", () => upstream.destroy());
  upstream.end(body);
}

const server = http.createServer((req, res) => {
  const path = new URL(req.url || "/", "http://127.0.0.1").pathname;
  console.log(`[freellmapi-proxy] request ${req.method} ${path} len=${req.headers["content-length"] ?? "-"} te=${req.headers["transfer-encoding"] ?? "-"}`);
  if (!path.startsWith("/v1/")) return reply(res, 404, "not found");
  const method = ALLOWED.get(path);
  if (!method || method !== req.method) return reply(res, 404, "not found");
  if (!authorized(req)) return reply(res, 401, "unauthorized");

  readBody(req)
    .then((body) => {
      console.log(`[freellmapi-proxy] body ${path} bytes=${body.length}`);
      forward(req, res, body);
    })
    .catch((err) => {
      const status = err.status === 413 ? 413 : 400;
      reply(res, status, status === 413 ? "payload too large" : "bad request");
    });
});

server.on("clientError", (_err, socket) => {
  socket.end("HTTP/1.1 400 Bad Request\r\n\r\n");
});

server.listen(PORT, "127.0.0.1", () => {
  console.log(`[freellmapi-proxy] listening on http://127.0.0.1:${PORT} -> ${TARGET.origin}`);
});

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => server.close(() => process.exit(0)));
}
