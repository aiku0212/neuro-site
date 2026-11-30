import base64
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ["index", "evidence", "app", "spike", "synapse", "pharma", "comparative", "timecells", "references", "about",
          "learn", "conditioning", "news", "scans", "recordings", "sleep", "methods"]
NOT_PUBLISHED = ["explore", "morphometry"]


def read(name):
    return (ROOT / f"{name}.html").read_text(encoding="utf8")


class PublicPages(unittest.TestCase):
    def test_every_html_file_is_classified(self):
        found = {path.stem for path in ROOT.glob("*.html")}
        self.assertEqual(found, set(PUBLIC) | set(NOT_PUBLISHED))

    def test_workflow_publishes_exactly_the_public_pages(self):
        workflow = (ROOT / ".github" / "workflows" / "daily-citations.yml").read_text(encoding="utf8")
        listed = re.search(r"for page in ([^;]+);", workflow).group(1).split()
        self.assertEqual(sorted(listed), sorted(PUBLIC))
        self.assertIn("--directory _site", workflow)

    def test_pages_declare_encoding_language_and_viewport(self):
        for name in PUBLIC + NOT_PUBLISHED:
            start = read(name)[:300].lower()
            with self.subTest(page=name):
                self.assertTrue(start.startswith("<!doctype html>"))
                self.assertIn('<html lang="en">', start)
                self.assertIn('<meta charset="utf-8">', start)
                self.assertIn('name="viewport"', start)

    def test_every_page_carries_the_generated_menu(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("site_nav", ROOT / "tools" / "site_nav.py")
        nav = importlib.util.module_from_spec(spec); spec.loader.exec_module(nav)
        grouped = [p[0] for g in nav.GROUPS for p in g[3]]
        # Every public page is in a group, in the extras, or is the home page or the topic list.
        self.assertEqual(sorted(grouped + [e[0] for e in nav.EXTRA] + ["index", "learn"]), sorted(PUBLIC))
        self.assertLessEqual(len(nav.GROUPS) + len(nav.EXTRA), 6)
        for name in PUBLIC:
            page = read(name)
            with self.subTest(page=name):
                # The bar in the file is exactly what the generator writes, so no page drifts.
                self.assertIn(nav.bar(name), page)
                self.assertEqual(page.count('<div class="bar">'), 1)
                bar = nav.bar(name)
                for slug in grouped + ["news", "about", "learn"]:
                    self.assertIn('href="%s.html"' % slug, bar)
                self.assertIn('<a class="brand" href="index.html"', bar)
                # At most one page is marked current in each of the two lists (desktop menus, phone sheet).
                self.assertLessEqual(bar.count('aria-current="page"'), 2)
        self.assertNotIn("#analyze", nav.bar("index"))          # Analyze is a mode inside Explore, not a menu entry
        self.assertIn('id="t-analyze"', nav.bar("app"))
        self.assertIn("if(location.hash==='#analyze') setMode('analyze');", read("app"))   # old shared links still work

    def test_home_page_introduces_the_site_and_links_the_moved_review(self):
        home = read("index")
        for group in ("Explore the brain", "How neurons work", "Real recordings", "How we know"):
            self.assertIn(group + "</h2>", home)
        self.assertEqual(len(re.findall(r'<section class="way"', home)), 4)
        self.assertEqual(len(re.findall(r'<a class="pic"[^>]*><img ', home)), 4)     # one picture per group
        moved = re.search(r'<p class="moved">.*?</p>', home, re.S).group(0)
        self.assertIn('href="evidence.html"', moved)
        self.assertLess(home.index('class="moved"'), home.index('class="ways"'))     # shown before the groups
        for src in re.findall(r'<img src="([^"]+)"', home):
            self.assertTrue((ROOT / src).is_file(), src)
        review = read("evidence")
        self.assertIn("The brain actively limits", review)
        self.assertIn('og:url" content="https://aiku0212.github.io/neuro-site/evidence.html"', review)

    def test_links_stay_on_published_pages(self):
        for name in PUBLIC:
            links = re.findall(r'href="([a-z_-]+)\.html', read(name))
            with self.subTest(page=name):
                self.assertEqual(sorted(set(links) - set(PUBLIC)), [])

    def test_pages_use_the_atlas_design_system(self):
        self.assertTrue((ROOT / "assets" / "atlas.css").exists())
        for name in PUBLIC:
            page = read(name)
            with self.subTest(page=name):
                self.assertIn('href="assets/atlas.css"', page)
                # Only the Atlas palette: no leftover dark or cream page backgrounds.
                self.assertNotRegex(page, r"--(bg|ground):#(0|F2EDE3|F4F0E8)")
                self.assertNotIn("prefers-color-scheme: light", page)

    def test_workflows_are_least_privilege_and_pinned(self):
        files = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
        self.assertGreaterEqual(len(files), 2)
        for path in files:
            workflow = path.read_text(encoding="utf8")
            top = workflow.split("jobs:")[0]
            with self.subTest(workflow=path.name):
                self.assertIn("contents: read", top)
                granted = re.search(r"^permissions:\n((?:[ \t]+.*\n)+)", top, re.M).group(1)
                self.assertNotIn("write", granted)
                for use in re.findall(r"uses: (\S+)", workflow):
                    self.assertRegex(use, r"@[0-9a-f]{40}$")
                self.assertIn("if: failure()", workflow)
                # Composite wrappers can call unpinned actions internally; GitHub then blocks the run.
                self.assertNotIn("uses: actions/upload-pages-artifact", workflow)
                # Only the daily workflow may deploy.
                if path.name != "daily-citations.yml":
                    self.assertNotIn("pages: write", workflow)

    def test_every_page_loads_the_tab_helper(self):
        self.assertTrue((ROOT / "assets" / "nav.js").exists())
        for name in PUBLIC:
            with self.subTest(page=name):
                # The news page shows text from outside feeds and carries no script at all.
                want = 0 if name == "news" else 1
                self.assertEqual(read(name).count('<script src="assets/nav.js" defer></script>'), want)
        self.assertNotIn("<script", read("news"))

    def test_topic_list_groups_every_page_by_what_readers_can_explore(self):
        hub = read("learn")
        block = re.search(r"<!--topics:start-->(.*?)<!--topics:end-->", hub, re.S).group(1)
        for name in PUBLIC:
            if name in ("index", "learn", "news", "about"):
                continue
            with self.subTest(page=name):
                self.assertEqual(block.count('href="%s.html"' % name), 1)
        for old in ("New pages written for this section", "were here before the Learn section", "Models on the rest of the site"):
            self.assertNotIn(old, hub)

    def test_external_scripts_have_integrity(self):
        for name in PUBLIC:
            for tag in re.findall(r"<script[^>]+src=\"https?://[^>]+>", read(name)):
                with self.subTest(page=name):
                    self.assertIn("integrity=", tag)

    def test_workflow_publishes_the_stylesheet(self):
        workflow = (ROOT / ".github" / "workflows" / "daily-citations.yml").read_text(encoding="utf8")
        self.assertIn("cp -R assets _site/", workflow)

    def test_visuals_say_what_they_are(self):
        for name in ["index", "app", "spike", "synapse", "pharma", "comparative", "timecells", "conditioning", "scans", "recordings", "sleep", "methods"]:
            with self.subTest(page=name):
                self.assertRegex(read(name), r'class="fig-kind" data-kind="(schematic|simulation|drawing|measured)"')

    def test_about_names_author_corrections_and_license(self):
        about = read("about")
        self.assertIn("written and maintained by", about)
        self.assertIn("neuro-site/issues/new", about)
        self.assertIn("CC BY 4.0", about)
        self.assertIn("MIT License", about)
        self.assertTrue((ROOT / "LICENSE").read_text(encoding="utf8").startswith("MIT License"))

    def test_internal_plans_are_not_published(self):
        self.assertNotIn("Open problem register", read("comparative"))
        self.assertNotRegex(read("timecells"), r"Project [123]")
        self.assertNotIn("Neural Causality", read("timecells"))
        self.assertTrue((ROOT / "docs" / "open-problem-register.md").exists())
        self.assertTrue((ROOT / "docs" / "time-model-research-plan.md").exists())

    def test_time_page_defines_k_and_draws_a_smooth_chart(self):
        page = read("timecells")
        # The slider says what k does, and the text defines k where it first appears.
        self.assertIn("sharpness k <input", page)
        self.assertIn('aria-describedby="k-def"', page)
        self.assertRegex(page, r'id="k-def">[^<]*<span class="mono">sharpness k</span> sets how sharply')
        self.assertIn("k is a whole number that sets how many times F is differentiated", page)
        # The activity chart is computed per pixel, not on the old fixed 240 by 36 grid.
        self.assertNotIn("COLS = 240", page)
        self.assertIn("rowTS[r] = TMIN * Math.exp(", page)

    def test_scans_page_uses_local_data_and_checked_landmarks(self):
        import gzip, struct
        page = read("scans")
        # The viewer is vendored at a fixed version and matches the published npm build.
        viewer = (ROOT / "assets" / "vendor" / "niivue-0.69.0" / "niivue.umd.js").read_bytes()
        self.assertEqual(base64.b64encode(hashlib.sha384(viewer).digest()).decode(), "Oyof6MyzZMH1tvMLLYFRQLWZtk9Y/WbiL3wkdXzwaCS82xRXXy9U+kRrkDDAVq6E")
        self.assertIn("BSD 2-Clause License", (ROOT / "assets" / "vendor" / "niivue-0.69.0" / "LICENSE").read_text(encoding="utf8"))
        self.assertIn('s.src = "assets/vendor/niivue-0.69.0/niivue.umd.js";', page)
        self.assertNotRegex(page, r'src="https?://')
        # The template's copyright notice ships with the data and appears on the page.
        notice = (ROOT / "assets" / "scans" / "COPYING-ICBM152").read_text(encoding="utf8")
        self.assertIn("Louis Collins", notice)
        self.assertIn("provided that the above copyright notice appear in all copies", " ".join(notice.split()))
        self.assertIn("provided that the above copyright notice appear in all copies", page)
        self.assertTrue((ROOT / "tools" / "scans" / "prep_icbm.py").is_file())
        vols = {}
        for name in ("icbm152-t1-brain", "icbm152-tissue"):
            path = ROOT / "assets" / "scans" / (name + ".nii.gz")
            self.assertLess(path.stat().st_size, 2_500_000)
            raw = gzip.decompress(path.read_bytes())
            dims = struct.unpack("<8h", raw[40:56])[1:4]
            origin = [struct.unpack("<f", raw[292 + 16 * i:296 + 16 * i])[0] for i in range(3)]
            self.assertEqual(struct.unpack("<h", raw[70:72])[0], 2)   # uint8
            vols[name] = (raw[352:], dims, origin)
        self.assertEqual(vols["icbm152-t1-brain"][1:], vols["icbm152-tissue"][1:])
        # Every landmark sits in the tissue its caption describes.
        want = {"Corpus callosum": 2, "Left lateral ventricle": 3, "Left thalamus": 1, "Left putamen": 1,
                "Left hippocampus": 1, "Pons": 2, "Left cerebellum": 2}
        stops = re.findall(r'\{ name: "([^"]+)", at: \[(-?\d+), (-?\d+), (-?\d+)\]', page)
        self.assertEqual([s[0] for s in stops], list(want))
        data, (nx, ny, nz), origin = vols["icbm152-tissue"]
        for name, x, y, z in stops:
            i, j, k = (round(float(v) - o) for v, o in zip((x, y, z), origin))
            with self.subTest(landmark=name):
                self.assertEqual(data[i + nx * (j + ny * k)], want[name])
        self.assertIn('data-kind="measured">Measured, averaged', page)
        self.assertIn("cannot be used to read or diagnose", page)

    def test_recordings_page_shows_real_labelled_data(self):
        page = read("recordings")
        data = json.loads((ROOT / "assets" / "recordings" / "recordings.json").read_text(encoding="utf8"))
        self.assertLess((ROOT / "assets" / "recordings" / "recordings.json").stat().st_size, 200_000)
        for name in ("readers.py", "prep_recordings.py"):
            self.assertTrue((ROOT / "tools" / "recordings" / name).is_file())
        eeg, ecg = data["eeg"], data["ecg"]
        # 20 s at 160 Hz from each run, and the eyes-closed spectrum peaks in the alpha band.
        for k in ("open", "closed"):
            self.assertEqual(len(eeg[k]["trace"]), 3200)
        self.assertTrue(8 <= eeg["closed"]["peak_hz"] <= 12)
        self.assertGreater(eeg["ratio"], 5)
        # The ECG clips carry the cardiologists' own beat labels: all normal in record 100,
        # and premature ventricular complexes in record 119.
        self.assertEqual({b[1] for b in ecg["normal"]["beats"]}, {"N"})
        self.assertGreaterEqual(sum(b[1] == "V" for b in ecg["pvc"]["beats"]), 3)
        w = ecg["average"]["waves_ms"]
        self.assertTrue(w["P"] < w["Q"] < w["R"] < w["S"] < w["T"])
        self.assertGreater(ecg["average"]["beats"], 1000)
        # Licence, dataset citations and the not-a-self-check notice are on the page.
        self.assertIn("Open Data Commons Attribution License v1.0", page)
        for doi in ("10.13026/C28G6P", "10.13026/C2F305", "10.1161/01.CIR.101.23.e215"):
            self.assertIn(doi, page)
        self.assertIn("Not a self-check.", page)
        self.assertIn('fetch("assets/recordings/recordings.json")', page)
        self.assertNotRegex(page, r'src="https?://')
        self.assertIn("still: reduce", page)

    def test_sleep_page_uses_scored_data_and_cites_every_finding(self):
        page = read("sleep")
        data = json.loads((ROOT / "assets" / "recordings" / "sleep.json").read_text(encoding="utf8"))
        self.assertTrue((ROOT / "assets" / "recordings" / "sleep-spectrogram.png").read_bytes().startswith(b"\x89PNG"))
        self.assertLess((ROOT / "assets" / "recordings" / "sleep.json").stat().st_size, 250_000)
        self.assertTrue((ROOT / "tools" / "recordings" / "prep_sleep.py").is_file())
        # One label per 30 s epoch, with the experts' own R&K codes, and an example of each stage.
        self.assertEqual(data["epoch_s"], 30)
        self.assertTrue(set(data["stages"]) <= set("W1234R?M"))
        for code, ex in data["examples"].items():
            with self.subTest(stage=code):
                self.assertEqual(data["stages"][ex["epoch"]], code)
                for trace in ex["traces"].values():
                    self.assertEqual(len(trace), 3000)
        # The night's own numbers quoted on the page match the data.
        s = data["stages"]; asleep = [i for i, c in enumerate(s) if c in "1234R"]
        mid = (asleep[0] + asleep[-1]) / 2
        deep = [i for i in asleep if s[i] in "34"]
        self.assertIn("%d of the %d deep-sleep epochs" % (sum(i < mid for i in deep), len(deep)), page)
        # Every citation number points at a listed reference, every reference is cited, and each has a DOI.
        cited = {int(n) for n in re.findall(r'href=\\?"#r-(\d+)', page)}   # also inside the JSON stage notes
        listed = re.findall(r'<li id="r-(\d+)">(.*?)</li>', page, re.S)
        self.assertEqual(cited, {int(n) for n, _ in listed})
        dois = {r.get("doi", "").lower() for r in json.loads((ROOT / "data" / "references.json").read_text(encoding="utf8"))}
        for n, body in listed:
            doi = re.search(r'href="https://doi.org/([^"]+)"', body).group(1)
            with self.subTest(ref=n):
                self.assertIn(doi.lower(), dois)
        # Null and contested results are labelled, and the page is not advice.
        self.assertIn('data-support="contested"', page)
        self.assertIn('data-support="weak"', page)
        self.assertIn("Open Data Commons Attribution License v1.0", page)
        self.assertIn("is not advice about", page)
        self.assertNotRegex(page, r'src="https?://')

    def test_methods_page_cites_everything_and_credits_every_image(self):
        page = read("methods")
        # Citations: every number resolves, every reference is cited and is in the Sources data.
        cited = {int(n) for n in re.findall(r'href="#r-(\d+)"', page)}
        listed = re.findall(r'<li id="r-(\d+)">(.*?)</li>', page, re.S)
        self.assertEqual(cited, {int(n) for n, _ in listed})
        dois = {r.get("doi", "").lower() for r in json.loads((ROOT / "data" / "references.json").read_text(encoding="utf8"))}
        for n, body in listed:
            with self.subTest(ref=n):
                self.assertIn(re.search(r'href="https://doi.org/([^"]+)"', body).group(1).lower(), dois)
        # Images: each is local, small, described, and carries a credit, a licence and a link to its source.
        figs = re.findall(r'<figure class="shot[^"]*">(.*?)</figure>', page, re.S)
        self.assertGreaterEqual(len(figs), 10)
        for f in figs:
            src = re.search(r'<img src="(assets/img/methods/[a-z0-9-]+\.webp)"', f).group(1)
            with self.subTest(image=src):
                self.assertLess((ROOT / src).stat().st_size, 500_000)
                self.assertRegex(f, r'alt="[^"]{40,}"')
                self.assertRegex(f, r'Image: [^<]')
                self.assertRegex(f, r'creativecommons\.org|Public domain')
                self.assertRegex(f, r'<a href="https://[^"]+" aria-label="Source: [^"]+">(Source|File on Wikimedia Commons)</a>')
                self.assertRegex(f, r'(Resized and converted|Converted) to WebP for this page\.')
        # The two rejected Brainbow files are not used, and the page gives no recipes.
        self.assertNotIn("Brainbow_(", page)
        self.assertIn("Concepts, not protocols.", page)
        self.assertNotRegex(re.sub(r"<[^>]+>", " ", page.split("Sources and image licences")[0]), r"\b\d+(\.\d+)?\s?(%|mM|M|mg|ml|mL)\b(?! of neurons)")
        self.assertNotRegex(page, r'src="https?://')

    def test_model_pages_cite_claims_and_state_their_limits(self):
        dois = {r.get("doi", "").lower() for r in json.loads((ROOT / "data" / "references.json").read_text(encoding="utf8"))}
        for name in ("spike", "synapse", "timecells", "comparative"):
            page = read(name)
            with self.subTest(page=name):
                cited = {int(n) for n in re.findall(r'href=\\?"?#r-(\d+)', page)}
                listed = re.findall(r'<li id="r-(\d+)">(.*?)</li>', page, re.S)
                self.assertGreaterEqual(len(listed), 10)
                self.assertEqual(cited, {int(n) for n, _ in listed})
                for n, body in listed:
                    self.assertIn(re.search(r'href="https://doi.org/([^"]+)"', body).group(1).lower(), dois)
                self.assertIn("What this can&rsquo;t show</h2>", page)
                self.assertGreaterEqual(page.count('<div class="limit">'), 4)
        # Corrections from the audit stay corrected.
        self.assertNotIn("past about -55 mV", read("spike"))
        self.assertNotIn("steeper than anything else in the cell", read("spike"))
        self.assertNotIn("Thin spines appear and vanish within hours", read("synapse"))
        self.assertNotIn("which act on the same receptors", read("comparative"))

    def test_explore_membrane_shows_basic_glutamate_receptors(self):
        page = read("app")
        # The membrane level teaches the basic receptors of a spine synapse, not drug targets.
        for old in ("TrkB", "p75NTR", "5-HT2A", "Receptors where drugs act"):
            self.assertNotIn(old, page)
        for name in ("'AMPA'", "'NMDA'", "'mGluR'"):
            self.assertIn(name, page)
        # Both sources cited in its caption are on the Sources page.
        dois = {r.get("doi") for r in json.loads((ROOT / "data" / "references.json").read_text(encoding="utf8"))}
        self.assertIn("10.1124/pr.109.002451", dois)
        self.assertIn("10.1146/annurev.pharmtox.011008.145533", dois)

    def test_receptor_card_is_sourced_and_loads_only_local_code(self):
        page = read("pharma")
        # The caption says what the structure is, where it came from and what it leaves out.
        for text in ('data-kind="measured"', "PDB 9AS8", "2.54 &Aring;", "cryo-electron microscopy", "mini-Gq",
                     "is not shown here", "It is drawn as a plain slab", "262 of the receptor&rsquo;s 471 amino acids",
                     "https://doi.org/10.1038/s41467-025-57956-7"):
            self.assertIn(text, page)
        dois = {r.get("doi") for r in json.loads((ROOT / "data" / "references.json").read_text(encoding="utf8"))}
        self.assertIn("10.1038/s41467-025-57956-7", dois)
        # three.js r160 is vendored from the npm package, and these are the files' SHA-384 hashes.
        pinned = {
            "assets/vendor/three-r160/three.module.min.js": "8/hf5tabFfIo0BPku31TKUvGIKpWGYaMwNtlSNqNyZzXgZCMd4lnOGWbJElML9dv",
            "assets/vendor/three-r160/loaders/GLTFLoader.js": "oxY9vSeh7Mrt5WmhN8xfWoDRnmoW9krEiRBY7vJKaK90jMUidM0fhbUwcblpBgTu",
            "assets/vendor/three-r160/utils/BufferGeometryUtils.js": "jHGXS4+FuVOBnZkNme2ury3Ccg5DWDLYK22xX/WGdZCZsjRM4J+3n6Qc4CXx1Hjf",
            "assets/vendor/three-r160/controls/OrbitControls.js": "qlO/ZugKPxAQUAvTlQoo0QECzxJIJySZmCF/DHdb2Xn/hHndFwX/vfUAC9Hbk6LP",
        }
        for path, want in pinned.items():
            with self.subTest(file=path):
                got = base64.b64encode(hashlib.sha384((ROOT / path).read_bytes()).digest()).decode()
                self.assertEqual(got, want)
        self.assertIn("The MIT License", (ROOT / "assets/vendor/three-r160/LICENSE").read_text(encoding="utf8"))
        # The viewer imports nothing from outside the repository and respects reduced motion.
        viewer = (ROOT / "assets" / "receptor-viewer.js").read_text(encoding="utf8")
        for spec in re.findall(r"from '([^']+)'", viewer):
            self.assertTrue(spec == "three" or spec.startswith("./vendor/three-r160/"), spec)
        self.assertNotRegex(viewer, r"https?://")
        self.assertIn("controls.autoRotate = !reduce", viewer)
        self.assertIn("IntersectionObserver", viewer)
        # The page loads the viewer only when asked, and the model stays within its size budget.
        self.assertIn("import('./assets/receptor-viewer.js')", page)
        self.assertNotRegex(page, r'<script[^>]+src="[^"]*three')
        self.assertTrue((ROOT / "tools" / "blender" / "receptor_card.py").is_file())
        self.assertTrue((ROOT / "tools" / "blender" / "membrane_plane.py").is_file())

    def test_every_drug_class_has_a_sourced_receptor_card(self):
        page = read("pharma")
        dois = {r.get("doi") for r in json.loads((ROOT / "data" / "references.json").read_text(encoding="utf8"))}
        cards = {"psy": ("5ht2a-psilocin-9as8", "9AS8", "10.1038/s41467-025-57956-7"),
                 "dis": ("nmda-ketamine-7eu7", "7EU7", "10.1038/s41586-021-03769-9"),
                 "stim": ("dat-cocaine-9eo4", "9EO4", "10.1038/s41586-024-07804-3"),
                 "op": ("mor-morphine-8ef6", "8EF6", "10.1016/j.cell.2022.09.041"),
                 "benzo": ("gabaa-diazepam-6x3x", "6X3X", "10.1038/s41586-020-2654-5"),
                 "cb": ("cb1-amg315-8ghv", "8GHV", "10.1038/s41467-023-37864-4")}
        data = json.loads(re.search(r"/\*rc:start\*/(.*?)/\*rc:end\*/", page, re.S).group(1).replace("\n psy:", '\n "psy":')
                          .replace("\n dis:", '\n "dis":').replace("\n stim:", '\n "stim":').replace("\n op:", '\n "op":')
                          .replace("\n benzo:", '\n "benzo":').replace("\n cb:", '\n "cb":'))
        self.assertEqual(set(data), set(cards))
        for key, (name, pdb, doi) in cards.items():
            with self.subTest(card=key):
                card = data[key]
                self.assertEqual(card["file"], name)
                # Each caption names its entry, method and resolution, says the membrane is drawn in, and links its paper.
                limits = " ".join(card["limits"])
                self.assertIn("Protein Data Bank entry " + pdb, limits)
                self.assertRegex(limits, r"cryo-electron microscopy at a resolution of [0-9.]+ &Aring;")
                self.assertIn("It is drawn as a plain slab", limits)
                self.assertIn("https://doi.org/" + doi, card["cite"])
                self.assertIn("PDB " + pdb, card["cite"])
                self.assertIn(doi, dois)
                self.assertGreater(len(card["alt"]), 80)
                self.assertGreaterEqual(len(card["labels"]), 3)
                # The model, the still image and the thumbnail are in the repository, and the model is within budget.
                model = (ROOT / "assets" / "models" / (name + ".glb")).read_bytes()
                self.assertEqual(model[:4], b"glTF")
                self.assertLess(len(model), 600_000)
                for suffix in (".webp", "-thumb.webp"):
                    self.assertTrue((ROOT / "assets" / "img" / (name + suffix)).is_file())
                self.assertIn('"%s"' % name, (ROOT / "tools" / "blender" / "receptor_card.py").read_text(encoding="utf8"))
        # The cannabinoid card says plainly that it is not THC, and the retracted CB1 entries are never used.
        self.assertIn("It is not THC", page)
        for retracted in ("5XRA", "5XR8"):
            self.assertNotIn(retracted, page)

    def test_receptor_tours_point_at_real_labels(self):
        page = read("pharma")
        viewer = (ROOT / "assets" / "receptor-viewer.js").read_text(encoding="utf8")
        self.assertIn("ms: reduce ? 0 : 900", viewer)                      # no glide under reduced motion
        self.assertIn("controls.addEventListener('start'", viewer)         # a drag ends the glide
        tour = page[page.index("var TOUR={"):page.index("\n};", page.index("var TOUR={"))]
        for cid in ("psy", "dis", "stim", "op", "benzo", "cb"):
            start = page.index('\n %s:{"file"' % cid) if ('\n %s:{"file"' % cid) in page else page.index("\n %s:" % cid, page.index("/*rc:start*/"))
            card = page[start:page.index("\n", start + 2)]
            block = tour[tour.index("\n %s:[" % cid):]
            block = block[:block.index("]]") + 2]
            stops = re.findall(r"\[(null|'[^']*'),([0-9.]+),'", block)
            with self.subTest(card=cid):
                self.assertGreaterEqual(len(stops), 3)
                self.assertEqual(stops[0][0], "null")                      # first stop is the whole structure
                for name, zoom in stops[1:]:
                    self.assertIn('"text":"%s"' % name.strip("'"), card.replace('": "', '":"').replace('", "', '","'))
                    self.assertTrue(0.3 <= float(zoom) <= 1)
        self.assertIn("It is not THC.'", tour)

    def test_pharmacology_lists_sourced_harms_for_every_class(self):
        page = read("pharma")
        for cid in ["psy", "dis", "stim", "op", "benzo", "cb"]:
            start = page.index("{id:'%s'," % cid)
            nxt = page.find("\n\n{id:", start + 5)
            block = page[start:nxt if nxt != -1 else page.index("\n];", start)]
            harms = re.search(r'harms:\[(.*?)\],\n hcite:("(?:[^"\\]|\\.)*")}', block, re.S)
            with self.subTest(drug=cid):
                self.assertIsNotNone(harms)
                self.assertIn(len(re.findall(r'^\s*"', harms.group(1), re.M)), (3, 4))
                cite = json.loads(harms.group(2))
                self.assertGreaterEqual(cite.count('<a href="http'), 3)
                # Harm text must never give amounts or routes.
                self.assertNotRegex(harms.group(1), r"\b\d+(\.\d+)?\s?(mg|mcg|µg|ml|g)\b")
        self.assertNotIn("G&#8321;&#8320;", page)
        self.assertNotIn("has a ceiling", page)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_inline_scripts_parse(self):
        for name in PUBLIC:
            scripts = re.findall(r"<script(?![^>]*\bsrc=)([^>]*)>(.*?)</script>", read(name), re.S)
            for i, (attrs, code) in enumerate(scripts):
                if 'type="importmap"' in attrs:
                    # An import map is JSON, and it may only point at files in this repository.
                    for url in json.loads(code)["imports"].values():
                        self.assertTrue(url.startswith("./assets/vendor/"), url)
                        self.assertTrue((ROOT / url[2:]).is_file(), url)
                    continue
                with self.subTest(page=name, script=i), tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
                    f.write(code)
                result = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
                Path(f.name).unlink()
                self.assertEqual(result.returncode, 0, result.stderr[-400:])

    def test_pages_name_the_site_and_have_link_previews(self):
        base = "https://aiku0212.github.io/neuro-site/"
        self.assertTrue((ROOT / "assets" / "favicon.svg").exists())
        self.assertTrue((ROOT / "assets" / "og.png").exists())
        for name in PUBLIC:
            page = read(name)
            head = page[:page.index("<style")] if "<style" in page else page[:3000]
            with self.subTest(page=name):
                self.assertIn("Neuroscope", re.search(r"<title>([^<]*)</title>", head).group(1))
                self.assertIn('<link rel="icon" href="assets/favicon.svg"', head)
                desc = re.search(r'<meta name="description" content="([^"]*)">', head).group(1)
                self.assertIn(f'<meta property="og:description" content="{desc}">', head)
                self.assertIn(f'<meta property="og:image" content="{base}assets/og.png">', head)
                url = base if name == "index" else f"{base}{name}.html"
                self.assertIn(f'<meta property="og:url" content="{url}">', head)
                self.assertIn('<meta name="twitter:card" content="summary_large_image">', head)
                title = re.search(r"<title>([^<]*)</title>", head).group(1)
                self.assertIn(f'<meta property="og:title" content="{title}">', head)
                self.assertIn('<meta property="og:image:width" content="1200">', head)
                self.assertIn('<meta property="og:image:height" content="630">', head)

    def test_visuals_have_text_for_screen_readers(self):
        for name in PUBLIC:
            page = read(name)
            for tag in re.findall(r"<canvas\b[^>]*>", page):
                with self.subTest(page=name, canvas=tag[:40]):
                    if 'aria-hidden="true"' in tag:
                        # Allowed only inside a keyboard slider that is described in words elsewhere.
                        slider = re.search(r'role="slider"[^>]*aria-describedby="([^"]+)"', page)
                        self.assertIsNotNone(slider)
                        desc = re.search(r'id="%s"[^>]*>([^<]{80,})<' % slider.group(1), page)
                        self.assertIsNotNone(desc)
                        continue
                    self.assertIn('role="img"', tag)
                    self.assertRegex(tag, r'aria-label="[^"]{20,}"')

    def test_pages_have_one_h1_and_a_main_landmark(self):
        for name in PUBLIC:
            page = read(name)
            with self.subTest(page=name):
                self.assertEqual(len(re.findall(r"<h1\b", page)), 1)
                self.assertTrue("<main" in page or 'role="main"' in page)

    def test_animation_respects_reduced_motion(self):
        checks = {"evidence": "if(!drag && !reduce) ry+=vy;",
                  "app": "if(!drag&&!reduce) ry+=",
                  "synapse": "autoYaw = !reduceMotion",
                  "pharma": "autoplay=!reduce",
                  "timecells": "var zoom = reduce ? 1 : 0"}
        for name, code in checks.items():
            with self.subTest(page=name):
                page = read(name)
                self.assertRegex(page, r"= *(window\.matchMedia && )?matchMedia\('\(prefers-reduced-motion: ?reduce\)'\)\.matches;")
                self.assertIn(code, page)
        self.assertIn("ry=reduce?1.25:0.5", read("evidence"))

    def test_pharmacology_scenes_follow_the_mechanism_steps(self):
        page = read("pharma")
        for ctl in ('id="syn-prev"', 'id="syn-play"', 'id="syn-next"', 'aria-live="polite"'):
            self.assertIn(ctl, page)
        for cid in ("psy", "dis", "stim", "op", "benzo", "cb"):
            with self.subTest(cls=cid):
                start = page.index("{id:'%s'," % cid)
                block = page[start:page.index("\n why:", start)]
                steps = block.count("\n        '") + 1
                scene = page.index("\n%s:{key:" % cid)
                caps = page[page.index("cap:[", scene):page.index("paint:function", scene)]
                # one caption for the step without the drug, then one per numbered Mechanism step
                self.assertEqual(len(re.findall(r"\['[^']*','", caps)), steps + 1)

    def test_app_heading_is_hidden_not_removed(self):
        self.assertIn('<h1 class="sr-only">', read("app"))
        self.assertIn(".sr-only{position:absolute", (ROOT / "assets" / "atlas.css").read_text(encoding="utf8"))

    def test_main_landmark_holds_the_heading_and_the_models(self):
        for name in PUBLIC:
            page = read(name)
            if "<main" not in page:
                continue
            start, end = page.index("<main"), page.index("</main>")
            with self.subTest(page=name):
                for m in re.finditer(r"<h1\b|<canvas\b", page):
                    self.assertTrue(start < m.start() < end, page[m.start():m.start() + 40])

    def test_home_page_names_the_lobes(self):
        page = read("evidence")
        self.assertIn("var NAMES=[['Frontal'", page)
        self.assertIn("X.fillText(nm[0],lx,ly)", page)
        self.assertIn("y:nm[2]-YC", page)

    def test_pages_state_they_are_not_advice(self):
        for name in PUBLIC:
            with self.subTest(page=name):
                self.assertRegex(read(name), r"[Nn]ot (medical|veterinary) advice|Not medical or veterinary advice")


if __name__ == "__main__":
    unittest.main()
