// The CV as it prints.
import { command } from './api.js';
import { button, count, h } from './dom.js';

const LAYOUTS = { typst: 'Typst', latex: 'LaTeX' };
const NEARLY_FULL = 0.85;

// The last pages of each offer stay in view, dimmed, while new ones are set.
const lastPrinted = new Map();

export function pages(view, data) {
  const { cv, proof } = view;
  if (proof?.pages) lastPrinted.set(view.id, proof);
  const printed = lastPrinted.get(view.id);
  const change = (layout) => command(view.id, 'change', { on: cv.revision, edit: { layout } });
  const layouts = Object.entries(LAYOUTS).map(([layout, name]) =>
    button(name, () => change(layout), {
      id: `layout-${layout}`,
      pressed: cv.layout === layout,
      off: Boolean(data.layouts[layout]) && cv.layout !== layout,
    }),
  );
  const missing = Object.entries(data.layouts).filter(([, program]) => program);
  return [
    h(
      'div.tools',
      {},
      h('div.group', { role: 'group', 'aria-label': 'Layout' }, layouts),
      button('Undo', () => command(view.id, 'undo', { on: cv.revision }), {
        id: 'undo',
        off: !view.can_undo,
      }),
      button('Redo', () => command(view.id, 'redo', { on: cv.revision }), {
        id: 'redo',
        off: !view.can_redo,
      }),
      h('span.cap.end', {}, size(proof)),
    ),
    missing.map(([layout, program]) =>
      h('p.soft.small', {}, `${LAYOUTS[layout]} needs the program “${program}”, which is not installed.`),
    ),
    proof?.trouble && trouble(view),
    proof?.fullness > NEARLY_FULL &&
      h('p.soft.small', {}, 'Nearly full: the type is close to the smallest a reader should get.'),
    printed &&
      Array.from({ length: printed.pages }, (_, i) =>
        h(printed === proof ? 'img.sheet' : 'img.sheet.old', {
          src: `/api/proofs/${printed.digest}/${i + 1}`,
          alt: `Page ${i + 1} of your CV. Its text is under Content.`,
        }),
      ),
  ];
}

function size(proof) {
  if (!proof) return 'Setting the type…';
  return proof.trouble ? 'Not printed' : `${count(proof.pages, 'page', 'pages')}, ${proof.type_size} pt`;
}

function trouble({ id, proof }) {
  return h(
    'div.warn',
    { role: 'alert' },
    h('strong', {}, proof.trouble),
    proof.too_long
      ? h('span', {}, 'Drop a statement under Content, or ask Claude to make room.')
      : h(
          'div.acts',
          {},
          button('Try again', () => command(id, 'typeset_again'), { id: 'typeset-again' }),
        ),
  );
}
