import Redis from "ioredis";
import { createHash } from "crypto";
import { config } from "./config";
import { cacheHits, cacheMisses } from "./metrics";

/** Cache key always includes the profile version and rubric version, so a rule change invalidates old answers. */
export function verdictKey(ideaText: string, profileVersion: number, rubricVersion: string, userId: string): string {
  const h = createHash("sha256").update(ideaText.trim().toLowerCase()).digest("hex").slice(0, 16);
  return `verdict:${userId}:${h}:p${profileVersion}:r${rubricVersion}`;
}

interface Store {
  get(k: string): Promise<string | null>;
  set(k: string, v: string, ttl: number): Promise<void>;
  ping(): Promise<boolean>;
}

class MemoryStore implements Store {
  private m = new Map<string, { v: string; exp: number }>();
  async get(k: string) {
    const e = this.m.get(k);
    if (!e || e.exp < Date.now()) return null;
    return e.v;
  }
  async set(k: string, v: string, ttl: number) {
    this.m.set(k, { v, exp: Date.now() + ttl * 1000 });
  }
  async ping() {
    return true;
  }
}

class RedisStore implements Store {
  private r: Redis;
  constructor(url: string) {
    this.r = new Redis(url, { maxRetriesPerRequest: 2, lazyConnect: false });
    this.r.on("error", () => undefined);
  }
  get(k: string) {
    return this.r.get(k);
  }
  async set(k: string, v: string, ttl: number) {
    await this.r.set(k, v, "EX", ttl);
  }
  async ping() {
    try {
      return (await this.r.ping()) === "PONG";
    } catch {
      return false;
    }
  }
}

const store: Store = config.redisUrl ? new RedisStore(config.redisUrl) : new MemoryStore();

export async function cacheGet<T>(key: string): Promise<T | null> {
  try {
    const raw = await store.get(key);
    if (raw) {
      cacheHits.inc();
      return JSON.parse(raw) as T;
    }
  } catch {
    /* cache is best effort */
  }
  cacheMisses.inc();
  return null;
}

export async function cacheSet(key: string, value: unknown, ttl = config.cacheTtl): Promise<void> {
  try {
    await store.set(key, JSON.stringify(value), ttl);
  } catch {
    /* ignore */
  }
}

export const cachePing = () => store.ping();
