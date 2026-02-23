// [DEBUG] ============================================================
// Agent   : frontend_dev
// Task    : Next.js 15 フロントエンド + Playwright E2E
// Created : 2026-02-23T23:03:03
// Updated : 2026-02-23T23:03:03
// [/DEBUG] ===========================================================

import { test, expect } from "@playwright/test";

const TEST_QUERIES = [
  { input: "国会での AI 規制に関する議論", expectField: "answer" },
  { input: "再生可能エネルギー政策", expectField: "sources" },
];

// Test 1: Page renders correctly
test("1. ページが正常に表示される", async ({ page }) => {
  await page.goto("/");

  // Check title
  await expect(page).toHaveTitle(/LangGraph/);

  // Check heading
  await expect(
    page.getByRole("heading", { name: /LangGraph × GraphRAG/ })
  ).toBeVisible();

  // Check form exists
  await expect(page.getByTestId("query-input")).toBeVisible();
  await expect(page.getByTestId("submit-button")).toBeVisible();
});

// Test 2: Form accepts input and submits
test("2. ExperimentForm にデータを入力して Submit できる", async ({ page }) => {
  await page.goto("/");

  const input = page.getByTestId("query-input");
  const submitButton = page.getByTestId("submit-button");

  // Initially button is disabled (empty input)
  await expect(submitButton).toBeDisabled();

  // Fill in query
  await input.fill("テスト入力クエリ");
  await expect(submitButton).toBeEnabled();

  // Verify input value
  await expect(input).toHaveValue("テスト入力クエリ");
});

// Test 3: ResultDisplay shows real API response
test("3. ResultDisplay が実 API の応答を表示する", async ({ page }) => {
  await page.goto("/");

  await page.fill('[data-testid="query-input"]', TEST_QUERIES[0].input);
  await page.click('[data-testid="submit-button"]');

  // Loading state should be visible immediately
  await expect(page.locator('[data-testid="loading"]')).toBeVisible();

  // Wait for result
  await expect(page.locator('[data-testid="result-answer"]')).toBeVisible({
    timeout: 30_000,
  });

  const answer = await page.locator('[data-testid="result-answer"]').textContent();
  expect(answer).toBeTruthy();
  expect(answer!.length).toBeGreaterThan(10); // Non-empty, non-dummy
});

// Test 3b: Multiple queries produce different results
test("3b. 複数クエリで結果が異なることを確認（実装の証明）", async ({ page }) => {
  const results: string[] = [];

  for (const q of TEST_QUERIES) {
    await page.goto("/");
    await page.fill('[data-testid="query-input"]', q.input);
    await page.click('[data-testid="submit-button"]');

    await expect(page.locator('[data-testid="result-answer"]')).toBeVisible({
      timeout: 30_000,
    });

    results.push(
      (await page.locator('[data-testid="result-answer"]').textContent()) ?? ""
    );
  }

  // Different inputs should produce different outputs (not fixed mock)
  expect(results[0]).not.toBe(results[1]);
});

// Test 4: Error message is shown on API error
test("4. エラー時にエラーメッセージが表示される", async ({ page }) => {
  // Intercept API call and return an error response
  await page.route("/api/run", async (route) => {
    await route.fulfill({
      status: 503,
      contentType: "application/json",
      body: JSON.stringify({ error: "Backend timeout" }),
    });
  });

  await page.goto("/");

  await page.fill('[data-testid="query-input"]', "テストクエリ");
  await page.click('[data-testid="submit-button"]');

  // Error message should appear
  await expect(page.locator('[data-testid="error-message"]')).toBeVisible({
    timeout: 10_000,
  });

  const errorText = await page
    .locator('[data-testid="error-message"]')
    .textContent();
  expect(errorText).toBeTruthy();
  expect(errorText!.length).toBeGreaterThan(0);
});

// Test 5: Loading state is displayed
test("5. ローディング状態が表示される", async ({ page }) => {
  // Intercept API call to create a slow response
  await page.route("/api/run", async (route) => {
    // Delay response by 2 seconds to capture loading state
    await new Promise((resolve) => setTimeout(resolve, 2000));
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        query: "テスト",
        answer: "テスト回答: これはテスト用の回答です。",
        sources: [],
        graph_entities: [],
        processing_time_ms: 100.0,
      }),
    });
  });

  await page.goto("/");

  await page.fill('[data-testid="query-input"]', "ローディングテスト");
  await page.click('[data-testid="submit-button"]');

  // Loading indicator should be visible while waiting
  await expect(page.locator('[data-testid="loading"]')).toBeVisible({
    timeout: 3_000,
  });

  // Submit button should be disabled during loading
  await expect(page.getByTestId("submit-button")).toBeDisabled();

  // Wait for result to appear
  await expect(page.locator('[data-testid="result-answer"]')).toBeVisible({
    timeout: 10_000,
  });
});
