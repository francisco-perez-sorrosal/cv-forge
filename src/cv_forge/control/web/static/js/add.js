// An offer the person has already: from a site, a recruiter or a friend.
import { addOffer } from './api.js';
import { announce, h } from './dom.js';
import { closeDrawer, openDrawer } from './drawer.js';
import { addressOf } from './line.js';

// What was typed waits here while the drawer is closed.
const typed = { text: '', whence: '' };

export function openAdding() {
  const keep = (name) => (event) => {
    typed[name] = event.target.value;
  };
  const text = h('textarea', {
    id: 'offer-text',
    rows: 12,
    placeholder: 'The whole posting, as you found it',
    value: typed.text,
    oninput: keep('text'),
  });
  const whence = h('input', {
    id: 'offer-whence',
    placeholder: 'https://www.linkedin.com/jobs/…',
    'aria-describedby': 'about-whence',
    value: typed.whence,
    oninput: keep('whence'),
  });
  const send = h('button.go', { type: 'submit' }, 'Match it with my CV');
  async function add(event) {
    event.preventDefault();
    if (!text.value.trim()) {
      announce('Paste the text of the offer first.');
      text.focus();
      return;
    }
    send.disabled = true;
    const added = await addOffer(text.value, whence.value);
    send.disabled = false;
    if (!added) return;
    Object.assign(typed, { text: '', whence: '' });
    closeDrawer();
    location.hash = addressOf(added.id, 'match');
  }
  openDrawer(
    'Add an offer you have',
    h(
      'form.add',
      { onsubmit: add },
      h('div', {}, h('label.cap', { for: 'offer-text' }, 'The offer'), text),
      h(
        'div',
        {},
        h('label.cap', { for: 'offer-whence' }, 'Where it comes from (optional)'),
        whence,
        h(
          'p.soft.small',
          { id: 'about-whence' },
          'Its link, or a few words such as “a recruiter”. Claude reads the text you paste; it does not open the link.',
        ),
      ),
      h('div.acts', {}, send),
    ),
  );
}
