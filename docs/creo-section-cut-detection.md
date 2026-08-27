# Detecting section & detail views (and their sheet/zone counterparts) in a Creo Parametric 10 TOOLKIT aux app

Research notes for the drawing zone-note checker. Target: Creo Parametric 10.0.4.0, native
Creo Parametric TOOLKIT (C) aux application, with an optional Creo Object TOOLKIT C++ module.

## TL;DR — why you're stuck, and the way around it

The thing you click on (the section cut line / arrows) resolves to the **cross-section
(xsec) object, which lives in the 3D model, not in the drawing**. In Creo 4+ an xsec can
even be a real feature in the model tree. That's why the probe shows feature info when you
pick it, and why it has no sheet reference: it *never* has one. Sheet and zone are
properties of the **drawing views that display or reference the xsec**, so the detection
has to be driven from the view list, not from the feature.

The reason you couldn't find the missing link is that the classic C API genuinely doesn't
have it: **there is no `ProDrawingView...` function that returns which cross-section a view
displays.** That mapping *is* exposed — but only in **Creo Object TOOLKIT C++** via
`wfcWView2D::GetSection2DInstructions()`. PTC officially supports mixing Object TOOLKIT
C++ into a Creo TOOLKIT application in the same process, so you don't have to rewrite
anything. There is also a pure-C fallback via the auto-generated view label notes
("SECTION A-A"), which the API can read (but not modify).

Detail views, by contrast, are fully covered by the classic C API: they are a view *type*,
and both the type and the parent view are directly queryable.

---

## 1. What is confirmed to exist in the classic C API (ProDrawing.h)

All verified against PTC's current TOOLKIT docs ("Listing Drawing Views" chapter and the
ProDrawing object index). Verify each exists in your local `ProDrawing.h` for 10.0.4.0 —
`ProDrawingViewTypeGet`/`ProDrawingViewParentGet` are part of the newer batch of drawing
APIs (they are in the Creo 11/12-era docs; they should be in Creo 10, but the header is
the authority).

| Function | What it gives you |
|---|---|
| `ProDrawingViewsCollect()` | Array of `ProView` handles for **all** views in the drawing (all sheets) |
| `ProDrawingViewIsBackground()` | Filter out format/background views |
| `ProDrawingViewTypeGet()` | View type: `PRO_VIEW_GENERAL`, `PRO_VIEW_PROJECTION`, `PRO_VIEW_AUXILIARY`, **`PRO_VIEW_DETAIL`**, `PRO_VIEW_REVOLVE`, `PRO_VIEW_COPY_AND_ALIGN`, `PRO_VIEW_OF_FLAT_TYPE` |
| `ProDrawingViewParentGet()` | **Parent view** of a given view (detail → parent, projection → parent) |
| `ProDrawingViewSheetGet()` | Sheet number the view sits on |
| `ProDrawingViewOutlineGet()` | View outline/position on the sheet → feed your existing zone (row/column) math |
| `ProDrawingViewSolidGet()` | The solid model displayed in the view |
| `ProDrawingViewNameGet()` | View name |
| `ProDrawingSheetSizeGet()` / `ProDrawingSheetUnitsGet()` / `ProDrawingSheetOrientationGet()` | Sheet size/units/orientation for zone-grid computation (`ProDrawingSheetInfoGet` is deprecated in favor of these) |

**Detail views are therefore already solvable in pure C:**
`type == PRO_VIEW_DETAIL` → `ProDrawingViewParentGet` → `ProDrawingViewSheetGet` on both →
if the sheets differ, a zone-note pair is required; check for it with the note-scanning
code you already have.

## 2. The cross-section side: what the "feature" actually is

Cross-sections are owned by the solid. The classic API models them with `ProXsec` /
`ProXsecMdlname` (ProXsec.h). Confirmed functions, all usable **without any interactive
selection**:

- `ProSolidXsecVisit()` — visit every cross-section of a solid (get the solid per view
  from `ProDrawingViewSolidGet`). This is your enumeration of every "A", "B", "C"…
- `ProXsecMdlnameNameGet()` / `ProXsecMdlnameSolidOwnerGet()` — name and owner.
- `ProXsecTypeGet()` — cutting-object type (plane / offset / ply / pattern) and what it cuts.
- `ProXsecIsFeature()` / `ProXsecFeatureGet()` / `ProXsecAsModelitemGet()` — the xsec as a
  feature / model item. **This is exactly the object your probe reports when you click the
  cut line** — note it hands you a model item in the *solid*, which is why there's no sheet.
- `ProXsecPlaneGet()`, `ProXsecFlipGet()`, `ProXsecGeometryCollect()` — geometry if ever needed.
- PTC articles: CS390302 (visiting xsecs + collecting geometry), CS409184 (getting a
  `ProXsec` from a `ProXsecMdlname`).

So the *inventory* of sections is easy. The gap is only: **which view displays xsec "A",
and which view carries its arrows?**

## 3. The missing link: view → section mapping

### Option A (recommended): Object TOOLKIT C++ `GetSection2DInstructions`

`wfcWView2D::GetSection2DInstructions()` returns a
`wfcSequenceofSection2DInstructions_ptr` — the 2D cross-section definition(s) attached to
a drawing view (a sequence, because a view can carry more than one section, e.g. local or
half sections). A view with an empty sequence is not sectioned; a non-empty one is a
section view. A PTC Community thread ("Add section arrow through toolkit", thread 948114,
solved May 2024) uses precisely this class to work with **section arrows** on an existing
section view — so arrow placement data lives in/around this object too:

```cpp
wfcSequenceofSection2DInstructions_ptr instr =
    wfcWView2D::cast(view2d)->GetSection2DInstructions();
```

Action for codex: open `wfcView2D.h` (Object TOOLKIT C++ headers in the Creo load point)
and inspect `class wfcSection2DInstructions` — it should expose the xsec name/reference
and the arrow-display view; also read the accepted answer of thread 948114. Related
`wfcWView2D` methods confirmed in the OTK docs: `GetViewType()` (`wfcVIEW_DETAIL` etc.),
`GetParentView()`, `GetChildren()`, `GetProjectionArrow()`.

**Mixing it into the existing C app** is officially supported: the user guide chapter
*"Using Creo Object TOOLKIT C++ with Creo TOOLKIT"* documents `wfcGetObjectFromHandle` /
`wfcGetHandleFromObject` to convert between Creo TOOLKIT handles and OTK C++ objects
inside the same application (supported when running with Creo Parametric). Practical
route: compile the app (or one module of it) as C++, link the OTK C++ libraries, and
either convert handles directly or — simplest and version-proof — match views between the
two APIs by **view id or name** (OTK: `Model2D::ListViews()`; classic: your
`ProDrawingViewsCollect` list).

### Option B (pure C fallback): the auto-generated view label notes

The labels Creo puts under views — "SECTION A-A", "DETAIL A", scale notes — **are
`ProDtlnote` items and the API can find and read them**. PTC article CS163560 confirms
they're enumerated like other notes (it documents that `ProDtlnoteModify` /
`ProDtlnoteDelete` / `ProDtlnoteRemove` fail on them with `PRO_TK_GENERAL_ERROR` — i.e.
they're read-only, which is fine for detection). Since your tool already collects notes,
reads text, and resolves attachments:

1. Collect all dtl notes; read expanded text.
2. Any note matching `^SECTION\s+(\w+)-` or `^DETAIL\s+(\w+)` (adjust to your drafting
   standard, including "SEC", "VIEW", rotation suffixes) is a view label.
3. Bind the label to a view: by its attachment, or by testing the note's placement point
   against each view's `ProDrawingViewOutlineGet` box (labels sit under/inside the view
   outline).
4. That view is a section/detail view; the captured letter is the xsec/detail identifier.

This needs zero new API surface — it's the quickest thing to prototype with the code you
already have, at the cost of depending on labels being shown (they are, in your workflow,
since the whole check is about labeled views).

### Option C (heuristic): parent view as the counterpart

For section views created the standard way (projected from the view where the cut is
defined), `ProDrawingViewParentGet()` on the section view returns the view that carries
the cutting line/arrows. So even without reading arrow data you can pair:
*section view ↔ its parent view*. This breaks only for general views with a 2D section
added and arrows placed on an arbitrary view — flag those for manual review, or resolve
them via Option A.

## 4. Suggested checker algorithm

```text
1. views = ProDrawingViewsCollect(drawing); drop background views
2. for each view V:
     rec = { id, name(V), type(V), sheet(V), outline(V) -> zone,
             parent(V) (if any), solid(V) }
3. classify:
     detail views  : type == PRO_VIEW_DETAIL                      (pure C)
     section views : GetSection2DInstructions() non-empty (OTK)   -- or --
                     view has a "SECTION X-X" label note (pure C)
4. for each detail/section view S:
     C = counterpart view:
         detail  -> ProDrawingViewParentGet(S)
         section -> arrow view from Section2DInstructions, else parent(S)
5. if sheet(S) != sheet(C):
     expected note at C: "SEE <label> SHEET sheet(S) ZONE zone(S)"
     expected note at S: "... SHEET sheet(C) ZONE zone(C)"
     run the existing note finder/validator near each view's outline;
     report any missing note (this is the new capability) and keep
     fixing wrong sheet/zone values as today
6. cross-check (optional): ProSolidXsecVisit on each view's solid; any xsec
   whose letter matches no section view label -> cut defined but view missing
   or label hidden; worth a warning line in the report
```

Edge cases to handle: multiple sections in one view (sequence!), detail-of-detail and
detail-of-section chains (walk parents recursively), multi-model drawings (xsec inventory
per `ProDrawingViewSolidGet` result), same-sheet pairs (no note required, or a zone-only
note per your standard), erased/suppressed views.

## 5. What to tell codex to verify locally (the definitive sources are on your machine)

- **Grep the real headers** for 10.0.4.0 — this settles every "does it exist in my
  version" question instantly:
  - `<creo_loadpoint>\Common Files\protoolkit\includes\ProDrawing.h` → search `ViewType`,
    `ViewParent`, `ViewSheet`, `ViewOutline`, `Xsec`
  - `...\protoolkit\includes\ProXsec.h` → the full xsec API
  - `<creo_loadpoint>\Common Files\otk\otk_cpp\include\wfcView2D.h` → search
    `Section2DInstructions`
- **API browser / API wizard**: `protoolkit\protkdoc\index.html` (C API) and the OTK C++
  doc folder, which includes `otk_methods.txt` — a flat, greppable list of every pfc/wfc
  method with descriptions.
- Wildcard-search the API wizard for `*Xsec*` and `*View*` in your exact release.

## 6. Notes on the other APIs (so no time is wasted there)

- **J-Link / VB API / Web.Link**: `View2D` there exposes sheet/outline/type but **not**
  the 2D section of a view (only revolved views expose `GetXSec`). Dead end for this.
- Creating/modifying section *arrows* programmatically is also OTK C++ territory
  (thread 948114); classic C has no call for it.
- The view-label notes are read-only (CS163560) — your manual zone notes stay the
  read/write mechanism, which is what the tool already does well.

## Sources

- PTC TOOLKIT user guide, "Listing Drawing Views" (protoolkit_plus):
  https://support.ptc.com/help/creo_toolkit/protoolkit_plus/usascii/creo_toolkit/user_guide/Listing_Drawing_Views.html
- PTC TOOLKIT API index, Object ProDrawing:
  https://support.ptc.com/help/creo_toolkit/protoolkit_plus/usascii/creo_toolkit/api/dita/ProDrawing.html
- PTC TOOLKIT API index, Object ProXsec / ProXsec.h:
  https://support.ptc.com/help/creo_toolkit/protoolkit_plus/usascii/creo_toolkit/api/dita/ProXsec.html
  https://support.ptc.com/help/creo_toolkit/protoolkit_plus/usascii/creo_toolkit/api/dita/proxsec_h.html
- PTC TOOLKIT user guide, "Creating and Modifying Cross Sections":
  https://support.ptc.com/help/creo_toolkit/protoolkit_plus/usascii/creo_toolkit/user_guide/Creating_and_Modifying_Cross_Sections.html
- OTK C++ user guide, "Drawing Views And Models" (r12):
  https://support.ptc.com/help/creo_toolkit/otk_cpp_pma/r12/usascii/creo_toolkit/user_guide/Listing_Drawing_Views.html
- OTK C++ user guide, "Using Creo Object TOOLKIT C++ with Creo TOOLKIT":
  https://support.ptc.com/help/creo_toolkit/otk_cpp_pma/r11.0/usascii/creo_toolkit/user_guide/Using_Creo_Object_TOOLKIT_C_with_Creo_TOOLKIT_2.html
- PTC Community, "Add section arrow through toolkit" (Solved, uses GetSection2DInstructions):
  https://community.ptc.com/t5/Customization/Add-section-arrow-through-toolkit/td-p/948114
- PTC Community, "[Toolkit] Xsection in Drawing View":
  https://community.ptc.com/t5/Customization/Toolkit-Xsection-in-Drawing-View/td-p/335223
- PTC article CS163560 — view scale/detail/section notes can't be modified/deleted via API:
  https://www.ptc.com/en/support/article/CS163560
- PTC article CS390302 — visiting all cross sections & collecting geometry:
  https://www.ptc.com/en/support/article/CS390302
- PTC article CS409184 — initializing ProXsec from ProXsecMdlname:
  https://www.ptc.com/en/support/article/CS409184

---

# Round 2 — follow-up after the codex investigation (2026-08-27)

Codex's recap confirmed most of round 1 and improved on it: **classic C in Creo 10 does
have the view→section mapping** (`ProDrawingViewSectionTypeGet`,
`ProDrawingView2DSectionNumberGet`, `ProDrawingView2DSectionGet`) — good. The two
remaining blockers are (a) `ProDrawingView2DSectionGet` returning null `reference` and
null `arrow_view`, and (b) the missing Object TOOLKIT C++ SDK. Follow-up research on both:

## 1. The null `arrow_view` is probably a *data* gap, not (only) an API gap — test this first

The model being sectioned (`9900904-103-01B_REL1`, released legacy assembly, 24 sections
A–AA) very likely carries **legacy-style cross-sections** — created before PTC's modern
xsec data model (xsec-as-feature). Two pieces of evidence this matters:

- The C API ships `ProXsecOldToNewConvert()`, documented as "converts the legacy cross
  sections to new cross section features … for the specified model". PTC would not ship a
  converter if old and new sections carried the same data.
- PTC article CS81845 documents that legacy assemblies' sections don't appear normally
  until "upconverted".

If the sections are legacy, the modern per-view section metadata (the `reference` and
`arrow_view` outputs) plausibly **was never populated** — the arrow relationship predates
that data model. The API can't return what the file doesn't store.

**Cheap test (read-only):** for each xsec from `ProSolidXsecVisit`, call
`ProXsecIsFeature()` / `ProXsecFeatureGet()`. All false → legacy sections → data-gap
hypothesis confirmed for this dataset.

**Decisive experiment (on scratch COPIES only — the converter modifies the model):**
copy model + drawing, run `ProXsecOldToNewConvert()` (or in the UI re-add arrows for one
section), regenerate, re-run `ProDrawingView2DSectionGet`. If `arrow_view` populates on
the converted copy, the production answer for legacy drawings cannot come from this call —
and, important expectation-setting, **OTK C++ `GetSection2DInstructions()` will likely be
null for the same reason on the same data**. Don't burn days installing OTK before running
this test.

Also: the definitive statement of when `arrow_view` may be null is the doc comment block
above `ProDrawingView2DSectionGet` in the local `ProDrawing.h` — PTC headers carry the
full parameter docs. Read the comments for the whole `ProDrawingView2DSection*` /
`ProDrawingViewSectionTypeGet` family; if there is a `...2DSectionAdd/Set` sibling, its
input arguments reveal exactly what Creo stores per view-section (and therefore what Get
can ever return).

## 2. Installing Creo Object TOOLKIT C++ (it ships with Creo, it's an installer option)

- OTK C++ is an optional component of the **Creo Parametric installer, under
  "API Toolkits" → "Creo Object TOOLKIT C++"**. Re-run/modify the installation from the
  same 10.0.4.0 media (IT can add the component without touching the rest).
- It lands under the Creo load point at `<CREO_INSTALL>\Common Files\otk\otk_cpp\`
  (headers in `...\otk\otk_cpp\include`; an `otk_install.zip` also appears under
  `<machine_type>\obj`).
- Documented VS settings: include dirs
  `$(CREO_INSTALL)\otk\otk_cpp\include;$(CREO_INSTALL)\protoolkit\includes`; link
  `otk_cpp.lib; otk_222.lib; protoolkit_NU.lib; ucore.lib; udata.lib; netapi32.lib;
  wsock32.lib; psapi.lib; mpr.lib; ws2_32.lib`.
- Licensing/unlock is the same story as the existing TOOLKIT app.
- First action once installed, before writing any code: grep `Section2DInstructions` in
  `wfcView2D.h` and in the doc folder's `otk_methods.txt` to see the class's actual
  members (xsec reference, arrow/display view, area type…).

## 3. If the arrow relationship truly isn't stored (legacy data): displayed-graphics fallback

The manual-selection experiment proved the ground truth lives in the *displayed graphics*:
picking the cutting line on Sheet 10 resolved to destination view 95/Sheet 11, but exposed
no enumerable entity. A production-safe way to read that same ground truth without clicks:

**Per-sheet export + letter scan.** Batch-export every sheet to DXF/DWG (set the sheet
with `ProDrawingSheetCurrentSet`, then the drawing export path — `ProOutputFileMdlnameWrite`
/ `ProMdlExport` family with the DXF/DWG type; exact function per the local Export chapter),
then parse the exported file for **standalone section-letter TEXT entities** ("U" at the
two arrow ends), as opposed to view-title texts ("SECTION U-U") and to the notes already
inventoried. A sheet that contains standalone "U" arrow letters but not the "SECTION U-U"
view is the cutting-line source sheet, and the text coordinates give the source zone
directly. Read-only, fully automatic, and works on legacy data because it reads what Creo
draws rather than what the file's metadata stores. (DXF is the friendliest to parse;
worst case PDF/PLT text extraction works too.)

Cross-check letters against the model xsec inventory (already built) to avoid false hits
from ordinary single-letter notes; require exactly-two occurrences near a view outline's
edge for confidence, and flag ambiguity for human review rather than guessing.

## 4. Small corrections to round 1 based on codex's findings

- Classic C *does* expose per-view section identity in Creo 10 —
  `ProDrawingView2DSectionGet` works (round 1 assumed OTK-only). The gap is narrower than
  assumed: only the **arrow/cutting-line placement view** is missing, and possibly only
  for legacy sections.
- `ProDrawingViewParentGet` returns `PRO_TK_NOT_FOUND` for these section views — expected
  in hindsight: Creo projections must live on the parent's sheet, so any *cross-sheet*
  section view is necessarily a general view with no parent. The parent-view heuristic
  (round-1 Option C) is useless precisely in the cross-sheet case this tool exists for.
- The cutting line is confirmed not to be a `draft_ent`, and its selection carries no
  usable model item — consistent with it being view-owned generated graphics.

## Round-2 sources

- ProXsecOldToNewConvert (Creating and Modifying Cross Sections, protoolkit_plus):
  https://support.ptc.com/help/creo_toolkit/protoolkit_plus/usascii/creo_toolkit/user_guide/Creating_and_Modifying_Cross_Sections.html
- PTC article CS81845 — legacy models' cross sections need upconversion:
  https://www.ptc.com/en/support/article/cs81845
- OTK C++ installation & overview ("Overview of Creo Object TOOLKIT C++"):
  https://support.ptc.com/help/creo_toolkit/otk_cpp_plus/usascii/creo_toolkit/user_guide/Installing_Creo_Object_TOOLKIT_C_.html
- OTK C++ "Using the Microsoft Visual Studio Solution" (include dirs / libs):
  https://support.ptc.com/help/creo_toolkit/otk_cpp_pma/r11.0/usascii/creo_toolkit/user_guide/Using_the_Microsoft_Visual_Studio_Solution.html
