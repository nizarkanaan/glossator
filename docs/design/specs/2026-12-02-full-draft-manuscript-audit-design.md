# Full-draft LaTeX and Markdown manuscript audit

In the Report tab’s **Audit a manuscript paragraph** panel, after selecting a writing packet ZIP, choose **Audit draft file (.tex / .md)** to audit an entire section or paper (UTF-8, up to 512 KiB and 500 sentences) selected through the native macOS file picker (`O_NOFOLLOW | O_NONBLOCK`, no paths disclosed to the backend).

## What is checked
- **LaTeX drafts (`.tex`):** Strips preambles and `%` comments (preserving `\%`), splits by `\section` / `\subsection` / `\subsubsection`, strips inline formatting macros while preserving `\cite{...}` / `\citep{...}` / `\citet{...}`, audits `\caption{...}` text, and checks every `\includegraphics{...}` path against the writing packet’s attached `exhibits` (`Matched` vs. `Missing`).
- **Markdown drafts (`.md`):** Splits by `#`–`######` headings, strips inline formatting while preserving Markdown DOI/arXiv links, and audits each section’s sentences against `literature` (`E#`), `measurements` (`M#`), and `exhibits` (`F#`/`T#`).
- **Review UI:** Displays a summary count (`traced`, `needs review`, and figures checked), a **Needs review only** filter checkbox, a **Figures in draft** section, and section-grouped claim cards.
