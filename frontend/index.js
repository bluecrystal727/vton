const http = require("node:http");
const https = require("node:https");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { Transform } = require("node:stream");
const { loadEnvConfig } = require("@next/env");

const MAX_UPLOAD_BYTES = 64 * 1024 * 1024;
const UPSTREAM_HOST = "127.0.0.1";
const HOP_HEADERS = [
  "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
  "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade",
];

function portFrom(name, defaultPort) {
  const port = Number(process.env[name] || defaultPort);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error(name + " must be a valid port number.");
  }
  return port;
}

function forwardedHeaders(headers) {
  const connectionHeaders = String(headers.connection || "").toLowerCase().split(",").map((name) => name.trim());
  const excluded = new Set([...HOP_HEADERS, ...connectionHeaders]);
  return Object.fromEntries(Object.entries(headers).filter(([name]) => !excluded.has(name)));
}

function sendError(response, status, detail) {
  if (response.headersSent || response.destroyed) return;
  response.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store" });
  response.end(JSON.stringify({ detail }));
}

function rejectUpload(request, response) {
  response.setHeader("Connection", "close");
  sendError(response, 413, "Uploads must be 64 MB or smaller in total.");
  request.resume();
}

function proxyApi(request, response, apiPort, protocol) {
  if (Number(request.headers["content-length"]) > MAX_UPLOAD_BYTES) {
    rejectUpload(request, response);
    return;
  }

  const headers = forwardedHeaders(request.headers);
  for (const name of Object.keys(headers)) {
    if (name === "forwarded" || name === "x-real-ip" || name.startsWith("x-forwarded-")) delete headers[name];
  }
  headers.host = UPSTREAM_HOST + ":" + apiPort;
  headers["x-forwarded-for"] = request.socket.remoteAddress;
  headers["x-forwarded-proto"] = protocol;

  const upstream = http.request({
    hostname: UPSTREAM_HOST, port: apiPort, method: request.method, path: request.url, headers,
  }, (reply) => {
    if (response.writableEnded || response.destroyed) {
      reply.resume();
      return;
    }
    response.writeHead(reply.statusCode, forwardedHeaders(reply.headers));
    reply.on("error", () => response.destroy());
    reply.pipe(response);
  });
  upstream.setTimeout(30_000, () => upstream.destroy(new Error("Backend response timed out.")));
  upstream.on("error", () => {
    if (!response.headersSent) sendError(response, 502, "The Python backend is unavailable.");
    else if (!response.writableEnded) response.destroy();
  });

  request.on("error", () => upstream.destroy());
  response.on("close", () => {
    if (!response.writableEnded) upstream.destroy();
  });

  let received = 0;
  const body = new Transform({
    transform(chunk, encoding, callback) {
      received += chunk.length;
      if (received > MAX_UPLOAD_BYTES) callback(new Error("Upload limit exceeded."));
      else callback(null, chunk);
    },
  });
  body.on("error", () => {
    if (!response.headersSent) rejectUpload(request, response);
    else if (!response.writableEnded) response.destroy();
    upstream.destroy();
  });
  request.pipe(body).pipe(upstream);
}

async function main() {
  process.env.NODE_ENV = "production";
  loadEnvConfig(resolve(__dirname, ".."));
  const host = process.env.VTON_HOST || "0.0.0.0";
  const port = portFrom("VTON_PORT", 3000);
  const apiPort = portFrom("VTON_API_PORT", 8000);
  const cert = process.env.VTON_TLS_CERT;
  const key = process.env.VTON_TLS_KEY;
  if (Boolean(cert) !== Boolean(key)) throw new Error("Set both VTON_TLS_CERT and VTON_TLS_KEY to enable HTTPS.");
  const tls = cert && { cert: readFileSync(cert), key: readFileSync(key) };
  const protocol = tls ? "https" : "http";
  if (process.env.PUBLIC_ORIGIN && new URL(process.env.PUBLIC_ORIGIN).protocol !== protocol + ":") {
    throw new Error("PUBLIC_ORIGIN must match the frontend's HTTP or HTTPS mode.");
  }

  const next = require("next")({ dev: false, dir: __dirname, hostname: host, port });
  await next.prepare();
  const handle = next.getRequestHandler();
  const listener = (request, response) => {
    response.setHeader("X-Content-Type-Options", "nosniff");
    response.setHeader("Referrer-Policy", "same-origin");
    response.setHeader("Content-Security-Policy", "frame-ancestors 'none'");
    const pathname = request.url.split("?", 1)[0];
    if (pathname === "/api" || pathname.startsWith("/api/")) {
      proxyApi(request, response, apiPort, protocol);
      return;
    }
    handle(request, response).catch((error) => {
      console.error(error);
      if (!response.headersSent) sendError(response, 500, "The frontend could not complete the request.");
      else response.destroy();
    });
  };

  const server = tls ? https.createServer(tls, listener) : http.createServer(listener);
  server.on("error", (error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
  server.listen(port, host, () => {
    const bindAddress = host.includes(":") ? "[" + host + "]" : host;
    console.log("Fitting Room listening on " + protocol + "://" + bindAddress + ":" + port);
  });
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
