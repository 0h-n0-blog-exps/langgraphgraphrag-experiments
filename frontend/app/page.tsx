// [DEBUG] ============================================================
// Agent   : frontend_dev
// Task    : Next.js 15 フロントエンド + Playwright E2E
// Created : 2026-02-23T23:03:03
// Updated : 2026-02-23T23:03:03
// [/DEBUG] ===========================================================

"use client";

import { useState } from "react";
import { ExperimentForm } from "@/components/ExperimentForm";
import { ResultDisplay } from "@/components/ResultDisplay";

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

export default function Home() {
  const [result, setResult] = useState<ExperimentResult | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (query: string) => {
    setIsLoading(true);
    setError(null);
    setResult(null);

    try {
      const response = await fetch("/api/run", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ query }),
      });

      const data = await response.json();

      if (!response.ok) {
        setError(data.error ?? `エラーが発生しました (HTTP ${response.status})`);
        return;
      }

      setResult(data as ExperimentResult);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "ネットワークエラーが発生しました"
      );
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <main className="min-h-screen bg-gradient-to-b from-gray-50 to-white py-12 px-4">
      <div className="mx-auto max-w-3xl space-y-8">
        <header className="text-center space-y-2">
          <h1 className="text-3xl font-bold tracking-tight text-gray-900">
            LangGraph × GraphRAG
          </h1>
          <p className="text-muted-foreground">
            国会議事録ハイブリッド検索実験
          </p>
        </header>

        <div className="rounded-xl border bg-card shadow-sm p-6 space-y-6">
          <ExperimentForm onSubmit={handleSubmit} isLoading={isLoading} />
          <ResultDisplay result={result} isLoading={isLoading} error={error} />
        </div>
      </div>
    </main>
  );
}
