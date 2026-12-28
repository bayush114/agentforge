# Routine reliability benchmark

The [report](../../docs/routine-reliability.md) describes the diagnostics, comparison and release decision. This directory contains aggregate results and instrumentation. The held-out prompts, frozen grading fixtures, detailed review and expected behavior stay in the owner's private benchmark archive. The application and the models received only synthetic questions and supplied context.

To reproduce the app procedure on another synthetic set, follow the [signed-app replay workflow](../deep-routing/README.md). Build and sign the baseline and candidate in separate directories. Use a locally pinned runtime under `FORGE_SMOKE_ROOT` and leave the personal app idle. An explicit installation from the pinned offline artifacts writes a receipt for the copied or newly installed model file. Run the paired arms against the same fixture and record incomplete turns, fallback notices, timing and memory. Use `--routing-controls` for the independent safety check.

```sh
"$baseline" --routing-study "$fixture" baseline > baseline.log 2>&1
"$candidate" --routing-study "$fixture" route > candidate.log 2>&1
"$candidate" --routing-controls > controls.log 2>&1
```

For a public reproduction, use the prior study's [existing synthetic prompts](../deep-routing/questions.json) and [score script](../deep-routing/score.py). The private run used independent frozen prompts and separate sandboxed Python, TypeScript, Java and SQLite checks. Those checks only consume visible outputs and never send graders or expected answers back to the worker.

To reproduce the original channel diagnosis, copy the signed 2.5.0 app resources into a disposable bundle. Rename its worker to `pilot/base_worker.py`, then copy `probe_worker.py` to `pilot/worker.py`. Keep `worker.sb` byte-identical. Run the old Python question from the earlier published study with the [bounded phase supervisor](../phase-diagnostics/observe.py). The probe records only fixed channel-marker counters, the selected effort and completion status.

For limited speed calibration, run `calibrate.py` on disposable phase-diagnostics bundles built with batch 128 and batch 256 from the same pinned source. Use the prior [phase diagnostics](../phase-diagnostics/README.md) to stage each bundle with identical weights, prompt effort, context, four threads and offload. The script uses two previously published development prompts and the existing pressure, swap, temperature, and time guards.
