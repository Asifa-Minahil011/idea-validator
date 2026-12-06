// Shared run state, so any gateway replica can serve any run (needed with 2+ pods and for SSE).
// Redis when REDIS_URL is set, in-memory otherwise (tests, single-process dev).
import Redis from "ioredis";
import { EventEmitter } from "events";
import { config } from "./config";
import { ProgressEvent, Run } from "./types";

export type RunMeta = Run;
const TTL = 24 * 3600;

export interface RunStore {
  create(run: RunMeta): Promise<void>;
  get(id: string): Promise<RunMeta | undefined>;
  update(id: string, patch: Partial<RunMeta>): Promise<void>;
  pushEvent(id: string, ev: ProgressEvent): Promise<void>;
  events(id: string, from: number): Promise<ProgressEvent[]>;
  /** onChange fires when events were added or the run ended; read the list from your own offset. */
  subscribe(id: string, onChange: () => void): Promise<() => void>;
  signalEnd(id: string): Promise<void>;
  waitDecision(id: string): Promise<"approve" | "decline">;
  /** true if a run was waiting for the decision on some replica */
  sendDecision(id: string, d: "approve" | "decline"): Promise<boolean>;
}

class MemoryRunStore implements RunStore {
  private runs = new Map<string, RunMeta>();
  private evs = new Map<string, ProgressEvent[]>();
  private bus = new EventEmitter().setMaxListeners(0);
  async create(run: RunMeta) {
    this.runs.set(run.id, { ...run });
    this.evs.set(run.id, []);
  }
  async get(id: string) {
    const r = this.runs.get(id);
    return r ? { ...r } : undefined;
  }
  async update(id: string, patch: Partial<RunMeta>) {
    const r = this.runs.get(id);
    if (r) Object.assign(r, patch);
  }
  async pushEvent(id: string, ev: ProgressEvent) {
    this.evs.get(id)?.push(ev);
    this.bus.emit(`c:${id}`);
  }
  async events(id: string, from: number) {
    return (this.evs.get(id) ?? []).slice(from);
  }
  async subscribe(id: string, onChange: () => void) {
    this.bus.on(`c:${id}`, onChange);
    return () => void this.bus.off(`c:${id}`, onChange);
  }
  async signalEnd(id: string) {
    this.bus.emit(`c:${id}`);
  }
  waitDecision(id: string) {
    return new Promise<"approve" | "decline">((resolve) => this.bus.once(`d:${id}`, resolve));
  }
  async sendDecision(id: string, d: "approve" | "decline") {
    return this.bus.emit(`d:${id}`, d);
  }
}

class RedisRunStore implements RunStore {
  private r: Redis;
  constructor(private url: string) {
    this.r = new Redis(url, { maxRetriesPerRequest: 3 });
    this.r.on("error", () => undefined);
  }
  private meta = (id: string) => `run:${id}:meta`;
  private list = (id: string) => `run:${id}:events`;
  async create(run: RunMeta) {
    await this.r.set(this.meta(run.id), JSON.stringify(run), "EX", TTL);
  }
  async get(id: string) {
    const raw = await this.r.get(this.meta(id));
    return raw ? (JSON.parse(raw) as RunMeta) : undefined;
  }
  async update(id: string, patch: Partial<RunMeta>) {
    const cur = await this.get(id);
    if (cur) await this.r.set(this.meta(id), JSON.stringify({ ...cur, ...patch }), "EX", TTL);
  }
  async pushEvent(id: string, ev: ProgressEvent) {
    await this.r.rpush(this.list(id), JSON.stringify(ev));
    await this.r.expire(this.list(id), TTL);
    await this.r.publish(`run:${id}`, "c");
  }
  async events(id: string, from: number) {
    return (await this.r.lrange(this.list(id), from, -1)).map((s) => JSON.parse(s) as ProgressEvent);
  }
  async subscribe(id: string, onChange: () => void) {
    const sub = new Redis(this.url);
    sub.on("error", () => undefined);
    await sub.subscribe(`run:${id}`);
    sub.on("message", () => onChange());
    return () => void sub.quit().catch(() => undefined);
  }
  async signalEnd(id: string) {
    await this.r.publish(`run:${id}`, "c");
  }
  async waitDecision(id: string) {
    const sub = new Redis(this.url);
    sub.on("error", () => undefined);
    await sub.subscribe(`decision:${id}`);
    return new Promise<"approve" | "decline">((resolve) => {
      sub.on("message", (_c, msg) => {
        void sub.quit().catch(() => undefined);
        resolve(msg as "approve" | "decline");
      });
    });
  }
  async sendDecision(id: string, d: "approve" | "decline") {
    return (await this.r.publish(`decision:${id}`, d)) > 0;
  }
}

export const runStore: RunStore = config.redisUrl ? new RedisRunStore(config.redisUrl) : new MemoryRunStore();
