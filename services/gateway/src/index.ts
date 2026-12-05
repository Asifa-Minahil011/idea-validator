import "./patchAsync";
import { createApp } from "./app";
import { config } from "./config";
import { migrate } from "./db";

async function main() {
  if (config.databaseUrl) {
    for (let i = 0; i < 20; i++) {
      try {
        const applied = await migrate();
        console.log(JSON.stringify({ level: "info", msg: "migrations", applied }));
        break;
      } catch (e) {
        console.log(JSON.stringify({ level: "warn", msg: "db not ready, retrying", err: (e as Error).message }));
        await new Promise((r) => setTimeout(r, 3000));
      }
    }
  }
  createApp().listen(config.port, () => console.log(JSON.stringify({ level: "info", msg: `gateway listening on ${config.port}` })));
}

main();
