"""The site menu, in one place.

    python3 tools/site_nav.py          rewrite the menu bar in every page, and learn.html's topic list

Pages are grouped by what a reader can do there. To add a page, add it to GROUPS and run this.
"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent

GROUPS = [
    ("brain", "Explore the brain", "Zoom through the brain, or slice a real scan.", [
        ("app", "Brain to receptor", "Zoom from the whole brain down to one receptor, and measure a neuron."),
        ("scans", "MRI brain scan", "Slice through a real MRI brain in any direction."),
    ]),
    ("neurons", "How neurons work", "Run the classic models and see drugs at their receptors.", [
        ("spike", "Action potential", "Fire a neuron with the 1952 Hodgkin–Huxley equations."),
        ("synapse", "Dendritic spines", "A 3D model of spines and how their shape changes."),
        ("pharma", "Drugs at the synapse", "How six drug classes act, with real receptor structures."),
        ("timecells", "Time cells", "A model of how the brain could keep track of time."),
        ("conditioning", "Conditioning", "Train, extinguish and test a learning model."),
    ]),
    ("recordings", "Real recordings", "Read real signals from the brain and the heart.", [
        ("recordings", "EEG and ECG", "Real brain and heart recordings you can read."),
        ("sleep", "A night of sleep", "One real night, stage by stage, and what sleep does for memory."),
    ]),
    ("know", "How we know", "The methods, the evidence and the sources behind the site.", [
        ("methods", "Lab methods", "How brain tissue is sliced, stained and imaged."),
        ("evidence", "Neuroplasticity evidence", "What studies of brain rewiring measured, including null results."),
        ("comparative", "Dogs and people", "The same drugs and receptors in two species."),
        ("references", "Sources", "Every source the site cites, checked daily."),
    ]),
]
EXTRA = [("news", "News"), ("about", "About")]
ALL = [p for g in GROUPS for p in g[3]]


def bar(page):
    """The menu bar for one page. Works without scripts: menus are <details> elements."""
    out = ['<div class="bar">', '  <a class="brand" href="index.html" aria-label="Neuroscope home">Neuro<b>scope</b></a>']
    if page == "app":   # Explore has two modes; the switch lives here, not in the site menu
        out += ['  <div class="modes" role="group" aria-label="Mode">',
                '    <button class="tab" id="t-explore" aria-current="true">Explore</button>',
                '    <button class="tab" id="t-analyze" aria-current="false">Analyze</button>', '  </div>']
    out.append('  <nav class="tabs" aria-label="Site">')
    for key, name, _, pages in GROUPS:
        here = any(p[0] == page for p in pages)
        out.append('    <details class="menu" name="site-menu"><summary class="tab%s">%s</summary>' % (" on" if here else "", name))
        out.append('      <div class="drop">')
        for slug, label, blurb in pages:
            cur = ' aria-current="page"' if slug == page else ""
            out.append('        <a href="%s.html"%s><b>%s</b><span>%s</span></a>' % (slug, cur, label, blurb))
        out.append('      </div></details>')
    for slug, label in EXTRA:
        cur = ' aria-current="page"' if slug == page else ""
        out.append('    <a class="tab%s" href="%s.html"%s>%s</a>' % (" on" if slug == page else "", slug, cur, label))
    out.append('  </nav>')
    out.append('  <details class="mnav"><summary>Menu</summary>')
    out.append('    <nav class="sheet" aria-label="Site, all pages">')
    for key, name, _, pages in GROUPS:
        out.append('      <p>%s</p>' % name)
        for slug, label, blurb in pages:
            cur = ' aria-current="page"' if slug == page else ""
            out.append('      <a href="%s.html"%s>%s</a>' % (slug, cur, label))
    out.append('      <p>More</p>')
    for slug, label in [("learn", "All topics")] + EXTRA:
        cur = ' aria-current="page"' if slug == page else ""
        out.append('      <a href="%s.html"%s>%s</a>' % (slug, cur, label))
    out += ['    </nav>', '  </details>', '</div>']
    return "\n".join(out)


BAR_RE = re.compile(r'<div class="bar">.*?</div>\n(?=<script src="assets/nav\.js"|\n|<main|<div class="stage"|<!--)', re.S)

def topics():
    """The grouped list for learn.html."""
    out = []
    for key, name, blurb, pages in GROUPS:
        out.append('  <h2 class="serif" id="%s">%s</h2>\n  <p class="sub">%s</p>\n  <ul class="grid small">' % (key, name, blurb))
        for slug, label, text in pages:
            out.append('    <li><a class="topic" href="%s.html">\n      <h3 class="serif">%s</h3>\n      <p>%s</p>\n      <span class="go">Open the page</span></a></li>' % (slug, label, text))
        out.append('  </ul>')
    return "\n".join(out)

def main():
    for path in sorted(ROOT.glob("*.html")):
        s = path.read_text(encoding="utf8")
        if '<div class="bar">' not in s: continue
        new, n = BAR_RE.subn(lambda _: bar(path.stem) + "\n", s, count=1)
        if n != 1: sys.exit("menu bar not found in " + path.name)
        if path.stem == "learn":
            new, n = re.subn(r'<!--topics:start-->.*?<!--topics:end-->', lambda _: "<!--topics:start-->\n" + topics() + "\n  <!--topics:end-->", new, flags=re.S)
            if n != 1: sys.exit("learn.html needs one topics block")
        path.write_text(new, encoding="utf8")
    print("menu written to", len(list(ROOT.glob("*.html"))), "files checked")

if __name__ == "__main__":
    main()
