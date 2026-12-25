export interface Settings {
  /** Longest pause inside an unfinished sentence, in seconds. */
  wait: number;
  speed: number;
  /** Kokoro voice id, such as af_heart or am_michael. */
  voice: string;
}

export const DEFAULTS: Settings = { wait: 3.5, speed: 1.25, voice: "af_heart" };
const LIMITS = { wait: [0.5, 6], speed: [0.8, 1.8] } as const;

/** Reads "speed 1.4", "wait 3" or "voice am_michael". Returns nothing for any other text. */
export function parseSetting(text: string): Partial<Settings> | undefined {
  const [key, value, extra] = text.trim().split(/\s+/);
  if (!value || extra) return;
  if (key === "voice") return /^[a-z][fm]_[a-z0-9]+$/.test(value) ? { voice: value } : undefined;
  if ((key !== "wait" && key !== "speed") || !/^\d+(\.\d+)?$/.test(value)) return;
  const number = Number(value);
  const [low, high] = LIMITS[key];
  return number >= low && number <= high ? { [key]: number } : undefined;
}

/** The part of an answer worth sending to the voice model: its last sentences, without code and tables. */
export function spokenResult(markdown: string, limit = 600): string {
  const plain = markdown
    .replace(/```[\s\S]*?(```|$)/g, " ")
    .replace(/^\s*\|.*\|\s*$/gm, " ")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/[‘’]/g, "'")
    .replace(/[“”]/g, '"')
    .replace(/[`*]|^\s*(#+|>)\s/gm, " ")
    .replace(/(?<![\p{L}\p{N}_])_|_(?![\p{L}\p{N}_])/gu, " ")
    .replace(/[^\p{L}\p{M}\p{N}\p{P}\p{Sc}\s+=<>~%^|]/gu, " ") // emoji and symbols
    .replace(/\s+/g, " ")
    .replace(/ ([.,;:!?])(?= |$)/g, "$1")
    .trim();
  if (plain.length <= limit) return plain;
  const tail = plain.slice(-limit);
  const sentence = tail.search(/[.!?] /);
  return sentence >= 0 && sentence < limit / 2 ? tail.slice(sentence + 2) : `...${tail}`;
}

/** Several answers in one run (a second request was added) share the limit, so none is lost. */
export function spokenResults(answers: string[], limit = 600): string {
  const kept = answers.filter((answer) => answer.trim());
  return kept.map((answer) => spokenResult(answer, Math.floor(limit / kept.length))).join("\n");
}

// Common commands that delete, overwrite or publish. This catches mistakes; it is not a sandbox.
const RISKY = [
  /\brm\s+(-\S+\s+)*-\S*[rRf]/,
  /\bfind\b.*\s-delete\b/,
  /\b(mkfs\S*|shred|diskutil\s+erase\S*|dd\s+.*\bof=)/,
  /\bgit\s+(-\S+\s+\S+\s+)*(push|reset\s+(.*\s)?--hard|clean\s+-\S*f|branch\s+(-D|.*--delete)|checkout\s+(--\s|\.)|restore\b|filter-\S+)/,
  /\b(npm|pnpm|yarn|cargo|bun|uv|twine)\s+(publish|unpublish|upload|yank)\b/,
  /\bgh\s+(repo\s+delete|release\s+(create|delete)|pr\s+merge)\b/,
  /\b(drop\s+(table|database|schema)|truncate\s+table|delete\s+from)\b/i,
  /\b(terraform|tofu)\s+(apply|destroy)\b|\bkubectl\s+delete\b/,
];

export const isRisky = (command: string): boolean => RISKY.some((pattern) => pattern.test(command));
