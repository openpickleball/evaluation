// SPDX-License-Identifier: AGPL-3.0-or-later
// The layout of a report's PDF. All its words come from report.json as data, so nothing in
// a report is ever read as Typst. report_pdf.py compares the PDF with those words.
#let report = json("report.json")

#set document(title: report.title, date: none)
#set page(paper: "us-letter", margin: 0.9in, numbering: "1 / 1")
#set text(font: "Libertinus Serif", size: 10.5pt, lang: "en", hyphenate: false, ligatures: false)
#set par(leading: 0.62em, spacing: 1em)
#set list(spacing: 0.75em)
#show heading: set block(above: 1.6em, below: 0.8em)
#show heading.where(level: 1): set text(size: 18pt)
#show heading.where(level: 2): set text(size: 14pt)
#show heading.where(level: 3): set text(size: 11.5pt)

#let pad = 4pt
#let table-sizes = (9pt, 8.5pt, 8pt, 7.5pt, 7pt, 6.5pt, 6pt)

// A line can break between two boxes, and no character is added there.
#let draw-piece(piece) = {
  let body = text(piece.text)
  if piece.code { body = text(font: "DejaVu Sans Mono", size: 0.82em, body) }
  if piece.bold { body = strong(body) }
  if piece.boxed { box(body) } else { body }
}
#let draw-line(words) = words.map(word => word.map(draw-piece).join()).join(" ")

// The widths of a table's columns, or none when a word would not fit at this size. Each
// column has room for its widest word. One that needs more shares what is left.
#let column-widths(rows, size, total) = {
  let width(body, header) = measure(text(size: size, if header { strong(body) } else { body })).width
  let columns = range(rows.first().len())
  let widest(look) = columns.map(at => calc.max(
    ..rows.enumerate().map(((number, row)) => look(row.at(at), number == 0)),
  ))
  let least = widest((cell, header) => calc.max(0pt, ..cell.map(word => {
    let parts = if word.any(piece => piece.boxed) { word.map(piece => (piece,)) } else { (word,) }
    calc.max(..parts.map(part => width(draw-line((part,)), header)))
  })))
  let full = widest((cell, header) => width(draw-line(cell), header))
  // The last bit keeps rounding from wrapping a cell that just fits.
  let extra = 2 * pad + 0.1pt
  let room = total - columns.len() * extra
  if least.sum() > room { return none }
  // The columns get the same width, but none gets more than it needs or less than its words.
  let (low, high) = (0pt, room)
  let at-most(limit) = columns.map(at => calc.max(least.at(at), calc.min(full.at(at), limit)))
  if full.sum() <= room { low = room } else {
    for _ in range(40) {
      let middle = (low + high) / 2
      if at-most(middle).sum() <= room { low = middle } else { high = middle }
    }
  }
  at-most(low).map(one => one + extra)
}

#let draw-table(rows) = layout(space => {
  let widths(size) = column-widths(rows, size, space.width)
  let size = table-sizes.find(size => widths(size) != none)
  if size == none { panic("a table is too wide for the page") }
  // The styles are set in here, because measure does not see one that is set beside it.
  let draw(..body) = {
    set text(size: size)
    show table.cell.where(y: 0): set text(weight: "bold")
    table(
      columns: widths(size),
      inset: (x: pad, y: 3.5pt),
      align: left + top,
      stroke: (_, y) => (bottom: if y == 0 { 0.8pt + luma(40%) } else { 0.4pt + luma(80%) }),
      table.header(..rows.first().map(draw-line)),
      ..body,
    )
  }
  // The header is repeated on each page, so a tall one leaves no room for the rows.
  if measure(draw(), width: space.width).height > space.height / 2 {
    panic("the header of a table is too tall for the page")
  }
  // A page break inside a row would mix the lines of its cells. So a row stays whole, and
  // one that does not fit below the header would run off the page.
  let whole(row) = row.map(cell => table.cell(breakable: false, draw-line(cell)))
  let body = rows.slice(1).map(whole)
  if body.any(row => measure(draw(..row), width: space.width).height > space.height) {
    panic("a row of a table is too tall for the page")
  }
  draw(..body.flatten())
})

// A figure is as wide as the page, or smaller when it would be too tall for its words.
#let draw-figure(one) = layout(space => {
  let words = text(size: 9pt, fill: luma(35%), draw-line(one.words))
  let gap = 8pt
  let room = space.height - measure(words, width: space.width).height - gap
  if room < space.height / 2 { panic("the words of a figure are too long for the page") }
  let picture(..size) = image(one.file, alt: one.alt, ..size)
  let is-tall = measure(picture(width: space.width)).height > room
  block(breakable: false, {
    set block(above: 0pt, below: 0pt)
    if is-tall { picture(height: room) } else { picture(width: 100%) }
    v(gap, weak: false)
    words
  })
})

#for one in report.blocks {
  if one.kind == "heading" {
    heading(level: one.level, draw-line(one.words))
  } else if one.kind == "paragraph" {
    par(draw-line(one.words))
  } else if one.kind == "list" {
    list(..one.items.map(draw-line))
  } else if one.kind == "table" {
    draw-table(one.rows)
  } else {
    draw-figure(one)
  }
}
