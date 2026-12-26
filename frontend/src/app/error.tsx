"use client";

// Friendly fallback for unexpected errors. Never shows technical details.
export default function GlobalError({ reset }: { error: Error; reset: () => void }) {
  return (
    <main className="mx-auto max-w-xl space-y-4 px-4 py-16 text-center">
      <h1 className="text-2xl font-bold">काहीतरी चुकले · कुछ गड़बड़ हुई · Something went wrong</h1>
      <p>कृपया पुन्हा प्रयत्न करा · कृपया फिर प्रयास करें · Please try again.</p>
      <button type="button" className="btn-primary" onClick={reset}>पुन्हा प्रयत्न करा · Try again</button>
    </main>
  );
}
