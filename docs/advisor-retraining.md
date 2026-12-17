# Retraining Advisor after a Champions Meeting

Run this from the Umalytics checkout with the Advisor code. Start with the [active ledger](advisor-training.json) and the [previous transfer study](advisor-transfer.md). The goal is one measured update per CM with a real &#72;akuraku field. A candidate is a proposal for review. Shipping it is a separate decision.

## What is saved

The ledger names the active export by SHA-256 with LF endings, each training corpus by digest, the case count and the reserved events. CM18 through CM23 contributed 528 aces, 2,640 inventories and 47,164 paired skill measurements from 17,531,008 simulated races. CM16 and CM17 stay outside fitting. They have already been studied, so reserve a future CM for a genuinely new event test.

This model proposes purchases for larger Runner and Team win searches. It uses runner and course features, the current inventory, teammate context, the event field and early simulations. Finalist races decide the order. [Custom race](advisor-solo.md), Team Trials points and League scoring use separate logic. An update here does not validate them. When adding an event, also run the Custom race comparison with the old weights before allowing the new event into either fit. Keep those pre-update results for future regressions.

Keep the untracked archive under `.cache/advisor-training` in the primary checkout so it can be shared across worktrees. Back up that directory before cleaning caches or moving machines. The ledger alone cannot recreate vanished &#72;akuraku snapshots. Keep team records, API responses, private data and the full archive out of Git.

- `fields/cmN.json` is the exact normalized public cache. `historical/` holds the original CM18–22 exclusion panels. CM23 also uses the historical CSV in this repository.
- `datasets/cmN/` holds that event's skill and course definitions. Keep them with `datasets/profileN.json`, `measures/`, `probes/` and `cmN.json`. The event digest covers the input catalogs, profile and paired measurements. The field has its own digest.
- `reference/` contains only the original public data and engine skill catalogs. The installed simulator worker is separate. Record its hash for every benchmark. Use up-to-date references for new events.
- `checks/` contains local rehearsal results. Keep each subsequent fit, benchmark and decision under its own name in `candidates/`. Never edit a historical snapshot or frozen study plan in place.

## Set up and verify

Use the same Python 3.12 environment as the desktop tests. Install the extra fitting packages in a development environment only. Commands below use PowerShell. Stop on failed commands and investigate before continuing.

```powershell
$archive = Join-Path (Split-Path -Parent (git rev-parse --path-format=absolute --git-common-dir)) '.cache/advisor-training'
$env:PYTHONUTF8 = '1'
python -m pip install -r scripts/advisor-training-requirements.txt
python -B scripts/retrain-advisor.py $archive verify
```

Verification refits from cached measurements and checks the active weights. The initial export reproduced exactly with Python 3.12.6 on Windows. Leave-one-CM-out RMSE for the RACE target was 1.56 percentage points, compared with 2.10 for raw pilot estimates. This measures skill-effect prediction error, not a win-rate gain. If hashes differ, check versions, event catalogs, source changes and line endings. Restore missing files from backup before rerunning. Do not change the ledger to silence a mismatch.

The legacy import has already run here. For recovery from the original research checkout only, with a **fresh** archive path and all the original files available, run the following once and then verify.

```powershell
python -B scripts/retrain-advisor.py $archive bootstrap .cache/acecheck/hold .cache/acecheck/transfer/datasets .cache/review/cache .cache/acecheck/transfer
```

This restores only CM18–23. Keep a separate backup of later events. The app never installs training packages or initiates retraining on a user's machine.

## Prepare a new event

1. Confirm the actual CM number, game instance, course, conditions and skill mechanics. Check `src/sandbox/event-presets.json`, `desktop/advisor_field.py` and the current game data. Register the exact &#72;akuraku source in `SOURCES` when available. Predicted dates and stand-in fields cannot establish the correct feed. Check the worker supports the relevant skills and evolutions. Run `python -B scripts/refresh-grandmasters.py --check` and investigate relevant differences.
2. Use the normal Advisor event download once. It respects the daily cache and rate limits. Choose a sufficiently mature snapshot for the event. Avoid repeatedly downloading a changing field. Training scripts operate locally. Set `$source` to the Umalytics data folder containing `data/`, `engine-skill-catalogs/` and `cache/advisor-cmN.json`. An explicit `--snapshot PATH` is available for a saved public cache. Use the exact event, including course and role metadata. Never train on a local import or proxy event.
3. Freeze the incumbent and the evaluation design before seeing new results. Record the commit, pending changes, dependencies, event, worker, roster policy, number of shops and primary metrics. Use 40,000 races per search, both win objectives, fixed and rotating slots, and the same shops and seeds in each arm. For a variant, record its hypothesis and acceptance criteria before running it.

CM24 is an example. At creation of this guide its preset was predicted and the source had yet to be registered. Substitute the next verified CM number.

```powershell
$cm = 24
$source = Join-Path $env:LOCALAPPDATA 'Umalytics'
# For development storage, use the correct local data directory instead.
$run = "$archive/candidates/cm$cm-r1"
New-Item -ItemType Directory -Path $run
python -B scripts/retrain-advisor.py $archive measure $cm $source
python -B scripts/compare-advisor-models.py $archive $source $cm "$run/before.json" --mode transfer
```

The first measurement pins the snapshot. On interruption, repeat the same measure command. It reads the pinned field, validates the worker, sampler, course, catalogs and completed pairs, and resumes. A changed input needs investigation and a separate archive for an intentional rebuild. Keep earlier sealed CMs. Only one writer should measure an event at a time.

Each CM separates search rivals, evaluation rivals, evaluation aces and training aces. The split checks for copied outfits with identical stats, strategy and inventory across partitions. Public data cannot guarantee player separation across CMs. Measurement uses 88 training aces across four strategies, five inventories per runner, 144 pilot draws and 208 independent label draws per skill intervention. Eligibility and original purchases must round-trip through Advisor. Too few distinct entries or a partial field is a reason to wait for better data.

The first benchmark scores the unchanged incumbent before fitting. Its control uses the original two teammates. Its test leaves both open, then rematches both recommendations with the original pair. Keep these results as the pre-update record. The evaluation aces and the rematch pool stay separate from training. Once an event contributes to a fit, call results on its reserved runners within-event validation.

## Fit and compare

```powershell
$candidate = "$run/model"
python -B scripts/retrain-advisor.py $archive fit $cm $candidate | Tee-Object "$run/fit.log"
$events = (Get-Content "$candidate/candidate.json" -Raw | ConvertFrom-Json).events
python -B scripts/evaluate-advisor-priors.py $archive --events $events | Tee-Object "$run/priors.log"
foreach ($event in $events) {
    foreach ($mode in 'fixed','rotating') {
        python -B scripts/compare-advisor-models.py $archive $source $event "$run/cm$event-$mode.json" --candidate $candidate --mode $mode
        if ($LASTEXITCODE) { throw "Comparison stopped for CM$event $mode" }
    }
}
```

Fit includes the active corpora and all sealed subsequent events through the requested CM, even if a previous proposal was held back. It stages four literal tree tables and a manifest in a fresh directory. It never installs weights. Compare loads only the table values for the candidate arm and restores the originals after each search. Run both arms on the same worker and references. If mechanics or old shops have changed, investigate eligibility and compare case identities before reusing historical numbers.

- Check whole-event holdout RMSE by target and event. Use `--ablate` with the priors script to investigate a change in feature value. Keep proposal quality separate from final build quality.
- The default comparison takes 48 eligible aces per event in strategy rotation. Each gets enough SP to repurchase its original skills with no Fast Learner or hints, plus extra offers. Each arm runs a shared 40k finalist search for both objectives. Distinct selected lists get 4,096 independent rematches each against the same held-out fields. Fixed uses the original pair throughout. Rotating samples teammates in both search and evaluation.
- Require `complete: true`, the expected case count, and a summary. Use a new filename for a retry. Check legal budgets, personal and team win rates, strategy breakdown, case-level losses, identical picks and runtime. Change is test minus control in percentage points. Intervals resample paired runners 10,000 times, seed 701. Race count alone overstates independent evidence. Report per-CM results, equal-event averages and uncertainty across events. Treat repeated tuning on these cases as exploratory.
- A small smoke test can use `--aces 2`. Keep it out of the headline comparison. For a new method, isolate one change at a time and test on another untouched event. This local benchmark cannot determine how uma.moe implements its search or establish superiority over another simulator.

## Decide and leave a record

Save a short decision in this guide or a linked report. Include the CM and field digest, model and parent hashes, code and engine versions, hypotheses, counts, per-event changes and intervals for both objectives, runtime, observed regressions and next experiment. Investigate material losses on earlier courses or strategies. If evidence is inconclusive, keep the incumbent, preserve the sealed data and revisit after the next CM.

For a candidate worth promoting, show the results and staged diff. Update `desktop/advisor_estimator.py` and the four ledger keys `model`, `corpora`, `withheld` and `acesPerEvent` together from the reviewed candidate. Rerun `verify`, the Advisor tests and the frontend build. Check zero, one and two pinned teammates in the review UI. Keep the old export and ledger together for rollback. Follow AGENTS.md for explicit review before committing or pushing. No automatic release.

## Optional teammate check

On 2026-12-14, the [24-runner check](advisor-teammates.csv) used the active CM18–23 model. For each of CM21, CM22 and CM23 the first eight evaluation aces ran the transfer comparison above with `--aces 8`. Local raw results are under `checks/teammates/`. This was a check of lineup sensitivity on previously studied courses.

| Course | Personal change, pp | Team change, pp |
| --- | ---: | ---: |
| CM21 Chukyo 1,200 m turf | +0.54 | +0.31 |
| CM22 Tokyo 1,600 m dirt | −0.62 | −0.41 |
| CM23 Nakayama 2,000 m turf | +0.42 | +0.29 |
| All 24 runners | +0.11 | +0.06 |

After restoring the original teammates, personal wins averaged 21.83% with fixed search and 21.94% with rotating search. Team wins averaged 40.15% and 40.21%. The paired 95% intervals for the differences were −0.48 to +0.73 pp and −0.48 to +0.60 pp. Mean search times were 6.10 and 6.14 seconds on this machine. Both intervals include zero. Individual picks can change substantially. Pin known teammates for a specific lineup.

In Umalytics, open slots draw from one eligible event trio per race and exclude that race's opponents. All builds in a matched comparison share the same draw. The proposal model averages teammate context across 64 training-field samples. No assumption about another optimizer's implementation is required.
