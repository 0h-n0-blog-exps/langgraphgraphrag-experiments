// [DEBUG] ============================================================
// Agent   : frontend_dev
// Task    : Next.js 15 フロントエンド + Playwright E2E
// Created : 2026-02-23T23:03:03
// Updated : 2026-02-23T23:03:03
// [/DEBUG] ===========================================================

"use client";

import { useState } from "react";

interface ExperimentFormProps {
  onSubmit: (query: string) => void;
  isLoading: boolean;
}

export function ExperimentForm({ onSubmit, isLoading }: ExperimentFormProps) {
  const [query, setQuery] = useState("");
  const [validationError, setValidationError] = useState("");

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();

    const trimmed = query.trim();
    if (!trimmed) {
      setValidationError("検索クエリを入力してください");
      return;
    }

    setValidationError("");
    onSubmit(trimmed);
  };

  const handleChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setQuery(e.target.value);
    if (e.target.value.trim()) {
      setValidationError("");
    }
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="space-y-4"
      aria-label="ハイブリッド検索フォーム"
      noValidate
    >
      <div className="space-y-2">
        <label
          htmlFor="query-input"
          className="block text-sm font-medium text-gray-700"
        >
          検索クエリ
        </label>
        <textarea
          id="query-input"
          data-testid="query-input"
          name="query"
          value={query}
          onChange={handleChange}
          placeholder="例: 国会での AI 規制に関する議論"
          required
          aria-label="検索クエリ入力"
          aria-describedby={
            validationError ? "query-error" : "query-description"
          }
          aria-invalid={!!validationError}
          rows={3}
          className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 resize-none"
          disabled={isLoading}
        />
        <p id="query-description" className="text-xs text-muted-foreground">
          国会議事録に関する質問を入力してください
        </p>
        {validationError && (
          <p
            id="query-error"
            role="alert"
            className="text-xs text-destructive"
          >
            {validationError}
          </p>
        )}
      </div>

      <button
        type="submit"
        data-testid="submit-button"
        disabled={isLoading || !query.trim()}
        aria-label={isLoading ? "検索中..." : "検索を実行"}
        className="w-full rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50"
      >
        {isLoading ? "検索中..." : "検索を実行"}
      </button>
    </form>
  );
}
