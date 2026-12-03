# Figures and tables in the writing packet

Open **Compare prediction with results** on an imported run that reports measurements. Under **Figures and tables**, choose **Add figure or table**, select one or more measurements from that run, write a caption describing what was evaluated and under what conditions, and choose a file from your experiment workspace.

Supported formats (up to 4 MiB each, up to 12 per run):
- **Figures (`F1`, `F2`, …):** PNG, PDF, SVG, JPEG
- **Tables (`T1`, `T2`, …):** CSV, TSV, TeX, Markdown

Each attached file is copied into Glossator's task storage for that run and never read automatically from `run.outputs`. You can edit a caption or its linked measurements, or remove an attached file, before exporting.

## Inside the exported writing packet

When at least one figure or table is attached, **Export writing packet** adds:

| File / section | Contents |
| --- | --- |
| `figures/<name>` or `tables/<name>` | The user-selected figure or table bytes, with collision-safe filenames. |
| `figures/info.json` | Included when at least one figure is attached: list of `{name, caption, ref, measurements, outputs}` entries so external tools like PaperOrchestra (`SectionWritingAgent`) can read each figure's filename and caption directly. |
| `experimental_log.md` (`## Figures and tables`) | Each `F#` or `T#` entry with its archive path, SHA-256 digest, caption, and the linked `M#` measurement(s) with reported value, unit, and output reference. |
| `evidence-map.json` (`exhibits`) | Structured records with `ref`, `kind`, `path`, `filename`, `sha256`, `bytes`, `caption`, `measurements`, and `outputs`. |

A coauthor or external writing tool (such as PaperOrchestra) can unpack the ZIP outside Glossator, open the figure or table directly, read the caption, and follow the linked `M#` reference to the measurement, output row, and recorded `data`, `code`, and `settings` needed to reproduce the result. Packets with figures and tables continue to open in **Audit a manuscript paragraph** (up to 24 MiB ZIP, with `evidence-map.json` up to 8 MiB).
