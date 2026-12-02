# Audit a manuscript paragraph

Open **Report** in a research task and expand **Audit a manuscript paragraph**. Choose a Glossator writing-packet ZIP, paste one paragraph and select **Audit paragraph**. Edit the paragraph and run the check again using the same packet. A task can open the tool before it has produced a report.

Each finding shows the manuscript sentence and the reason for its status.

- **Traced** identifies matching wording from a recorded paper passage or a matching measurement with its unit and output reference. For a claim such as “the schedulers met the criterion on 20 of 20 traces,” the finding also shows where the run recorded the denominator and identified the schedulers it evaluated.
- **Needs review** covers unsupported wording, conflicting or missing evidence, warnings such as retraction, and ambiguous matches. The tool shows candidate evidence when it finds any. Check the original source before changing the draft.

The author can cite a packet entry explicitly, such as `[E1]` or `[M4]`. The audit also searches untagged text. A tagged sentence still has to match the relevant record. A numerical result belongs to the conditions under which it was observed. For example, when the run summary limits the study to deterministic schedulers, attributing that result to trained policies calls for review.

The comparison uses local, deterministic text and number matching. A paraphrase can need review even when the underlying claim is correct. The paper text and output locators come from the packet. Reading the original paper and checking external output files remain author checks.

The native picker reads a ZIP up to 8 MiB. The backend reads the root `evidence-map.json` in memory and validates its format. The paragraph is limited to 6,000 characters. The draft, selected evidence and findings are held in memory for the open task view.
