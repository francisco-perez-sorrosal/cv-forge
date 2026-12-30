// The little markup an agent writes in a chat: paragraphs, short lists, bold, code.
import { h } from './dom.js';

const SPANS = /\*\*(.+?)\*\*|`([^`]+)`/g;
const ITEM = /^\s*(?:[-*•]|\d+[.)])\s+/;

function spans(text) {
  const parts = [];
  let from = 0;
  for (const found of text.matchAll(SPANS)) {
    parts.push(text.slice(from, found.index), found[1] ? h('strong', {}, found[1]) : h('code', {}, found[2]));
    from = found.index + found[0].length;
  }
  return [...parts, text.slice(from)];
}

export function prose(text) {
  return text.split(/\n{2,}/).map((block) => {
    const lines = block.split('\n');
    const intro = lines.findIndex((line) => ITEM.test(line));
    if (intro < 0) return h('p', {}, spans(block));
    const items = lines.slice(intro).map((line) => h('li', {}, spans(line.replace(ITEM, ''))));
    return [intro > 0 && h('p', {}, spans(lines.slice(0, intro).join(' '))), h('ul', {}, items)];
  });
}
