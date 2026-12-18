# Custom Flow course

Use [the course contract](../../spec/lenia-custom-course.md). Run
`generate.py` in an empty directory with the library's Python environment.
The `custom.hcourse` file is the shared input to Python, .NET and Unity.
Compare embedded state and reset data exactly. The input digest includes
producer-specific JSON spelling. Check every numerical result in
`results.csv` to absolute tolerance 10⁻⁶ and all labels, indices, targets,
clocks and candidate order exactly.

There are four 32 × 32 wall-bounded layouts in input order. Seeds 11 and
23 train, 73 is held out and 131 is stress only. Each layout captures two
populations with local interaction strengths after the generation-zero
injection. The walls, source, sink, counters and future drain and noise
events must survive round trips. All use a target of (26, 16) and eight
updates starting at generation 1.

Try μ in (0.1, 0, 0.2), each with σ in (0.08, 0.04), on interaction 1.
Preserve this order. The original rule is candidate 2. The training mean
selects candidate 3. Check the 12 selection rows before the eight paired
rows. The interleaved held-out layout must never enter the selection
mean. For each layout, reopen the fitted version 3 experiment and compare
its density and environment against the captured baseline.

These are regression data for Heaton-Life. See also the independent
[Plantec transport fields](../lenia-flow-environments/README.md)
and the [original seven layouts](../lenia-course/README.md).
