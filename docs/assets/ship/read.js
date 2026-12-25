// Cuts a file into its top-level keys, each with the lines that belong to it. No YAML parser: the page shows the text and needs no values.
export function blocks(text, md = false) {
  const lines = text.split('\n'), list = []; let from = 0, to = lines.length;
  if (md) { from = lines.slice(0, 3).indexOf('---') + 1; to = from ? lines.indexOf('---', from) : 0; if (to < 0) to = from = 0; }
  let block = null, deep = -1; // deep: indentation of the key whose text block (| or >) we are in; a # in there is text
  for (let n = from; n < to; n++) {
    const t = lines[n], indent = t.search(/\S/), key = t.match(/^([A-Za-z_]+):/);
    if (deep >= 0 && (indent < 0 || indent > deep)) { if (block && indent >= 0) block.lines.push([n, t]); continue; }
    deep = -1; if (indent < 0 || t[indent] === '#' || t === '---') continue;
    const code = cut(t)[0]; if (key) list.push(block = { key: key[1], lines: [] }); if (!block) continue;
    block.lines.push([n, code]); if (/(:|-)\s+[|>][+-]?\d?$/.test(code)) deep = indent;
  }
  return { list, body: md ? lines.map((t, n) => [n, t]).slice(to ? to + 1 : 0) : [] };
}
// A line without its comment, and the comment. A # inside quotes is no comment.
export function cut(t) {
  let q = '';
  for (let i = 0; i < t.length; i++) { const c = t[i]; if (q) { if (c === q) q = ''; } else if ((c === '"' || c === "'") && /[\s[{,(:]|^$/.test(t[i - 1] || '')) q = c; else if (c === '#' && (!i || /\s/.test(t[i - 1]))) return [t.slice(0, i).trimEnd(), t.slice(i)]; }
  return [t.trimEnd(), ''];
}
