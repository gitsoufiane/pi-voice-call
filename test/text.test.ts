import assert from "node:assert/strict";
import { test } from "node:test";
import { isRisky, parseSetting, spokenResult, spokenResults } from "../src/text.ts";

test("spoken text keeps words intact", () => {
  assert.equal(spokenResult("I don’t think `user_name` is **ready**."), "I don't think user_name is ready.");
  assert.equal(spokenResult("Le café coûte 5 € 🎉"), "Le café coûte 5 €");
  assert.equal(spokenResult("See [the docs](https://a.b/c).\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\nDone."), "See the docs. Done.");
  assert.equal(spokenResult("## Result\n```js\nx()\n```\nIt works."), "Result It works.");
});

test("a long answer starts at a sentence", () => {
  const text = spokenResult(`${"Some detail here. ".repeat(80)}All tests pass.`);
  assert.ok(text.length <= 600 && text.startsWith("Some detail") && text.endsWith("All tests pass."));
});

test("every answer of a run is spoken", () => {
  const text = spokenResults([`${"Long part. ".repeat(100)}Three files.`, "", `${"More text. ".repeat(100)}Page opened.`]);
  assert.match(text, /Three files\./);
  assert.match(text, /Page opened\./);
});

test("settings", () => {
  assert.deepEqual(parseSetting("wait 3"), { wait: 3 });
  assert.deepEqual(parseSetting("voice am_michael"), { voice: "am_michael" });
  for (const bad of ["wait 60", "wait 0x2", "speed", "speed 1 2", "volume 3", "voice ../x"]) assert.equal(parseSetting(bad), undefined);
});

test("risky commands", () => {
  for (const command of [
    "rm -rf build", "cd x && rm -f a", "git push origin main", "git -C a push", "git reset --hard HEAD~1", "git clean -fd",
    "git branch -D old", "npm publish", "find . -name '*.log' -delete", "psql -c 'DROP TABLE users'", "gh repo delete a/b",
  ]) assert.ok(isRisky(command), command);
  for (const command of ["ls -la", "git status", "git log --oneline", "npm test", "rg 'rm' src", "git branch --list", "cat farm.txt"])
    assert.ok(!isRisky(command), command);
});
