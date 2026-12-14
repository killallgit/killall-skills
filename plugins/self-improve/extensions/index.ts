import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { fileURLToPath } from "node:url";

const script = fileURLToPath(new URL("../scripts/improve.sh", import.meta.url));

export default function (pi: ExtensionAPI) {
  pi.on("agent_settled", async (event, ctx) => {
    if (event.aborted) return;

    const result = await pi.exec("sh", [script], { cwd: ctx.cwd });
    if (result.code !== 0) {
      throw new Error(`self-improve: ${result.stderr.trim() || `script exited ${result.code}`}`);
    }
    const output = result.stdout.trim();
    if (ctx.hasUI) {
      ctx.ui.notify(output, "info");
    } else {
      // Keep stdout clean for Pi's JSON/RPC protocols and model output.
      process.stderr.write(`${output}\n`);
    }
  });
}
