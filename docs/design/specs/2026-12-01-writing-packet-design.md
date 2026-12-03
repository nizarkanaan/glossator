# Export a writing packet

Open **Compare prediction with results** on an imported run. Save your interpretation, then select **Export writing packet** and choose where to save the ZIP. A packet covers the selected run and the review revision shown on screen. Save your edits before exporting. If a newer review exists, reload it and check your decision.

## Working from the packet

| File | How to use it |
| --- | --- |
| `idea_sparse.md` | Start with the chosen idea, its frozen prediction and the reviewed literature behind it. Follow each E reference to the corresponding paper, extraction and available quotation. |
| `experimental_log.md` | Read the protocol, observed outcome and researcher's interpretation together. Each M reference identifies one measurement and the output recorded for it. Failed runs can carry a diagnostic with no measurements. |
| `evidence-map.json` | Look up an E or M reference, recover the original text or measurement, and check the protocol, run ID and review revision. A missing passage, conflicting extractions or a retraction warning is relevant when deciding whether to cite a finding. |
| `references.bib` | Use the bibliography entries available for eligible selected papers with checked identities. The archive includes this file when at least one entry qualifies. |
| `figures/` and `tables/` | Included when you attach user-selected figures or tables to the run. Each entry has an `F` or `T` reference in `experimental_log.md` and `evidence-map.json` linking its caption to the `M` measurements behind it. [Figures and tables](2026-12-02-writing-packet-figures-design.md) |

To audit a literature statement, find its E reference and compare it with the quoted passage from the identified paper. A paper identifier by itself cannot substantiate a statement when a passage is missing. To audit a number, find its M reference and use the recorded output path or row reference in the original experiment workspace. Unattached output files stay in that workspace.

The two Markdown files are portable starting materials for manuscript writing. Saving the ZIP is local. A future PaperOrchestra handoff can build on the same files.
