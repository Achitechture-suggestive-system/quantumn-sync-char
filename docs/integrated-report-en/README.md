# English edition of the combined research report

This is a separate English LaTeX/PDF edition of the combined DACN and EQCR + QAME report dated 30 November 2026. Both Vietnamese reports remain unchanged. It covers the same 15 main sections and three appendices: requirements and initial components, the proposed evidence handoff, Quantum constraints/costs/search, conditional profiles, recorded results, the clinic fixture experiment and research limitations.

The edition retains **37 references and all 68 mathematical blocks**: 58 equation and 10 align environments. A direct comparison against the Vietnamese source confirmed identical mathematical content; only two explanatory text fragments inside formulas were translated. Bibliographic titles retain their original publication language. English requirement descriptions are identified as glosses; stored source texts, IDs, hashes and raw responses are not translated or rewritten.

## Build

The main source and `references.bib` are self-contained: diagrams are drawn with TikZ/PGFPlots, with no external images or raw-run dependency. From the workspace root, with XeLaTeX and Biber installed:

```powershell
.\docs\integrated-report-en\build_report.ps1
```

Output: `output/pdf/integrated_dacn_quantum_report_en.pdf`. Intermediate files go to `build/integrated-latex-report-en/`. These paths are distinct from both Vietnamese builds. On Overleaf, upload the `.tex` and `.bib`, select XeLaTeX/Biber and choose the English main source. Fonts have fallbacks for systems without Times New Roman, Arial or Consolas.

## Evidence and reproduction

The computational snapshots remain DACN `06c7a24836fb2d2fbb7872d019aa5038ae761e31` and EQCR + QAME `3cde83c1aa8caa201d5b5ac1b1b4f0f288569e48`. This language edition adds no inference, human labels, experiment or semantic metric. Upstream author-reported LLM-judge results remain separate from locally checked software/fixture results.

The clinic experiment uses the existing research harness; its modes, ISO allocations, weights and isolation rule are PREPARED_FIXTURE. It is not a UI importer or a live LLM-to-Quantum integration. With a separate upstream checkout at the pinned SHA:

```powershell
.\.venv\Scripts\python.exe -X utf8 docs/integrated-report/reproduce_clinic_bridge.py --dacn-root build/report-integration/DACN_new
```

See the adjacent Vietnamese-edition README for checkout preparation. The harness checks the snapshot and writes generated inputs/results/manifest only under `build/integrated-report-evidence/`. The three feasible trial candidates change from scores 8/11/13 to 14/17/11 in the same order when REL2 changes mode, moving the leader P004 to P002. No new run was needed to translate those results.

## Final artifact checks

- Successful XeLaTeX/Biber build: **35 A4 pages**, 304,585 bytes; 37/37 reference keys cited.
- Final log has no overfull boxes, undefined citations/references, missing glyphs, font warnings or ignored errors. Six fonts are embedded with Unicode mappings; extracted text has no replacement glyph.
- All 35 pages were rendered and visually reviewed, including the pipeline figure, score formulas and before/after results.
- All 68 mathematical blocks match the Vietnamese edition, allowing only the two translated explanatory text fragments.
- SHA-256 checks confirm all 11 pre-existing Vietnamese source/PDF files remain byte-identical. Application code, prompts, fixtures and raw runs were not changed.

Reviewed PDF SHA-256:

```text
e23937ee22e402ff3c9098509b84e661f3230c5712cefb534a0d9f28fced085c
```

The hash identifies this local reviewed build; PDF metadata can change when recompiling. Generated PDFs, logs, rendered images and result JSON are not committed.
