# Graph Report - PDFviewer  (2026-12-19)

## Corpus Check
- Corpus is ~18,682 words - fits in a single context window. You may not need a graph.

## Summary
- 536 nodes · 1100 edges · 22 communities (11 shown, 11 thin omitted)
- Extraction: 87% EXTRACTED · 13% INFERRED · 0% AMBIGUOUS · INFERRED: 143 edges (avg confidence: 0.86)
- Token cost: 92,985 input · 0 output

## Community Hubs (Navigation)
- Document Loading & Rendering
- App Helpers & Entry Point
- Settings & Document State
- Main Window
- Appearance & Documented Features
- Discord Rich Presence
- Chapter Detection
- Windows Build Workflow
- Contents Panel
- Caveman Agent Rules
- Footnote Analysis
- Footnotes Panel
- View Input & Scrolling
- Package Root
- Pytest

## God Nodes (most connected - your core abstractions)
1. `DocumentView` - 61 edges
2. `MainWindow` - 50 edges
3. `Document` - 33 edges
4. `OptionsDialog` - 21 edges
5. `PDFviewer` - 21 edges
6. `FootnotesPanel` - 19 edges
7. `ControlsDialog` - 18 edges
8. `Caveman Response Style` - 18 edges
9. `NotesPanel` - 17 edges
10. `DocumentState` - 15 edges

## Surprising Connections (you probably didn't know these)
- `HeadingDetector` --implements--> `Heading Font-Size Chapter Detection (best effort)`  [INFERRED]
  pdfviewer/chapters.py → ROADMAP.md
- `HeadingDetector` --implements--> `Contents Panel`  [INFERRED]
  pdfviewer/chapters.py → README.md
- `OptionsDialog` --implements--> `Options (Ctrl+,)`  [INFERRED]
  pdfviewer/dialogs.py → README.md
- `ControlsDialog` --implements--> `Controls (Ctrl+K)`  [INFERRED]
  pdfviewer/dialogs.py → README.md
- `PasswordRequired` --implements--> `Password-Protected PDFs`  [INFERRED]
  pdfviewer/document.py → README.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Caveman rule set mirrored across agent hosts** — agents_caveman_instructions, clinerules_caveman_cline_caveman_rule, github_copilot_instructions_copilot_caveman_instructions, opencode_agents_opencode_caveman_instructions, windsurf_rules_caveman_windsurf_caveman_rule [INFERRED 0.95]
- **PDFviewer rendering and UI stack** — readme_pdfviewer, readme_pymupdf, readme_mupdf, readme_pyside6, readme_qt [EXTRACTED 1.00]
- **Smart footnotes feature across docs and code** — readme_footnotes, roadmap_phase_7_smart_footnotes, roadmap_footnote_hover_target_rules, pdfviewer_footnotes, pdfviewer_panels_footnotespanel [INFERRED 0.85]

## Communities (22 total, 11 thin omitted)

### Community 0 - "Document Loading & Rendering"
Cohesion: 0.06
Nodes (18): Document, PasswordRequired, Password-Protected PDFs, at(), notes_pdf(), test_epub_notes_follow_their_links(), test_finding_notes_and_marks(), test_hover_lights_and_click_jumps() (+10 more)

### Community 1 - "App Helpers & Entry Point"
Cohesion: 0.08
Nodes (20): discord_activity(), duration(), fit(), main(), plural(), _smoke_test(), status_parts(), chapter_at() (+12 more)

### Community 2 - "Settings & Document State"
Cohesion: 0.07
Nodes (25): document_key(), DocumentState, folder(), _read(), Settings, _write(), files(), press() (+17 more)

### Community 3 - "Main Window"
Cohesion: 0.07
Nodes (4): MainWindow, HeadingDetector, test_own_keys_replace_the_defaults(), test_timer_counts_pauses_and_persists()

### Community 4 - "Appearance & Documented Features"
Cohesion: 0.07
Nodes (33): wallpaper(), AGPL Licence Constraint, Back Navigation (Alt+Left, Backspace), Background Colour / Picture (blur, opacity, pinned top-left), Contents Panel, Controls (Ctrl+K), Dark Mode (smart: pictures keep colours, scans inverted), Discord Rich Presence (+25 more)

### Community 5 - "Discord Rich Presence"
Cohesion: 0.07
Nodes (10): Connection, pipe_paths(), Presence, upload(), discord(), FakeDiscord, test_no_discord_running(), test_upload_sends_a_form_litterbox_accepts() (+2 more)

### Community 6 - "Chapter Detection"
Cohesion: 0.09
Nodes (16): chapter_level(), contents_page(), contents_titles(), from_contents(), find(), plain(), book_with_contents_page(), test_chapter_level_skips_a_lone_book_title() (+8 more)

### Community 7 - "Windows Build Workflow"
Cohesion: 0.07
Nodes (29): runs-on, steps, timeout-minutes, GH_TOKEN, jobs, build, name, on (+21 more)

### Community 8 - "Contents Panel"
Cohesion: 0.11
Nodes (4): ContentsPanel, favourite_key(), highlight_target(), NotesPanel

### Community 9 - "Caveman Agent Rules"
Cohesion: 0.13
Nodes (8): ASD-STE100 (Simplified Technical English), AGENTS.md Caveman Instructions, caveman-begin / caveman-end Managed Block, Caveman Mode Switch (/caveman, /ultracave, /megacave; stop: 'stop caveman' / 'normal mode'), Cline Caveman Rule (.clinerules), GitHub Copilot Caveman Instructions, OpenCode Caveman Instructions (.opencode/AGENTS.md), Windsurf Caveman Rule (trigger: always_on)

### Community 10 - "Footnote Analysis"
Cohesion: 0.13
Nodes (6): analyse(), area(), ends_sentence(), is_raised(), is_stuck_small(), line_boxes()

## Knowledge Gaps
- **5 isolated node(s):** `pdfviewer`, `ASD-STE100 (Simplified Technical English)`, `Qt`, `PyInstaller`, `pytest`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 174 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **11 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `DocumentView` connect `View Input & Scrolling` to `App Helpers & Entry Point`, `Main Window`, `Appearance & Documented Features`, `Footnote Analysis`, `Tile Rendering Cache`, `Hit Testing & Hover`, `Zoom & Layout`, `Jumps & Flash`, `Selection & Mark Painting`, `Back History`, `Point Positioning`?**
  _High betweenness centrality (0.251) - this node is a cross-community bridge._
- **Are the 12 inferred relationships involving `MainWindow` (e.g. with `HeadingDetector` and `ControlsDialog`) actually correct?**
  _`MainWindow` has 12 INFERRED edges - model-reasoned connections that need verification._
- **What connects `pdfviewer`, `ASD-STE100 (Simplified Technical English)`, `Qt` to the rest of the system?**
  _5 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Document Loading & Rendering` be split into smaller, more focused modules?**
  _Cohesion score 0.06453634085213032 - nodes in this community are weakly interconnected._
- **Why does `MainWindow` connect `Main Window` to `Document Loading & Rendering`, `App Helpers & Entry Point`, `Settings & Document State`, `Appearance & Documented Features`, `Discord Rich Presence`, `Contents Panel`, `Footnotes Panel`, `View Input & Scrolling`?**
  _High betweenness centrality (0.215) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `OptionsDialog` (e.g. with `MainWindow` and `Options (Ctrl+,)`) actually correct?**
  _`OptionsDialog` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Should `App Helpers & Entry Point` be split into smaller, more focused modules?**
  _Cohesion score 0.07532467532467532 - nodes in this community are weakly interconnected._