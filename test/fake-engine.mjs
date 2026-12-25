#!/usr/bin/env node
// Stands in for engine/local_engine.py: repeats what the test asks for and records what it receives.
import { appendFileSync, readFileSync } from "node:fs";
import { createInterface } from "node:readline";

const dir = process.env.FAKE_ENGINE_DIR;
let sent = 0;
console.log(JSON.stringify({ type: "ready", load_s: 0 }));
setInterval(() => {
  const lines = readFileSync(`${dir}/say`, "utf8").split("\n").filter(Boolean);
  for (; sent < lines.length; sent++) console.log(lines[sent]);
}, 5);
createInterface({ input: process.stdin }).on("line", (line) => {
  appendFileSync(`${dir}/got`, `${line}\n`);
  if (JSON.parse(line).type === "end") process.exit(0);
});
