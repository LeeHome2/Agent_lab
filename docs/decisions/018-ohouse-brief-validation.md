# ADR 018 — Project-scoped local brief validation

Phase 9 starts with a bounded, read-only check for the Tedoori summer-house
booklet. Keep the project material and authoring tools outside Agent Core.
The checked-in sample uses assumed values and no source project assets.

The optional local Worker claims only `tedoori_ohouse` tasks in its
operator-specified project. The API accepts an empty execution payload.
The operator supplies a single JSON file mounted read-only. The worker
rejects non-regular inputs and reads at most 16 KiB plus one sentinel byte.
It validates strict millimetre fields and reports fixed diagnostic text.
The adapter has no shell, model, rendering or publication operation.

Use the existing renewable PostgreSQL lease and atomic Task/Run/Event
transition. On success store the input digest and selected dimensions;
on failure store an actionable validation message. The original brief and
asset paths stay outside PostgreSQL. The result is a consistency check for
a simplified plan, not site verification or a structural assessment.

Further work can attach trusted Blender outputs from a fixed scene. Review
authored content and run results using stable references and checksums.
