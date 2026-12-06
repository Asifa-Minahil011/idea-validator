export const config = {
  port: Number(process.env.PORT ?? 8000),
  databaseUrl: process.env.DATABASE_URL ?? "",
  redisUrl: process.env.REDIS_URL ?? "",
  jwtSecret: process.env.JWT_SECRET ?? "dev-secret-change-me",
  internalToken: process.env.INTERNAL_TOKEN ?? "dev-internal",
  orchestratorUrl: process.env.ORCHESTRATOR_URL ?? "",
  rubricVersion: process.env.RUBRIC_VERSION ?? "r1",
  cacheTtl: Number(process.env.CACHE_TTL_SECONDS ?? 3600),
  corsOrigin: process.env.CORS_ORIGIN ?? "*",
  budgetUsd: Number(process.env.RUN_BUDGET_USD ?? 0.1),
};
