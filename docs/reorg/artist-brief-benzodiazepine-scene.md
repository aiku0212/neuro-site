# Artist brief (draft): the benzodiazepine scene

Status: draft for the owner. No artist has been contacted. Budget, payment, ownership and reuse terms are the
owner's decisions and are not set here.

## What this piece is
One of six step-by-step scenes on the Pharmacology page (`pharma.html`, "Benzodiazepines"). The reader steps
through it with Back, Play and Next. It replaces a scene drawn in code.

## What the art must show, in order
Each step matches a caption already on the page. The captions do not change.

| Step | Caption title | Must be visible |
|---|---|---|
| 0 | Before the drug | A sending terminal above, a receiving cell below, a gap (the cleft) between. GABA leaving the terminal. A GABA-A receptor in the receiving cell's membrane, drawn as a ring of five subunits around a central pore. Chloride ions passing through the open pore into the cell. |
| 1 | The drug binds its own site | The drug sitting between an alpha and the gamma subunit, outside the membrane. GABA's own sites (between beta and alpha subunits) must be visibly different places. |
| 2 | Little effect alone | Drug bound, no GABA: the pore closed, or nearly closed. No stream of chloride. |
| 3 | Openings come more often | Drug and GABA both bound: the pore opening more often than in step 0. Show frequency, not a wider pore and not longer openings. |
| 4 | Harder to fire | More chloride inside the receiving cell. A simple cue that the cell is further from firing (for example a voltage marker moving more negative). |

## What must be true
- Five subunits: two alpha (same colour), two beta (same colour), one gamma. Colours must match the page's key.
- The drug site and the GABA sites are separate. This is the point of the scene.
- The drug does not open the channel by itself.
- The effect is on how often the channel opens. Longer openings belong to barbiturates and must not be implied.
- Chloride flows into the cell.

## What is uncertain or simplified, and should stay loose
- Subunit shapes. The real structure (PDB 6X3X, Kim et al. 2020, doi 10.1038/s41586-020-2654-5) is on the page
  as a 3D card. The scene is a diagram and should not try to copy it atom for atom.
- That structure also shows diazepam at three more sites inside the membrane. The scene shows only the classical site.
- Sizes, numbers of ions and timing are not to scale. Do not add numbers.

## Sources for the science
- Study RE, Barker JL (1981), PNAS: benzodiazepines raise opening frequency; barbiturates lengthen openings.
- Campo-Soria C, Chang Y, Weiss DS (2006), Br J Pharmacol.
- Löscher W, Rogawski MA (2012), Epilepsia.
- Kim JJ and others (2020), Nature: the structure with diazepam and GABA bound.

## Review before it ships
1. The owner checks each frame against the table above.
2. The same claim check as the rest of the site: a second reader tries to find anything the art implies that the
   sources do not support.
3. A neuroscientist's review, when one is available. Until then the page says it is unreviewed.
The art ships only if it passes 1 and 2.

## Deliverables
- Layered vector files (SVG preferred; AI or Figma with SVG export is fine), one artboard per step, all the same
  size, 16:10, legible at 360 px wide.
- Named layers for each part that changes: terminal, GABA, receptor subunits (5), drug, pore, chloride, voltage cue.
  Parts that do not change must be identical across steps so the page can cross-fade or tween between them.
- Or: a frame sequence per transition (PNG or WebP with transparency, 12 to 24 frames), plus a still for each step.
- Text stays out of the art. Labels and captions are set by the page so they can be translated and read aloud.
- Works on a light background (#f6f7f9). Flat colour, no glow, no neon.
- A reduced-motion version is the five stills.

## Where artist work could help next
Explore (the brain-to-receptor zoom), the dendritic spine model's stills, the antibody diagram on the Methods page,
and the home page pictures. The real MRI, EEG, ECG, sleep recording, micrographs, protein structures and runnable
models stay as they are.
