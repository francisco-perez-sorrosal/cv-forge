// Talk to the server: commands go out one at a time, what is so comes in on a stream.
import { announce } from './dom.js';

async function post(path, body) {
  let answer;
  try {
    answer = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch {
    announce('The control center does not answer. Is it still running?');
    return null;
  }
  if (answer.ok) return answer.json();
  const { error } = await answer.json().catch(() => ({ error: 'That did not work.' }));
  announce(error);
  return null;
}

// Both resolve to null when the server refuses, after saying why.
export const addOffer = (text, whence) => post('/api/offers', { text, whence });
export const command = (offer, what, details = {}) => post(`/api/offers/${offer}`, { do: what, ...details });

export const finderCommand = (what, details = {}) => post('/api/finds', { do: what, ...details });
export const findCommand = (id, what, details = {}) =>
  post(`/api/finds/${encodeURIComponent(id)}`, { do: what, ...details });

export const gapCommand = (what, details = {}) => post('/api/gaps', { do: what, ...details });

// One offer that was found, in full; null when it is gone.
export async function findOffer(id) {
  const answer = await fetch(`/api/finds/${encodeURIComponent(id)}`);
  return answer.ok ? answer.json() : null;
}

export async function catalogue() {
  const answer = await fetch('/api/catalogue');
  if (!answer.ok) throw new Error(await answer.text());
  return answer.json();
}

let stream;
let resume;
// Follow what `query` names. `hear` gets the name of a part and what it is now.
export function follow(query, hear) {
  resume = () => open(query, hear);
  if (!document.hidden) resume();
}

// A browser holds six connections to one server: a hidden tab gives its back.
document.addEventListener('visibilitychange', () => {
  if (document.hidden) stream?.close();
  else resume?.();
});

function open(query, hear) {
  stream?.close();
  stream = new EventSource(`/api/events?${query}`);
  for (const part of ['gaps', 'pipeline', 'desk', 'find', 'turn', 'search', 'finds']) {
    stream.addEventListener(part, (event) => hear(part, JSON.parse(event.data)));
  }
  stream.onopen = () => document.body.classList.remove('cut-off');
  // Closed for good means refused: there is no such offer, or no right to it.
  stream.onerror = () => {
    if (stream.readyState === EventSource.CLOSED) hear('refused', true);
    else document.body.classList.add('cut-off');
  };
}
