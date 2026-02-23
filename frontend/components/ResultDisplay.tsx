// [DEBUG] ============================================================
// Agent   : frontend_dev
// Task    : Next.js 15 フロントエンド + Playwright E2E
// Created : 2026-02-23T23:03:03
// Updated : 2026-02-23T23:03:03
// [/DEBUG] ===========================================================

"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

interface SourceDocument {
  title: string;
  excerpt: string;
  score: string;
}

interface ExperimentResult {
  query: string;
  answer: string;
  sources: SourceDocument[];
  graph_entities: string[];
  processing_time_ms: number;
}

interface ResultDisplayProps {
  result: ExperimentResult | null;
  isLoading: boolean;
  error: string | null;
}

export function ResultDisplay({ result, isLoading, error }: ResultDisplayProps) {
  if (!isLoading && !result && !error) {
    return null;
  }

  if (isLoading) {
    return (
      <div
        data-testid="loading"
        aria-label="検索中..."
        role="status"
        className="space-y-4"
      >
        <Skeleton className="h-6 w-3/4" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-5/6" />
        <div className="space-y-2 pt-2">
          <Skeleton className="h-4 w-1/4" />
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <Alert
        variant="destructive"
        data-testid="error-message"
        role="alert"
        aria-label="エラーが発生しました"
      >
        <AlertTitle>エラーが発生しました</AlertTitle>
        <AlertDescription>{error}</AlertDescription>
      </Alert>
    );
  }

  if (!result) {
    return null;
  }

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <h2 className="text-lg font-semibold text-gray-800">回答</h2>
        <div
          data-testid="result-answer"
          className="rounded-lg border bg-card p-4 text-card-foreground whitespace-pre-wrap"
        >
          {result.answer}
        </div>
      </div>

      {result.graph_entities && result.graph_entities.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-sm font-semibold text-gray-700">
            抽出エンティティ
          </h3>
          <div className="flex flex-wrap gap-2">
            {result.graph_entities.map((entity, index) => (
              <span
                key={index}
                className="inline-flex items-center rounded-full bg-secondary px-2.5 py-0.5 text-xs font-medium text-secondary-foreground"
              >
                {entity}
              </span>
            ))}
          </div>
        </div>
      )}

      {result.sources && result.sources.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-sm font-semibold text-gray-700">参照ソース</h3>
          <ul
            data-testid="result-sources"
            className="space-y-3"
            aria-label="参照ソース一覧"
          >
            {result.sources.map((source, index) => (
              <li
                key={index}
                className="rounded-lg border bg-card p-3 text-card-foreground"
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="text-xs font-medium text-muted-foreground">
                    {source.title}
                  </p>
                  <span className="shrink-0 rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
                    スコア: {source.score}
                  </span>
                </div>
                <p className="mt-1 text-sm whitespace-pre-wrap">
                  {source.excerpt}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}

      <p className="text-xs text-muted-foreground text-right">
        処理時間: {result.processing_time_ms.toFixed(1)} ms
      </p>
    </div>
  );
}
