# Writing packet figures and tables implementation

1. Add per-run figure and table storage (`app/backend/run_exhibits.py`) with bounded file validation (magic bytes / UTF-8, up to 4 MiB, up to 12 per run), symlink rejection, sanitized filenames, required captions, and links to one or more `M#` measurements of that run.
2. Intercept `experiment_exhibit_add` in `app/macos/main.swift` using `NSOpenPanel` and `readSelectedFile` (`O_NOFOLLOW | O_NONBLOCK`) so only user-selected file bytes reach the backend without disclosing paths.
3. Extend `app/backend/research/writing_packet.py` and `app/backend/writing_packets.py` to include `figures/` and `tables/` members in the ZIP, render `## Figures and tables` in `experimental_log.md`, and record `exhibits` in `evidence-map.json`. Update `app/backend/manuscript_audits.py` to validate optional `exhibits` and open packets up to 24 MiB.
4. Expose attach, edit, and remove controls under **Compare prediction with results** (`app/ui/result-comparison.js`, `app/ui/desk.css`).
5. Verify with unit tests, native Swift picker tests, and a slicing-study acceptance test that exports a packet with a figure linked to `summary.csv#joint` (`20 of 20`), unpacks it outside Glossator, and audits a manuscript sentence against it.
