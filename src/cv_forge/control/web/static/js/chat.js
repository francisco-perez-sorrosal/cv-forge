// The conversation: what was said and done about this offer, and the composer.
import { command } from './api.js';
import { $, announce, button, count, h, mark } from './dom.js';
import { COVERED } from './match.js';
import { prose } from './prose.js';

const MOST_DECISIVE = 3;
const NEAR_THE_END = 80;
export const HALTED = {
  stopped: () => 'You stopped Claude here. What was written stays.',
  signed_out: () =>
    'Claude is not signed in on this computer. Run “claude” in a terminal, sign in, and try again.',
  limit: (detail) => {
    const opens = new Date(detail);
    const when = Number.isNaN(opens.getTime())
      ? 'later'
      : `after ${opens.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`;
    return `Your Claude plan has reached its limit. Try again ${when}.`;
  },
  too_long: () => 'This took too many steps, so Claude was stopped.',
  failed: (detail) => `Something went wrong. ${detail}`,
};
const WAYS = {
  files: ['Files to send', 'A PDF for a recruiter or a form, with its source if you want it.'],
  private_link: ['A private link', 'A page and a PDF that only people with the link can find.'],
  public_link: ['A public page', 'A page anybody can find and search engines can list.'],
};

// What was being written about each offer, for when the person comes back.
const unsent = new Map();

// `turnTo(step)` shows another step beside the conversation.
export function createChat(offer, turnTo) {
  let view = null;
  let turn = null;
  let about = null;
  let began = 0;
  const drawn = [];
  const log = h('ol.talk');
  const live = h('div.live');
  const talk = h('div.scroll', { role: 'log', 'aria-label': 'Conversation', tabindex: 0 }, log, live);
  const quoted = h('div.quoted');
  const hints = h('div.hints');
  const box = h('textarea', {
    id: 'say',
    rows: 2,
    'aria-label': 'Message to Claude',
    placeholder: 'Ask for a change, or ask a question',
    value: unsent.get(offer),
    onkeydown: enter,
    oninput: grow,
  });
  const send = button('Send', () => say(box.value), { id: 'send', kind: 'go' });
  const stop = button('Stop', () => command(offer, 'stop'), { id: 'stop' });
  const composer = h('div.composer', {}, hints, quoted, h('div.box', {}, box, send, stop));
  const element = h('section.chat', { 'aria-label': 'Talk with Claude' }, talk, composer);
  const clock = setInterval(drawLive, 1000);

  function enter(event) {
    if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    if (!turn) say(box.value);
  }

  function grow() {
    box.style.height = 'auto';
    box.style.height = `${Math.min(box.scrollHeight + 2, 220)}px`;
  }

  async function say(text) {
    if (!text.trim()) {
      announce('Write something first.');
      box.focus();
      return;
    }
    const said = await command(offer, 'say', { text, about: about?.id ?? null });
    if (!said) return;
    if (text === box.value) box.value = '';
    pointAt(null);
    grow();
    talk.scrollTop = talk.scrollHeight;
  }

  // Take a statement into the next message, to talk about that one.
  function pointAt(statement) {
    about = statement;
    quoted.replaceChildren(
      ...(statement
        ? [
            h('q', {}, statement.text),
            button('Remove', () => pointAt(null), {
              kind: 'quiet',
              id: 'unquote',
              name: 'Remove the quoted statement',
            }),
          ]
        : []),
    );
    if (statement) box.focus();
  }

  function keepEnd(draw) {
    const atEnd = talk.scrollHeight - talk.scrollTop - talk.clientHeight < NEAR_THE_END;
    draw();
    if (atEnd) talk.scrollTop = talk.scrollHeight;
  }

  // Only entries that differ are drawn again, so a screen reader hears what is new.
  function drawLog() {
    const entries = view.timeline.map((message, i) => entry(message, i));
    entries.forEach(([key, draw], i) => {
      if (drawn[i]?.key === key) return;
      const node = draw();
      if (drawn[i]) drawn[i].node.replaceWith(node);
      else log.append(node);
      drawn[i] = { key, node };
    });
  }

  function entry(message, index) {
    const last = view.timeline.findLastIndex((other) => other.kind === message.kind) === index;
    const depends = message.kind === 'read' ? [last, view.drafted, view.requirements] : [last];
    return [
      JSON.stringify([message, depends]),
      () => ({ said, read, changed, offered, halted })[message.kind](message, last),
    ];
  }

  function said(message) {
    if (message.by === 'you')
      return h('li.you', {}, message.about && h('q', {}, message.about), h('p', {}, message.text));
    return h('li.claude', {}, h('span.cap', {}, 'Claude'), prose(message.text));
  }

  function read(_, last) {
    const asks = view.requirements;
    const decisive = asks.filter((r) => r.decisive).map((r) => r.quote);
    if (!last || view.drafted) {
      return h(
        'li.did',
        {},
        h(
          'span',
          {},
          `Claude read the offer: ${count(asks.length, 'point', 'points')}, ${decisive.length} you marked`,
        ),
        button('See them', () => turnTo('match'), { kind: 'quiet' }),
      );
    }
    const toggle = (r) => {
      const quotes = r.decisive ? decisive.filter((q) => q !== r.quote) : [...decisive, r.quote];
      if (quotes.length > MOST_DECISIVE) announce(`Mark ${MOST_DECISIVE} at most: unmark one first.`);
      else
        command(offer, 'decide', { quotes }).then(() =>
          $(`[data-id="decide-${asks.indexOf(r)}"]`, log)?.focus(),
        );
    };
    return h(
      'li.card',
      {},
      h('h2', {}, 'What decides this job?'),
      h('p.soft.small', {}, 'Mark the two or three that matter most, in your judgment.'),
      h(
        'ol',
        {},
        asks.map((r, i) =>
          h(
            'li.ask',
            {},
            h(
              'button.point',
              {
                type: 'button',
                'aria-pressed': String(r.decisive),
                'data-id': `decide-${i}`,
                onclick: () => toggle(r),
              },
              mark(r.decisive ? '✓' : i + 1, r.decisive),
              h('span', {}, h('strong', {}, r.area), h('q', {}, r.quote)),
              h(`span.state.${r.coverage}`, {}, COVERED[r.coverage]),
            ),
          ),
        ),
      ),
      h(
        'div.acts',
        {},
        button('Draft my CV', () => say('I marked what decides it. Draft my CV.'), {
          kind: 'go',
          id: 'draft',
          off: !decisive.length,
        }),
        !decisive.length && h('span.soft.small', {}, 'Mark at least one, or just write below.'),
      ),
    );
  }

  function changed(message) {
    const parts = [
      message.added.length && `${message.added.length} in`,
      message.dropped.length && `${message.dropped.length} out`,
      message.summary && 'summary',
      message.reordered && 'order',
      ...message.details.map((name) => name.toLowerCase()),
    ]
      .filter(Boolean)
      .join(', ');
    const what = message.because || `You changed the CV: ${parts}`;
    const list = (title, texts) =>
      texts.length > 0 && [
        h('span.cap', {}, title),
        h(
          'ul',
          {},
          texts.map((text) => h('li', {}, text)),
        ),
      ];
    const lists = [list('In', message.added), list('Out', message.dropped)].filter(Boolean);
    return h(
      message.undone ? 'li.did.undone' : 'li.did',
      {},
      h(
        'span.cap',
        {},
        message.undone ? `Version ${message.revision}, undone` : `Version ${message.revision}`,
      ),
      h('span', {}, what),
      message.current &&
        button('Undo', () => command(offer, 'undo', { on: message.revision }), {
          kind: 'quiet',
          id: `undo-${message.revision}`,
        }),
      lists.length > 0 && h('details', {}, h('summary', {}, message.because ? parts : 'What changed'), lists),
    );
  }

  function offered(message) {
    const [title, words] = WAYS[message.way];
    return h(
      'li.card',
      {},
      h('h2', {}, title),
      h('p.soft', {}, words),
      h(
        'div.acts',
        {},
        button('Go to the last step', () => turnTo('send'), { kind: 'go' }),
      ),
    );
  }

  function halted(message, last) {
    return h(
      'li.did.halt',
      {},
      h('span', {}, HALTED[message.why](message.detail)),
      last && view.timeline.at(-1) === message && again(),
    );
  }

  const again = () => button('Try again', () => command(offer, 'try_again'), { id: 'again' });

  function drawLive() {
    if (!view) return;
    const seconds = Math.round((Date.now() - began) / 1000);
    const words = turn?.text && h('div.claude', {}, h('span.cap', {}, 'Claude'), prose(turn.text));
    const working =
      turn &&
      !turn.text &&
      h('p.working', {}, turn.doing, seconds > 4 && h('span.soft', {}, ` ${seconds} s`));
    const ended = view.timeline.at(-1);
    const unanswered = !turn && (!ended || (ended.kind === 'said' && ended.by === 'you'));
    keepEnd(() =>
      live.replaceChildren(
        ...[
          words,
          working,
          unanswered &&
            h('p.did.halt', {}, h('span', {}, 'This was interrupted before Claude answered.'), again()),
        ].filter(Boolean),
      ),
    );
  }

  function drawComposer() {
    composer.classList.toggle('busy', Boolean(turn));
    send.hidden = Boolean(turn);
    stop.hidden = !turn;
    const ideas =
      turn || !view.requirements.length
        ? []
        : view.drafted
          ? ['What will they ask me?', 'Shorten the summary', 'I want to send it']
          : ['What are my weak points here?', 'Draft it as you see fit'];
    if (hints.dataset.ideas === String(ideas)) return;
    hints.dataset.ideas = String(ideas);
    hints.replaceChildren(...ideas.map((idea) => button(idea, () => say(idea), { kind: 'hint' })));
  }

  return {
    element,
    pointAt,
    show(nextView, nextTurn) {
      const first = !view;
      if (nextTurn && nextTurn.doing !== turn?.doing) began = Date.now();
      const viewChanged = nextView !== view;
      view = nextView;
      turn = nextTurn;
      if (viewChanged) keepEnd(drawLog);
      drawLive();
      drawComposer();
      if (first) talk.scrollTop = talk.scrollHeight;
    },
    close() {
      clearInterval(clock);
      unsent.set(offer, box.value);
    },
  };
}
