function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

const CODE_BLOCK_CLASS =
  "my-2 overflow-x-auto whitespace-pre rounded-md border border-base-600 bg-base-900 px-3 py-2 font-mono text-[12px] leading-relaxed text-ink-200";

/**
 * Light formatting for Gemini's free-text answers: fenced code blocks, inline
 * `code` spans, and the "(file.py, lines 10-15)" citation pattern the /ask and
 * /investigate prompts ask the model to use. Everything else stays as escaped
 * plain text. This is not a full markdown renderer.
 */
export function formatAnswerHtml(text: string): string {
  const blocks: string[] = [];
  const stash = (code: string) => {
    blocks.push(code.replace(/\s+$/, ""));
    return `@@CODEBLOCK${blocks.length - 1}@@`;
  };

  // Fenced blocks first, so their backticks are not read as inline code.
  let work = text.replace(/```[A-Za-z0-9_+-]*[ \t]*\r?\n?([\s\S]*?)```/g, (_m, code: string) => stash(code));
  // A fence that was never closed (truncated answer): treat the rest as code.
  work = work.replace(/```[A-Za-z0-9_+-]*[ \t]*\r?\n([\s\S]*)$/, (_m, code: string) => stash(code));

  let html = escapeHtml(work);

  html = html.replace(
    /`([^`\n]+)`/g,
    '<code class="rounded bg-base-700 px-1 py-0.5 font-mono text-[12px] text-accent-bright">$1</code>'
  );

  html = html.replace(
    /\(([\w\-./]+\.\w+),\s*lines?\s*\d+(?:[-–]\d+)?\)/gi,
    '<span class="rounded bg-accent-soft px-1 py-0.5 font-mono text-[11px] text-accent-bright">$&</span>'
  );

  html = html.replace(
    /@@CODEBLOCK(\d+)@@/g,
    (_m, i: string) => `<pre class="${CODE_BLOCK_CLASS}"><code>${escapeHtml(blocks[Number(i)] ?? "")}</code></pre>`
  );

  return html;
}