import fs from "node:fs";

const logPath = process.env.AGY_FAST_INSTALL_LOG;
if (logPath) {
  fs.appendFileSync(logPath, `${process.argv.slice(2).join(" ")}\n`);
}
