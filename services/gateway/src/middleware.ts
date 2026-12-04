import { NextFunction, Request, Response } from "express";
import jwt from "jsonwebtoken";
import rateLimit from "express-rate-limit";
import { ZodSchema } from "zod";
import { config } from "./config";
import { httpDuration } from "./metrics";

declare module "express-serve-static-core" {
  interface Request {
    userId?: string;
  }
}

export function requireAuth(req: Request, res: Response, next: NextFunction) {
  const h = req.headers.authorization ?? "";
  const token = h.startsWith("Bearer ") ? h.slice(7) : (req.query.token as string | undefined);
  if (!token) return res.status(401).json({ error: "missing token" });
  try {
    req.userId = (jwt.verify(token, config.jwtSecret) as { sub: string }).sub;
    next();
  } catch {
    res.status(401).json({ error: "invalid token" });
  }
}

export function requireInternal(req: Request, res: Response, next: NextFunction) {
  if (req.headers["x-internal-token"] !== config.internalToken) return res.status(403).json({ error: "forbidden" });
  next();
}

export function validate<T>(schema: ZodSchema<T>) {
  return (req: Request, res: Response, next: NextFunction) => {
    const parsed = schema.safeParse(req.body);
    if (!parsed.success) return res.status(400).json({ error: "validation failed", issues: parsed.error.issues });
    req.body = parsed.data;
    next();
  };
}

export const generalLimiter = rateLimit({ windowMs: 60_000, limit: 120, standardHeaders: true, legacyHeaders: false });
export const authLimiter = rateLimit({ windowMs: 60_000, limit: 10, standardHeaders: true, legacyHeaders: false });
export const runLimiter = rateLimit({ windowMs: 60_000, limit: 20, standardHeaders: true, legacyHeaders: false });

export function timing(req: Request, res: Response, next: NextFunction) {
  const end = httpDuration.startTimer();
  res.on("finish", () => end({ method: req.method, route: req.route?.path ?? req.path, status: String(res.statusCode) }));
  next();
}
