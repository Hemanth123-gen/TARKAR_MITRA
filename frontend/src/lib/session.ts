/**
 * In-memory token store (never persisted). Two kinds: staff access token, citizen (mobile OTP) token.
 * Components subscribe with useSyncExternalStore (see hooks/useSession.ts).
 */
export type TokenKind = "staff" | "citizen";

interface Entry {
  token: string;
  expiresAt: number;
}

const tokens: Partial<Record<TokenKind, Entry>> = {};
const listeners = new Set<() => void>();
let version = 0;

export function getToken(kind: TokenKind): string | null {
  const e = tokens[kind];
  if (!e) return null;
  if (Date.now() > e.expiresAt) {
    delete tokens[kind];
    return null;
  }
  return e.token;
}

export function setToken(kind: TokenKind, token: string | null, expiresInSeconds = 900): void {
  if (token) tokens[kind] = { token, expiresAt: Date.now() + Math.max(30, expiresInSeconds - 15) * 1000 };
  else delete tokens[kind];
  version += 1;
  listeners.forEach((l) => l());
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function sessionVersion(): number {
  return version;
}
