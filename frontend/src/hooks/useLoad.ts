"use client";
import { useCallback, useEffect, useRef, useState } from "react";

/** Run an async loader on mount (and when `key` changes). Keeps the last good data while reloading. */
export function useLoad<T>(loader: () => Promise<T>, key: string = "") {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const loaderRef = useRef(loader);
  useEffect(() => {
    loaderRef.current = loader;
  });

  const run = useCallback(async () => {
    try {
      const d = await loaderRef.current();
      setData(d);
      setError(null);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void run();
  }, [run, key]);

  const reload = useCallback(() => {
    setLoading(true);
    void run();
  }, [run]);

  return { data, error, loading, reload, setData };
}
