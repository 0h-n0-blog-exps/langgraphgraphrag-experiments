// [DEBUG] ============================================================
// Agent   : frontend_dev
// Task    : Next.js 15 フロントエンド + Playwright E2E
// Created : 2026-02-23T23:03:03
// Updated : 2026-02-23T23:03:03
// [/DEBUG] ===========================================================

import { NextRequest, NextResponse } from "next/server";

const JSON_CONTENT_TYPE = "application/json";

function jsonResponse(
  body: unknown,
  status: number,
  headers?: Record<string, string>
): NextResponse {
  return NextResponse.json(body, {
    status,
    headers: {
      "Content-Type": JSON_CONTENT_TYPE,
      ...headers,
    },
  });
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  const apiUrl = process.env.API_URL;

  if (!apiUrl) {
    return jsonResponse(
      { error: "API_URL is not configured" },
      500
    );
  }

  let requestBody: unknown;
  try {
    requestBody = await request.json();
  } catch {
    return jsonResponse(
      { error: "Invalid request body" },
      400
    );
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 30_000);

  try {
    const backendResponse = await fetch(`${apiUrl}/api/run`, {
      method: "POST",
      headers: {
        "Content-Type": JSON_CONTENT_TYPE,
      },
      body: JSON.stringify(requestBody),
      signal: controller.signal,
    });

    clearTimeout(timeoutId);

    // Extract X-Request-Id header from backend response if present
    const requestId = backendResponse.headers.get("x-request-id");
    const responseHeaders: Record<string, string> = {};
    if (requestId) {
      responseHeaders["X-Request-Id"] = requestId;
    }

    let responseData: unknown;
    try {
      responseData = await backendResponse.json();
    } catch {
      return jsonResponse(
        { error: "Invalid response from backend" },
        502,
        responseHeaders
      );
    }

    return jsonResponse(responseData, backendResponse.status, responseHeaders);
  } catch (err) {
    clearTimeout(timeoutId);

    if (err instanceof Error && err.name === "AbortError") {
      return jsonResponse({ error: "Backend timeout" }, 503);
    }

    return jsonResponse(
      {
        error: "Failed to connect to backend service",
      },
      503
    );
  }
}
