// The two-page CV: a narrow rail that holds dates and nothing else, so the text
// gets the rest of the page. `content.json` comes from content.py; `scale`, in it
// or on the command line, shrinks or grows the type, and the <fit> mark at the
// end tells the caller how many pages that took.
#let c = json("content.json")
#let s = float(sys.inputs.at("scale", default: c.at("scale", default: 1)))
#let size = 9.4pt * s
#let lead = 4.1pt * s
#let ink = rgb("#191815")
#let soft = rgb("#55514a")
#let typo(t) = t.replace("'", "’")
#let quiet(body) = text(fill: soft, body)
#let mono(body, ..a) = text(font: "IBM Plex Mono", size: 7.7pt * s, fill: soft, ..a, body)
#let to(url, body) = link(url, underline(offset: 2pt, stroke: 0.4pt + soft, body))

#set document(title: c.name + ", " + c.headline, author: c.name)
#set page(paper: "us-letter", margin: (x: 50pt, top: 42pt, bottom: 44pt), footer-descent: 42%,
  footer: context grid(columns: (1fr, auto), mono(c.name), mono(counter(page).display("1/1", both: true))))
#set text(font: "Inter", size: size, fill: ink, lang: "en", region: "US", hyphenate: false,
  top-edge: 0.76em, bottom-edge: -0.24em, costs: (runt: 400%))
#set par(leading: lead, spacing: lead, linebreaks: "optimized")
#set block(spacing: 0pt)
// Text extraction loses a hyphen at a line end, so hyphenated words do not break.
#show regex("[\w]+(-[\w]+)+"): it => box(it)
#show heading.where(level: 1): it => text(31pt * s, weight: "bold", tracking: -0.035em, it.body)
#show heading.where(level: 2): it => block(width: 100%, above: 13pt * s, below: 6.5pt * s,
  stroke: (top: 0.7pt + ink), inset: (top: 5pt), sticky: true,
  mono(weight: "medium", fill: ink, tracking: 0.06em, upper(it.body)))
#show heading.where(level: 3): it => text(10.6pt * s, weight: "semibold", it.body)
#show heading.where(level: 4): it => text(size, weight: "semibold", it.body)

#let row(rail, body, gap: 0pt, of: size, ..a) = block(above: gap, ..a,
  grid(columns: (49pt * s, 1fr), column-gutter: 8pt,
    { set text(top-edge: 0.76 * of, bottom-edge: -0.24 * of); mono(rail) }, body))
#let marked(runs) = for r in runs {
  let words = typo(r.text)
  if r.style == "bold" { strong(words) } else if r.style == "italic" { emph(words) } else { words }
}
// An icon stands alone where everyone knows it; elsewhere it leads its words.
#let contact(l) = box(link(l.url, {
  box(height: 9.5pt * s, baseline: 1.6pt * s, image("icons/" + l.icon + ".svg", alt: l.name))
  if l.label != "" { h(3.5pt * s); underline(offset: 2pt, stroke: 0.4pt + soft, l.label) }
}))
#let near = lead + 2.4pt * s
#let apart = lead + 6.5pt * s
#let job(position, employer) = block(sticky: true, {
  heading(level: 3, outlined: false, position); if employer != none { text(10.6pt * s, fill: soft)[ #employer] } })
#let points(statements) = for s in statements { block(above: near, breakable: false, marked(s)) }

#line(length: 100%, stroke: 2.4pt + ink)
#block(above: 10pt * s, heading(level: 1, outlined: false, c.name))
#block(above: 5pt * s, grid(columns: (1fr, auto), align: bottom,
  text(12.5pt * s, weight: "medium", c.headline),
  mono({ c.place; for l in c.links { h(11pt * s); contact(l) } })))
#block(above: 10pt * s, marked(c.summary))

== Experience
#let details(t) = {
  points(t.statements)
  for p in t.projects {
    block(above: near, breakable: false, [*#if p.url != "" { to(p.url, p.name) } else { p.name }.* #marked(p.text)])
  }
}
#for (n, j) in c.experience.enumerate() {
  let gap = if n == 0 { 0pt } else { apart }
  if j.teams.len() == 1 {
    let t = j.teams.first()
    // A role told through its projects is the author's own: it names no employer.
    let place = if t.projects == () { (j.employer, t.team).filter(x => x != "").join(", ") } else { none }
    row(j.period, gap: gap, of: 10.6pt * s, { job(j.position, place); details(t) })
  } else {
    row(j.period, gap: gap, of: 10.6pt * s, sticky: true, job(j.position, j.employer))
    for (i, t) in j.teams.enumerate() {
      row(t.period, gap: if i == 0 { near } else { lead + 4.5pt * s }, {
        block(sticky: true, heading(level: 4, outlined: false, t.team))
        details(t)
      })
    }
  }
}

#if c.earlier != () [== Earlier experience]
#for (i, r) in c.earlier.enumerate() {
  row(r.period, gap: if i == 0 { 0pt } else { near }, breakable: false, [*#r.position* #quiet(r.employer.trim(".", at: end) + ".") #marked(r.statement)])
}

#if c.patents + c.publications != () [== Patents and publications]
#for (i, p) in c.patents.enumerate() {
  row(p.date, gap: if i == 0 { 0pt } else { near }, breakable: false,
    [#p.title. #quiet(to(p.url, box[US patent #p.number, #p.status]))])
}
#for p in c.publications {
  row(p.year, gap: near, breakable: false,
    [#p.name. #quiet[#if p.url != "" { to(p.url, emph(p.publisher)) } else { emph(p.publisher) }, #box(if p.well_cited [*cited #p.citations times*] else [cited #p.citations times])]])
}

#if c.skills != () [== Skills]
#for (i, x) in c.skills.enumerate() {
  block(above: if i == 0 { 0pt } else { near }, breakable: false,
    grid(columns: (92pt * s, 1fr), column-gutter: 8pt, strong(x.label), x.keywords.join(", ")))
}

#if c.education != () [== Education]
#for (i, e) in c.education.enumerate() {
  row(e.period, gap: if i == 0 { 0pt } else { near }, breakable: false,
    [*#e.degree, #e.area* #quiet[#e.school, #box(e.location)]])
}

#context [#metadata(here().page()) <fit>]
