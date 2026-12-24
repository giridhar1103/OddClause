---
name: OddClause
description: Finds where a set of business documents disagree and shows both original pages with the sentences marked.
colors:
  copy-white: "oklch(0.995 0.004 255)"
  copy-canary: "oklch(0.935 0.112 98)"
  copy-pink: "oklch(0.905 0.052 8)"
  carbon: "oklch(0.215 0.052 278)"
  desk: "oklch(0.966 0.008 262)"
  well: "oklch(0.925 0.013 268)"
  line: "oklch(0.885 0.02 272)"
  edge: "oklch(0.74 0.035 274)"
  hover: "oklch(0.952 0.013 266)"
  transfer-ink: "oklch(0.255 0.088 277)"
  body-ink: "oklch(0.37 0.072 277)"
  soft-ink: "oklch(0.455 0.055 277)"
  canary-shade: "oklch(0.42 0.075 72)"
  pink-shade: "oklch(0.42 0.08 8)"
  form-red: "oklch(0.53 0.205 25)"
  form-red-soft: "oklch(0.955 0.03 20)"
  form-red-line: "oklch(0.82 0.09 22)"
  ballpoint: "oklch(0.47 0.2 266)"
  highlighter: "oklch(0.9 0.15 97)"
  highlighter-soft: "oklch(0.97 0.06 98)"
  green: "oklch(0.48 0.11 158)"
  amber: "oklch(0.5 0.115 62)"
  purple: "oklch(0.48 0.17 300)"
typography:
  display:
    fontFamily: "Figtree Variable, Figtree, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(2.5rem, 4.4vw, 4.25rem)"
    fontWeight: 820
    lineHeight: 1
    letterSpacing: "-0.036em"
  headline:
    fontFamily: "Figtree Variable, Figtree, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(2rem, 3.7vw, 3.125rem)"
    fontWeight: 760
    lineHeight: 1.02
    letterSpacing: "-0.032em"
  title:
    fontFamily: "Figtree Variable, Figtree, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "1.1875rem"
    fontWeight: 720
    lineHeight: 1.25
    letterSpacing: "-0.018em"
  lead:
    fontFamily: "Figtree Variable, Figtree, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "1.1875rem"
    fontWeight: 400
    lineHeight: 1.5
  body:
    fontFamily: "Figtree Variable, Figtree, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.55
    letterSpacing: "-0.004em"
  label:
    fontFamily: "Figtree Variable, Figtree, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.3
  figure:
    fontFamily: "Figtree Variable, Figtree, system-ui, -apple-system, Segoe UI, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 720
    letterSpacing: "-0.025em"
    fontFeature: "tnum"
  typed:
    fontFamily: "Courier Prime, Courier New, ui-monospace, monospace"
    fontSize: "1.1875rem"
    fontWeight: 700
    letterSpacing: "0"
  quoted:
    fontFamily: "Courier Prime, Courier New, ui-monospace, monospace"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.55
    letterSpacing: "0"
  code:
    fontFamily: "JetBrains Mono Variable, ui-monospace, Menlo, monospace"
    fontSize: "0.75rem"
    fontWeight: 400
    letterSpacing: "0"
rounded:
  box: "1px"
  sheet: "2px"
  r-1: "3px"
  r-2: "5px"
  r-3: "7px"
  r-4: "10px"
  r-5: "12px"
  pill: "99px"
spacing:
  gutter: "24px"
  gutter-phone: "16px"
  section: "clamp(72px, 9vw, 128px)"
  section-phone: "64px"
  field-inset: "20px"
  control-gap: "10px"
components:
  button-primary:
    backgroundColor: "{colors.transfer-ink}"
    textColor: "{colors.copy-white}"
    typography: "{typography.body}"
    rounded: "{rounded.r-2}"
    padding: "0 16px"
    height: "42px"
  button-primary-big:
    backgroundColor: "{colors.transfer-ink}"
    textColor: "{colors.copy-white}"
    rounded: "{rounded.r-3}"
    padding: "0 22px"
    height: "50px"
  button-quiet:
    backgroundColor: "{colors.copy-white}"
    textColor: "{colors.transfer-ink}"
    rounded: "{rounded.r-2}"
    padding: "0 16px"
    height: "42px"
  button-quiet-hover:
    backgroundColor: "{colors.hover}"
  form-copy:
    backgroundColor: "{colors.copy-white}"
    textColor: "{colors.transfer-ink}"
    rounded: "{rounded.sheet}"
    padding: "0 20px"
  field-value:
    textColor: "{colors.transfer-ink}"
    typography: "{typography.typed}"
  page-clip:
    backgroundColor: "{colors.copy-white}"
    rounded: "{rounded.sheet}"
  kind-chip:
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "2px 9px"
  kind-chip-disagree:
    backgroundColor: "{colors.form-red-soft}"
    textColor: "{colors.form-red}"
---

# Design System: OddClause

## Overview

**Creative North Star: "The Carbonless Form"**

OddClause is drawn as a multi-part business form: a cool white original, a canary copy, a pink copy, and the dark carbon interleaf between them. Every document in a set is one copy of the same form, so the whole interface asks one question a clerk would ask of a pad of carbon copies: do the copies still say the same thing? Text is carbon transfer ink, a blue-violet near-black. The visitor writes in ballpoint blue. Red is the form number printed in the corner, and in this system it appears only where copies disagree.

The landing page is the form itself. Each section is one copy (white, canary, pink, or the carbon interleaf, with a desk-grey back page for fine print), and sections join on a micro-perforated edge. The hero is a register of real findings: the copies slide into register, a red pencil line sweeps across them, any value that disagrees slips out of line and gets a hand-drawn red ring. The app screens use the same paper, inks, type and small radii in a quieter working layout, with the copy colours held back for the landing page.

Printed matter (headings, labels, interface, measurements) is Figtree. Anything typed into a form or quoted verbatim from a document is Courier Prime. That split is the main typographic idea and it is never blurred.

**Key Characteristics:**
- Paper grounds in three copy colours plus one carbon section; no decorative gradients.
- One ink family (blue-violet) carrying every text step; secondary text on a coloured copy is a dark shade of that copy.
- Red reserved for disagreement and the logo's slipped line; ballpoint blue for the visitor's own marks; canary highlighter for found text.
- Figtree for print, Courier Prime only for verbatim document values and quotes, JetBrains Mono for technical labels.
- Square-cut paper: 1 to 2px on sheets and boxes, 3 to 12px on controls, pills only for chips, meters and tracks.
- Soft, low, negatively spread shadows under sheets; motion only on the landing page, settled statically under reduced motion.

## Colors

A paper-and-ink palette: three copy colours and a carbon sheet, one tinted ink family for text, and three marking colours with strict jobs.

### Primary
- **Transfer Ink** (oklch(0.255 0.088 277)): headings, primary text, the primary button fill, checkbox and pager fills, rules mixed at 14 to 25 percent for hairlines on paper.
- **Body Ink** (oklch(0.37 0.072 277)): running text and descriptions.
- **Soft Ink** (oklch(0.455 0.055 277)): secondary text, page numbers, field labels on white and desk grounds.

### Secondary
- **Form-Number Red** (oklch(0.53 0.205 25)): the ring around a disagreeing value, the sweep line, the X in a refusal box, the critical finding square, "Numbers differ" and other disagreement wording, open-finding counts, and the slipped line in the logo. Soft (oklch(0.955 0.03 20)) and line (oklch(0.82 0.09 22)) variants back chips and table rows that differ.
- **Ballpoint Blue** (oklch(0.47 0.2 266)): the focus ring, the text caret, the drop-zone outline while dragging, pressed icon toggles (on its own soft tint), the tint on pipeline steps that call an LLM, and the accuracy heatmap.

### Tertiary
- **Canary Highlighter** (oklch(0.9 0.15 97)): found text only. Drawn as a band from 14 to 90 percent of the line height behind `mark`, as the wipe across a located sentence on a page image, and as the text selection colour.

### Neutral
- **Copy White** (oklch(0.995 0.004 255)): the original, and the paper of every card, sheet and panel in the app.
- **Copy Canary** (oklch(0.935 0.112 98)) and **Copy Pink** (oklch(0.905 0.052 8)): landing sections and the second and third hero copies.
- **Carbon** (oklch(0.215 0.052 278)): the interleaf section ("how it works"); it switches its contents to the night tokens.
- **Desk** (oklch(0.966 0.008 262)): the page behind everything, the hero ground, the fine-print section and sidebars.
- **Well, Line, Edge, Hover**: recessed fills, hairlines, stronger hairlines and scrollbar thumbs, and hover fills, all tinted toward the ink hue.
- **Canary Shade** (oklch(0.42 0.075 72)) and **Pink Shade** (oklch(0.42 0.08 8)): secondary text on canary and pink copies in the light theme.
- **Meanings** green, amber and purple sit near the same lightness as the red so none outshouts it: resolved or prevailing, unsure or related, out of date or superseded.

### Night
Night is the carbon sheet. Paper turns to tinted carbon (copy white becomes oklch(0.235 0.048 278), desk oklch(0.19 0.042 278)), ink turns to the pale transfer (oklch(0.965 0.012 272)), red lifts to oklch(0.72 0.16 25) and ballpoint to oklch(0.79 0.12 266). Canary and pink landing sections become carbon paper with a 10px inset band of their copy colour along the top edge. The hero's copies stay real paper with dark ink in both themes.

### Named Rules
**The Disagreement Rule.** Red marks only a place where copies disagree, plus the logo's slipped line. If removing the red would not hide a conflict, it should not be red.

**The Same-Hue Shade Rule.** Secondary text on a coloured copy is a dark shade of that copy's hue, never a neutral grey.

**The Written-Not-Printed Red Rule.** On the pink copy red is drawn (rings, X boxes), not set as text; red words sit on white, desk or carbon grounds where they clear AA.

## Typography

**Print Font:** Figtree Variable (self-hosted via Fontsource, with Figtree and system-ui fallbacks). A friendly, upright grotesque set very heavy and tight at display sizes, like the bold printed headings on a form.

**Typed Font:** Courier Prime 400 and 700 (self-hosted). The typewriter that filled in the form: used only for values and quotes taken verbatim from documents.

**Technical Font:** JetBrains Mono Variable (self-hosted), for code, model names, stage technology labels and data-type tags.

### Hierarchy
- **Display** (820, clamp(2.5rem, 4.4vw, 4.25rem), line-height 1, -0.036em, max 16ch): the hero headline. The refusal and closing statements use the same weight at clamp(2.4rem, 5.6vw, 5rem) and clamp(2.4rem, 5.2vw, 4.6rem) with -0.04em and -0.034em. Tracking eases to -0.028em under 640px.
- **Headline** (760, clamp(2rem, 3.7vw, 3.125rem), line-height 1.02, -0.032em, balanced): section headings on the landing page. App page headings use 620 to 680 at -0.022em.
- **Title** (720, 1.1875rem, -0.018em): pipeline step names, abilities, refusal items (1.3125rem), the hero caption (1.375rem, -0.022em).
- **Lead** (400, 1.1875rem, line-height 1.5, 44 to 58ch): the hero lead and section introductions.
- **Body** (400, 16px, line-height 1.55, -0.004em): everything else. Paragraphs use `text-wrap: pretty`.
- **Label** (600, 0.75rem to 0.8125rem): field labels, step numbers, page references. In app finding rows, meta labels use all-small-caps at 0.045em tracking.
- **Figure** (720, 1.75rem, -0.025em, tabular numerals): measured results. All measurements, counts and timings are Figtree with `font-variant-numeric: tabular-nums`.
- **Typed** (Courier Prime 700, 1.1875rem, 1rem on phones, tracking 0): a value written into a form field.
- **Quoted** (Courier Prime 400, about 0.9375rem, line-height 1.42 to 1.55, tracking 0): sentences quoted from a document, in the hero copies, finding sides, sources and verdicts.

### Named Rules
**The Typewriter Rule.** Courier Prime is only for words that came out of a document. A number the system measured is printed, so it is Figtree with tabular numerals.

## Layout

The landing page is a stack of full-bleed sections (`.part`), each with a centred 1200px inner column and 24px side gutters (16px under 640px). Vertical rhythm per section is clamp(72px, 9vw, 128px), 64px on phones; the fine-print back page uses clamp(48px, 6vw, 80px) and the closing stub clamp(80px, 10vw, 144px). Section introductions hold to 780px with paragraphs at 58ch.

The hero is a two-column grid (0.92fr text, 1.08fr register) with a gap of clamp(36px, 5vw, 84px), at least the viewport height less the 64px header, capped at 860px. Under 1080px every two-column block (hero, refusals, cases, proof) collapses to one column, the seven-step pipeline turns from columns into rows, abilities go from three columns to two and the stack list from five to three. Under 640px all grids are single column. Everything holds at 375px.

The sticky header sits on desk with a hairline under it, at 1240px wide. App screens use a fixed frame: a 52px bar, a 184px sidebar that collapses to icons under 1250px and to a bottom bar under 900px, a resizable panel and the page viewer. App content outside the frame centres at 1160px.

Spacing comes from a small set of observed steps: 4, 6, 8, 10, 12, 14, 16, 18, 22, 24, 26px, with clamps for section-level gaps.

## Elevation & Depth

Depth is paper lying on a desk: low, soft, cool shadows that fall downward with negative spread, plus a hairline ring in ink at 14 to 16 percent so paper edges read without borders. Nothing glows, nothing uses a hard offset.

**Shadow Vocabulary:**
- `--shadow-1`: 0 1px 1px oklch(0.25 0.06 277 / 0.08), 0 0 0 1px oklch(0.25 0.06 277 / 0.05). Buttons, inputs, resting cards.
- `--shadow-2`: 0 1px 2px oklch(0.25 0.06 277 / 0.08), 0 12px 28px -16px oklch(0.25 0.06 277 / 0.3). Hovered buttons and sources, the current finding.
- `--shadow-3`: 0 2px 4px oklch(0.25 0.06 277 / 0.07), 0 30px 60px -24px oklch(0.25 0.06 277 / 0.38). Dialogs, menus, popovers, toasts, page sheets.
- Hero copy: 0 0 0 1px ink at 14 percent, 0 1px 1px shade at 0.06, 0 18px 36px -22px shade at 0.42.
- Landing card (case panel, page clip): 0 0 0 1px ink at 14 to 15 percent, 0 24px 48px -30px shade at 0.45 to 0.5.
- `--sheen`: inset 0 1px 0 white at 0.12 on filled buttons.

At night every shadow is plain black at higher opacity (0.4 to 0.8) and the sheen drops to 0.06.

## Shapes

Forms are cut square. Sheets, page clips, cases, ruled navigation and proof figures use 1 to 2px corners; checkbox-like marks use 1px. Controls step through 3, 5, 7, 10 and 12px (`--r-1` to `--r-5`): 5px for buttons and inputs, 7px for big buttons, textareas and grouped panels, 10px for dialogs and popovers. Fully round shapes are kept for kind chips, the meter, count badges, progress tracks and status dots.

Section joins are perforated: every section after the first is masked along its top edge with a row of 1.6px holes every 8px (`radial-gradient` mask), so the ground of the section above shows through. Hairlines are ink mixed into transparency rather than grey lines, so they take on each copy's colour.

## Components

### Buttons
Ink on paper, like a rubber stamp.
- **Primary:** transfer-ink fill, copy-white text, 580 weight, 42px tall, 0 16px padding, 5px radius, `--shadow-1` plus sheen. Hover mixes the ink 14 percent toward paper and lifts to `--shadow-2`; active nudges down 0.5px; disabled drops to 0.45 opacity.
- **Big:** 50px tall, 0 22px padding, 1.0625rem, 7px radius. Used for the hero and closing calls to action.
- **Quiet:** copy-white fill, ink text, inset 1px line ring; hover fills with hover tint and strengthens the ring to edge.
- **Text link:** 650 weight, underline in edge colour at 4px offset; the trailing arrow moves 3px right on hover.

### Ruled navigation
On the landing page the header navigation is the form's first row of ruled cells: one 1px ink-at-22-percent box, 2px corners, cells separated by inset 1px rules, 7px 14px padding, no radius on cells. App screens use the plain rounded nav.

### Signature: the register
The hero stack. Up to three copies (white, canary, pink), one per document, sit in register on one left edge; each lower copy is taller and starts 4px higher so a sliver of its top edge shows. Each copy has a header (document name in 680 weight, page number in soft ink), a Courier quote with the found words highlighted, and a field strip: a 0.75rem label row and a typed Courier value. Only a value that disagrees is out of line (16px right and 4px up on canary, 8px left and 4px down on pink) and ringed by a hand-drawn red SVG loop (1.7px stroke, round caps). A 2px red sweep line crosses the stack. Below sits a caption (title, red disagreement kind, two-line explanation, link to the pages) and a pager of 13px square checkboxes, outlined 1.5px in ink and filled in ink when current.

### Refusal list
Each item has a 16px form box with a 1.5px ink border and a red X drawn from two 45-degree gradients, a 1.3125rem title and body text at 56ch.

### Page clip
A white figure with a caption row (document, page), a cropped page image, and a value row with a Courier value. The located sentence is lit with canary at 55 percent in multiply blend with a 2px red underline beneath.

### Case tabs and panel
On canary, a list of audiences as tabs; the selected tab becomes white paper joined to the white case panel (clip-path hides the shared edge). The panel shows document thumbnails (1px corners, lift and -0.6 degree turn on hover), found items with an arrow, and a footer with a primary button.

### Kind chips
Pills (2px 9px, 0.75rem, 580 weight) on a soft tint with text in the matching meaning colour and a 1px inset ring of current colour at 14 percent: red for contradictions, numbers that differ and critical; purple for outdated or duplicate; amber for unsure or missing; green for done.

### Findings list (app)
Rows with a 7px dot marker beside the title (edge, amber for unsure, green for done); a critical finding gets an 8px red square like a ticked form box. The current row is white paper with `--shadow-2`. Sides of a finding are shown in two columns of Courier quotes.

### Inputs
Textareas and fields: 1px line border, 7px radius, paper fill, `--shadow-1`; focus strengthens the border to edge and the 2px ballpoint focus ring shows at 0 offset. Checkboxes use the native control with `accent-color` ink.

### Focus
Every focusable element gets a 2px solid ballpoint outline with a 2px offset (0 for inputs).

## Motion

Motion lives on the landing page only, through GSAP 3 with `@gsap/react` and ScrollTrigger, loaded with the landing chunk. App screens use CSS only: state transitions of 120, 200 and 340ms on `cubic-bezier(0.16, 1, 0.3, 1)` or `cubic-bezier(0.2, 0.7, 0.2, 1)`, and a few short keyframes (a page sheet dealt in over 0.5s, found blocks over 0.35s, dialogs popping over 200ms, a breathing working state).

- **The register sequence**, once per finding: the stack fades in (0.2s), copies arrive from a fan about their bottom-right corner (1.3s, power3.out, 0.1s stagger), the red sweep crosses (0.9s, power2.inOut), disagreeing values slip out of line (0.4s, power2.out), rings draw (0.55s, power2.out, 0.16s stagger), the caption rises 10px (0.6s), the settled state holds 4.2s, then the copies lift away (0.45s, power2.in) and the next finding begins. It starts after fonts load. Hover or focus on the register pauses it; a pointer already resting there gets the settled state.
- **Scroll fan**: above 1080px, scrolling the hero away spreads the plies apart (30px across and 6px down per ply) through a `--sep` custom property.
- **One-time reveals**: case pages deal in (14px rise, 0.5s, 0.05s stagger), the canary highlight wipes across each located sentence (0.7s), pipeline steps press in from 0.3 opacity and 2px blur (0.5s), and proof bars grow from zero (0.9s).
- **Reduced motion** shows the settled register and every final state statically; CSS animations and transitions are switched off.

## Do's and Don'ts

### Do:
- **Do** set every text pair to at least AA; on canary and pink use the copy's own dark shade (oklch(0.42 0.075 72), oklch(0.42 0.08 8)) for secondary text.
- **Do** keep red for disagreement: rings, the sweep, refusal X boxes, critical markers, "Numbers differ" wording and the logo's slipped line.
- **Do** use ballpoint blue (oklch(0.47 0.2 266)) for focus, caret and the visitor's own active marks.
- **Do** set verbatim document values and quotes in Courier Prime with 0 tracking, and every measured number in Figtree with tabular numerals.
- **Do** cut sheets square (1 to 2px) and join landing sections with the perforated edge.
- **Do** scope landing styles under `.land` so its generic class names never reach the app.
- **Do** self-host every font; the CSP allows no external font or script hosts.
- **Do** give every animated element a settled static state for reduced motion.

### Don't:
- **Don't** use red for status, decoration, progress or emphasis that is not a disagreement.
- **Don't** set Courier Prime on measurements, counts, headings or interface labels.
- **Don't** use neutral grey for secondary text on a coloured copy.
- **Don't** set red text on the pink copy; draw it instead.
- **Don't** round sheets and cards like app cards (no 12px-plus radius on paper), and don't use pills outside chips, meters, badges and tracks.
- **Don't** use glows, decorative gradient fills or hard offset shadows; paper shadows are soft and fall downward.
- **Don't** bring GSAP or scroll-driven motion into the app screens; they move with short CSS transitions and keyframes only.
- **Don't** let the hero copies turn dark at night; they stay paper with dark ink.
