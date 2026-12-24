---
version: 1
slug: "web-src-home-tsx"
primary_target: "web/src/Home.tsx"
related_targets: ["web/src/landing.css"]
---

# Surface brief: OddClause landing page

Scope: the public landing page (web/src/Home.tsx, landing.css, shared tokens). App screens inherit the palette and type in a restrained Operate register.
Mode: Persuade.
Audience: people who manage a contract, its amendments, orders and invoices; second, hiring managers reading for the engineering.
Job: understand in seconds that OddClause finds where a set of documents disagrees, then upload PDFs or open the live example.
Proof: live sample set findings and page images; benchmark numbers from /api/evals; nothing invented.
Constraints: React 18, Vite, plain CSS, strict CSP (self-hosted fonts only), prefers-reduced-motion, 375px phones, WCAG AA.

## Direction contract

THESIS: A set of documents is a multi-part form whose copies are supposed to match. OddClause is the moment you hold the copies to the light and see one line out of register. Refuses the legal-tech default of navy, gold, serif and a screenshot hero, and the AI default of dark glow.

OWN-WORLD: Carbonless business forms. Grounds are the copies at full strength: cool white original, canary, pink, with the dark carbon interleaf as the one night section. Text is carbon transfer ink (deep blue violet), user actions and focus are ballpoint blue, and form-number red appears only where copies disagree. Hairline field boxes with small corner labels, perforated edges between parts, typed fill-ins in Courier Prime for extracted values only, Figtree for everything printed.

STORY: The visitor sees real terms from the live sample typed onto three copies, watches the copies come into register until one field will not line up, and understands the product. They believe it because every value comes from real pages they can open. They upload PDFs or open the live example.

FIRST VIEWPORT: Left, Figtree heavy headline and one sentence, Upload PDFs (ink button) and Open the live example, the no-account line. Right, three fanned copies (white, canary, pink) of the sample set's payment field and two more fields; on load they slide into register, matched fields align, the conflicting field stays offset and gets a red ring and its finding title. Header and the field labels sit in the form's grid.

FORM: exploded (parts assembled in order), position 3 of the grounded list (reconciliation ledger was assigned; user chose IMPECCABLE'S PICK, carbon copies). seed:e13566ab5f7c5dc2

FINISH: "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"

Signature interaction: register. Copies assemble on load (GSAP timeline), cycle through verified findings, hover holds; scrolling past the hero separates the copies along the same axis (scrubbed, no pinning).
Open decisions: none.
