// Express 4 does not forward rejected promises from async handlers to the error middleware.
// Express 4 defines route methods on the Router function itself, so wrap them once here.
// Import this BEFORE ./routes so that `throw` inside async handlers becomes a 500 instead of a hang.
import { Router } from "express";

type Handler = (...args: unknown[]) => unknown;
const target = Router as unknown as Record<string, Handler>;

for (const m of ["get", "post", "put", "delete"]) {
  const orig = target[m];
  target[m] = function (this: unknown, path: unknown, ...handlers: unknown[]) {
    const wrapped = handlers.map((h) => {
      if (typeof h !== "function" || h.length >= 4) return h;
      return (req: unknown, res: unknown, next: (e?: unknown) => void) => {
        try {
          const r = (h as Handler)(req, res, next);
          if (r && typeof (r as Promise<unknown>).catch === "function") (r as Promise<unknown>).catch(next);
        } catch (e) {
          next(e);
        }
      };
    });
    return orig.call(this, path, ...wrapped);
  };
}
