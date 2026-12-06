import express, { NextFunction, Request, Response } from "express";
import cors from "cors";
import { config } from "./config";
import { cachePing } from "./cache";
import { dbReady } from "./db";
import { registry } from "./metrics";
import { generalLimiter, timing } from "./middleware";
import { router } from "./routes";

export function createApp() {
  const app = express();
  app.disable("x-powered-by");
  app.use(cors({ origin: config.corsOrigin }));
  app.use(express.json({ limit: "256kb" }));
  app.use(timing);

  app.get("/health", (_req, res) => res.json({ status: "ok" }));
  app.get("/ready", async (_req, res) => {
    const [pg, redis] = [await dbReady(), await cachePing()];
    res.status(pg && redis ? 200 : 503).json({ postgres: pg, redis });
  });
  app.get("/metrics", async (_req, res) => {
    res.set("content-type", registry.contentType);
    res.send(await registry.metrics());
  });

  app.use(generalLimiter);
  app.use(router);

  // express 4 does not catch async errors: wrap unknown ones here
  app.use((err: Error, _req: Request, res: Response, _next: NextFunction) => {
    console.error(JSON.stringify({ level: "error", msg: err.message }));
    res.status(500).json({ error: "internal error" });
  });
  return app;
}
