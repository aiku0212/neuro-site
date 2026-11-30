# Reorganization: audit and status (branch `reorg`, not live)

Last updated 2026-11-30. The live site is unchanged. Nothing here is published until the owner approves.

## 1. Audit of the feedback, against the site as it was on main

| Feedback item | What I found | Where | Outcome |
|---|---|---|---|
| Home page is the evidence review | True. `index.html` was titled "Neuroplasticity Evidence Review". | `index.html` | Review moved to `evidence.html`; new home page written. |
| 11 tabs; best pages not in the menu | True. Scans, Recordings, Sleep, Methods and Conditioning were reachable only through Learn. | every page's `.bar` | One generated menu with 6 entries; every page is in it. |
| Analyze duplicates Explore | True. `app.html#analyze` only switches a mode inside `app.html`. | `app.html`, `setMode()` | One menu entry. The mode switch sits on the Explore page. The old `#analyze` link still works. |
| Learn describes its own history | True: "New pages written for this section", "were here before the Learn section". | `learn.html` | Replaced by the four reader-facing groups, generated from the menu data. |
| Vague labels | True for Time, Comparative, Evidence. | menu | Now "Time cells", "Dogs and people", "Neuroplasticity evidence". |
| Older pages lack inline citations and limits | Being audited now (Spike, Spines, Time, Comparative). | those pages | Pending: see section 4. |
| Missed by the earlier assessment | The news page is rebuilt weekly by a script that checks every link on it; the new menu passes that check. `scripts/apply_review.py` named `index.html` as the review page; now `evidence.html`. The deploy list needed `evidence`. | `scripts/`, workflow | Fixed on the branch. |

## 2. Old links

| Old link | What happens now |
|---|---|
| `https://aiku0212.github.io/neuro-site/` (the address that was shared) | Opens the new home page. A banner above the groups says the review moved and links to it. |
| `.../index.html` | Same as above. |
| `.../app.html#analyze` | Still opens Explore in Analyze mode (checked). |
| Every other page address | Unchanged. |
| Links to a section inside the old home page | None existed: no page, script or test linked to `index.html#...`, and the page did not read the URL hash. |

GitHub Pages cannot send a server redirect, so the banner is the compatibility link for the bare address.

## 3. Browser checks actually run

| Browser | OS / device | How | Result |
|---|---|---|---|
| Chromium (Claude in-app browser) | macOS, MacBook Air | Real browser, 1280 px wide | 17 pages: no script errors, no sideways scroll, all four menus open inside the window, one open at a time, current page marked. |
| Chromium (same) | **Emulated** 375 px width, not a phone | Emulation | 17 pages: no errors, no sideways scroll, Menu sheet lists 16 links and fits. |
| Headless Chrome | macOS | Screenshots at 1280 px | Home page and Explore render as expected. |
| Safari | macOS | **Not run.** Needs the owner to turn on Safari > Settings > Advanced > "Show features for web developers", then Developer > "Allow Remote Automation". I do not change that setting myself. |
| Firefox | | **Not run.** Not installed on this Mac. |
| Physical phone | | **Not run.** None available to me. No iOS simulator is installed either. |

Pages that draw with canvas or WebGL, and so matter most for Safari, Firefox and phones:
`app.html` (canvas), `scans.html` (WebGL 2, NiiVue), `synapse.html` (WebGL, three.js), `pharma.html` (canvas, plus
WebGL in the receptor cards), `spike.html`, `timecells.html`, `conditioning.html`, `recordings.html`, `sleep.html`
and `evidence.html` (canvas). The earlier list of five was the 3D pages plus the first canvas pages; the full list is ten.

## 4. Older pages (Spike, Spines, Time cells, Dogs and people)
Done on this branch. A two-pass audit proposed 95 edits; all were applied. Each page now has citations beside its
claims (29, 43, 33 and 46 citation marks), a "What this can't show" section with six limits, and its own numbered
source list (12, 19, 19 and 21 sources). 47 new sources joined the Sources page. Working interactions were not
changed. The corrections and the claims that could not be supported are in `docs/claim-check.md`.
Not done: a qualified neuroscientist has not read these pages.

## 5. Reader feedback
- About now has a Feedback section linking a GitHub issue form with three questions (what were you trying to
  understand, what can you explain now, where did you get stuck). The home page footer links to it.
- This uses the site's existing channel (GitHub issues). It needs a free GitHub account, which will put off most
  students.
- **Decision for the owner:** choose a no-account form (for example a Google Form you own) if you want more replies.
  I will swap the link. I have not created any account or form.
- Feedback is self-reported and formative. It is not evidence of learning, and no page or abstract says it is.

## 6. Deferred extras
| Item | What exists | Dependency | Done when |
|---|---|---|---|
| Methods Blender clips | Nothing. The page uses real photos. | A storyboard for the cutting clip, about a day of modelling and rendering, and a check that it adds something the photos do not. | A short clip with a poster frame, under 1.5 MB, with Back/Play/Next. |
| Individual brains on Scans | Nothing. | A CC0 OpenNeuro dataset whose T1 scans come defaced and with brain masks, or a brain-extraction tool on this Mac (none installed). The template's mask does not fit individual heads. | Two or three scans, each under 2 MB, licence recorded, switchable in the viewer. |
| Cleaner 3D surface on Scans | Nothing. The 3D view is volume rendering. | A surface mesh from the tissue map (marching cubes), which needs a tool not installed here, then smoothing in Blender. | A mesh under 1.5 MB that the viewer can show in place of the volume. |
| Controlling circuits page | Not built. | Earlier attempts to research it were stopped by the AI safeguards, in two different models. | Outcome recorded: left unbuilt. A short, high-level section could be tried in a fresh session; I have not worked around the block. |

## 7. Drafts awaiting the owner
- `docs/reorg/review-packet.md` and `outreach-draft.md`: for a neuroscientist or educator. Nothing sent. **Scientific sign-off is pending.**
- `docs/reorg/artist-brief-benzodiazepine-scene.md`: the first artist pilot.
- `docs/reorg/contribute-draft.md`: a Contribute section and credit template. Not on the site.
- Decisions needed before any outreach or commission: budget, payment, ownership, reuse licence, contact method.
