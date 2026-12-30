// The words of an offer, with what it asks for marked by how far the CV shows it.
import { h } from './dom.js';

export function posting(text, asks = []) {
  const found = asks
    .map((ask) => ({ ask, at: placeOf(ask.quote, text) }))
    .filter(({ at }) => at)
    .sort((a, b) => a.at.index - b.at.index);
  const marks = new Map();
  const parts = [];
  let end = 0;
  for (const { ask, at } of found) {
    // Two points can quote the same words: the first one marks them.
    if (at.index < end) continue;
    const words = h(`mark.${ask.coverage}`, {}, at[0]);
    marks.set(ask.quote, words);
    parts.push(text.slice(end, at.index), words);
    end = at.index + at[0].length;
  }
  return {
    element: h('div.posting', {}, parts, text.slice(end)),
    // Show the words of one point. Only the pane moves: where the offer shares
    // the page's scroll, the reader stays with what they pressed.
    point(quote) {
      for (const [its, words] of marks) words.classList.toggle('on', its === quote);
      const [words, pane] = [marks.get(quote), marks.get(quote)?.closest('.scroll')];
      if (!words) return;
      const above = words.getBoundingClientRect().top - pane.getBoundingClientRect().top;
      pane.scrollBy({ top: above - pane.clientHeight / 2 });
    },
  };
}

// A quote is the offer's own words, but for spaces, capitals and the shape of quotes.
function placeOf(quote, text) {
  const words = quote
    .trim()
    .split(/\s+/)
    .map((word) =>
      word
        .replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
        .replace(/['‘’]/g, "['‘’]")
        .replace(/["“”]/g, '["“”]'),
    );
  return new RegExp(words.join('\\s+'), 'i').exec(text);
}
