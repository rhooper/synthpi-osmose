#!/usr/bin/env node
// elk_layout.mjs — lay out an ELK graph. stdin JSON in, stdin JSON out.
//
// OURS, not vendored. `elk.bundled.js` beside it is the third party and is
// never edited; if behaviour has to change it changes here. See README.md.
//
// USAGE
//   echo '<graph>'   | node elk_layout.mjs          -> one laid-out graph
//   echo '[<graph>…]'| node elk_layout.mjs --batch  -> an ARRAY of them
//
// `--batch` exists because node startup plus parsing a 1.6 MB bundle is
// ~0.3 s and the layout itself is milliseconds: the test corpus is 609
// presets, and paying that 0.3 s once instead of 609 times is the difference
// between a 2-second sweep and a four-minute one. One ELK instance laying out
// many graphs was checked to give byte-identical results to a cold one per
// graph.
//
// EXIT CODES, so Python can tell the two failures apart:
//   0  laid out
//   2  stdin was not the JSON this expects
//   3  ELK itself threw
//
// A NOTE ON `$H`: ELK is GWT-compiled Java, and GWT stamps a `$H` identity
// hashcode onto every object it touches. Left in, the output carries a few
// hundred meaningless integers that change nothing and make a diff between
// two runs unreadable. The replacer below drops them, which is what makes
// this bridge's output a pure function of its input.

import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const ELK = createRequire(import.meta.url)(join(here, "elk.bundled.js"));

const dropGwtHash = (key, value) => (key === "$H" ? undefined : value);

function readStdin() {
  return new Promise((resolve, reject) => {
    let text = "";
    process.stdin.setEncoding("utf8");
    process.stdin.on("data", (chunk) => { text += chunk; });
    process.stdin.on("end", () => resolve(text));
    process.stdin.on("error", reject);
  });
}

function die(code, message) {
  process.stderr.write(message.endsWith("\n") ? message : message + "\n");
  process.exit(code);
}

const batch = process.argv.includes("--batch");
const raw = await readStdin();

let input;
try {
  input = JSON.parse(raw);
} catch (err) {
  die(2, `stdin is not valid JSON: ${err.message}`);
}
if (batch && !Array.isArray(input)) {
  die(2, "--batch wants a JSON ARRAY of graphs, one object per graph");
}
if (!batch && Array.isArray(input)) {
  die(2, "got a JSON array; pass --batch to lay out several graphs");
}

// ONE instance for the whole run — see the note on --batch above.
const elk = new ELK();

try {
  const graphs = batch ? input : [input];
  const laid = [];
  for (const graph of graphs) laid.push(await elk.layout(graph));
  process.stdout.write(JSON.stringify(batch ? laid : laid[0], dropGwtHash));
} catch (err) {
  // ELK's own failures arrive as GWT exceptions whose `.stack` is tens of
  // kilobytes of minified Java. The message is the part worth reading; the
  // rest goes nowhere, which is why this catch exists at all rather than
  // letting node print it.
  die(3, `ELK could not lay this graph out: ${err && err.message ? err.message : err}`);
}
