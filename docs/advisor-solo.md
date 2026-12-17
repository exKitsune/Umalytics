# Custom race

Use Custom race when the course is known and the opponents are uncertain. It works offline. A CM dataset, a connection to the game and a dedicated GPU are all optional. For an event with a good opponent sample, the event optimizer can use actual runner builds and teammates. That information matters, particularly for conditional skills.

## Choosing a field

**Expected field size** includes your runner. Nine runners with two teammates means six rivals. Pick a preset or enter any size from 2 to 18. There must be at least one rival. The teammate count can be zero, one or two. Changing the count preserves teammates and rivals separately.

Leave unknown runners on **Auto**. The local outfit catalog provides a distribution of running styles based on suitability for the course. This describes plausible entries, not how popular a particular runner or strategy is with players. **Mixed**, **Front-heavy** and **Closer-heavy** adjust the unknown slots. Set individual strategies to represent a known ally, a competing front runner or a whole lineup. Explicit choices take precedence. Allies occupy places and contribute to applicable counts but cannot be targeted by enemy-only effects.

The field affects the search. Rank cutoffs use the actual denominator. A top-half requirement covers 1st–3rd in a six-runner race and 1st–9th in an eighteen-runner race. A small field changes the chance of passing, getting boxed in or having enough runners of a given style. A skill marked **Blocked by field** can still be tried in My Build. Certain skills can be worth taking solely as a trigger for another skill. Recheck those combinations if the lineup changes.

**Field strength** describes the other runners relative to yours. Start with **Typical**. Use **Weaker** or **Stronger** when you expect a meaningful difference in stats, number of skills and evolutions. This changes the predicted chances of getting into position for conditional skills. The timed runs, fixed lineup rules and your actual stats stay the same.

**Balanced** is the default. **Consistent** prioritizes avoiding exhausted and slow finishes. **High roll** favors the fastest tenth, with a higher tolerance for failure. **Stamina pressure** has three choices.

* Leave **Auto** selected when you don't know how many rivals specialize in debuffs. Finalists show how much the estimated chance of reaching zero HP changes from zero through four rival debuffers, limited by the number of rivals. The range describes different opponents, not an interval for measurement error.
* Pick a number of **Rival debuffers** to change the value of recovery and stamina relative to the usual mix. Choosing zero is different from leaving it on Auto. Actual debuff strength, timing and targets can vary.
* Select **HP drain at halfway** to test a fixed hit of 1–30% of maximum HP. Finalists run again without that hit on the same seeds. This setting replaces the debuffer assumption to avoid counting the same drain twice.

## Reading a recommendation

* **What was timed?** GlobalSim runs one runner with actual skills, stats, aptitudes, course geometry, weather and stamina rules. Keeping other runners out of the timing loop makes it practical to compare many legal purchases. Reported times and splits are for those runs. They are not predicted race times in traffic.
* **What was estimated?** The competition model estimates opportunities for rank, passing, blocking, style counts and other conditional effects. It uses the chosen field, course windows, related activations, checkpoints and the runner's own performance. A skill with zero solo activations can help in a pack. A strong solo skill can lose value when it has to compete with more runners for the lead. Neither the estimate nor the ranking score is a predicted win rate.
* **Why this skill?** Inspect the action window, targets and conditions. When available, compare the complete build against a replay with the purchase removed on the same seeds. Check the effect on finish time, exhaustion and activation of other skills. This comparison does not spend the refunded points. A skill swap tests an alternative use of SP. A small effect relative to the uncertainty is weak evidence.
* **Why this combination?** Test two to six purchases together. Split another 4,096 or 20,000 solo runs evenly across all on/off combinations with matched seeds. Six purchases give 64 combinations with 64 or 312 runs each. Compare their joint effect with the sum of the individual changes. A recovery can make a late activation viable or allow the runner to start the last spurt earlier. If an effect requires other runners, the timing test alone cannot identify that effect. Check the estimated field opportunities as well.

**Comparisons in the expected field** reuse the original search estimates with fresh matched timings. Adding an unmeasured skill or changing an evolution can make a comparison unavailable. Earlier recommendations retain their order and original purchase rules. The more detailed check of a group scores each skill with the others equipped. A jump in expected value from buying two together can depend on a third skill. The calculation averages that difference over the positions of the pair in every purchase order. If that extra benefit disappears in every subset without another purchase, the explanation names that purchase as well. This describes the estimated interaction in this test. A skill's exact requirements remain in its details. The separate solo table divides the measured joint gain using Shapley values.

**Would the pick change?** compares the same two finalists, including My Build when it can be scored. It holds the timed runs and the expected lineup fixed. Each row changes either the priority or the number of rival debuffers. A change of settings followed by a new search can propose entirely different builds. Fixed HP drain suppresses the debuffer comparison.

The internal `alone` setting is a control for evaluating empty-track pace and stamina. The normal UI always includes competition. The historical name “solo” in the code refers to timing one runner, including when the field model is active.

## How the search works

1. Expand the legal shop for the specific outfit. Apply hint discounts, Fast Learner, already acquired skills, upgrade requirements, evolution eligibility, exclusions and locks. Resolve course and field restrictions before allocating the search budget. The preview uses the same eligibility rules as the search.
2. Measure early samples of skill effects and compare complete purchases. Build proposals combine pace, direct effects, linked skills, recovery packages, cost and expected traffic. Protect combinations that depend on one another. Explore alternative purchases with the remaining SP.
3. Re-evaluate promising complete builds with matched races. Use the baseline and observed activations, traffic model, linked effects, timing distribution and stamina outcomes together. Evaluate the selected risk preference. The result is a budgeted search. Very large shops can have far more feasible builds than trials.
4. Keep the evidence for the recommended builds and My Build. Changing the course, field, shop or model invalidates incompatible comparisons. Explanations summarize the same inputs as the search. They do not call a language model.

The eight exports under `desktop/advisor_solo_*.py` cover purchase effects, traffic, linked activations, positioning, field size, exhaustion, relative strength and final ranking. Their joint fingerprint identifies the result. Training uses historical observations and controlled changes of course, roster, pack, strength and field size. The app reads only the fitted parameters and the game catalog.

Six exports contain gradient-boosted decision trees. They estimate individual skills, pack pressure, linked activations, changes in field size, the likelihood of exhaustion and changes in field strength. Together these exports contain 3,341 trees. The seventh estimates position with regularized regression. The eighth ranks purchases with regularized within-shop comparisons. It combines fits for win odds and performance, with adjustments for upside, consistency, pack shape and stamina pressure. The coefficients for average time, both tails and exhaustion have bounds so that a change in strategy cannot reverse their direction. The event optimizer has a separate set of four tree ensembles. The packaged app evaluates the exported numbers directly. Fitting uses LightGBM offline.

For a purchase that replaces a learned tier, the paired time already measures the difference from what the runner owns. Subtract the old tier’s physical effect once. If both tiers use the same conditions, duration, cooldown and activation lottery, reuse the measured opportunity for the old effect. This avoids crediting a second activation for a stronger version of the same skill.

## Evaluation

The [traffic study](advisor-traffic.md) covers the Custom 13 changes, the matched comparison of shared purchases and the limits of the timing tiebreaker.

The [40,000-race search report](advisor-portfolio.md) covers the current shared proposals, stamina correction and fresh comparison panels. The larger studies below describe earlier versions and remain useful as baselines.

Keep the retrospective comparison, reserved comparison, field-size experiment and pressure checks separate. Pooling their results would count different kinds of evidence as interchangeable.

* [Original runner comparison](advisor-solo.csv) covers 48 runners per event from CM16 through CM23. The first development cases are reported separately by the analysis script. These cases have been inspected before. Use this panel for regression checks.
* [Reserved runner and course comparisons](advisor-solo-validation.csv) use 384 additional runners and a separate set of 222 alternate-course cases. The primary comparison uses personal wins. Team wins and running out of HP are secondary outcomes. The first custom model, current model and tuned event search receive the same budget, legal options and original strategy. The tuning panel contains CM18 through CM23. CM16 and CM17 were withheld from fitting. A new runner on a training event is a weaker test of transfer than an unseen event.
* [Stamina pressure check](advisor-solo-endurance.csv) tests the effect of specifying the right number of rival debuffers. Compare Auto to a specified count of zero or three on 120 other runners, split evenly within each training event. Repeat on 48 of those runners with two debuffers. All builds face 4,096 paired full-field rematches with the matching role counts. Keep the repeat separate. The two-debuffer test places them on one opposing team.
* [Relative strength check](advisor-solo-strength.csv) uses 60 runners against two sets of intact CM23 trios. Hold strategy and debuffer composition fixed when comparing the sets. The two tests for a given runner share a shop. Resample the runners together with both tests.
* [Priority check](advisor-solo-priorities.csv) uses 160 separate runners, 20 per event. Compare three 40,000-trial searches for each runner with identical inputs except for priority. Use 4,096 matched full-field rematches for each selection. Case numbers restart within this experiment.
* [Stability check](advisor-solo-stability.csv) compares two independent searches on the first eight development runners from each of CM18–23. The control uses the same optimizer with the original per-inventory order for random draws.
* [Field-size check](advisor-solo-fields.csv) uses 144 additional runners across eight sizes. Compare leaving the default of nine, specifying the actual size and specifying both size and the strategies. Each arm receives 40,000 trials. Judge each pick on the same 512 seeds across 24 formations matched to the given strategies. These are controlled lineups, not an estimate of how common each field size is.

Reconstruct each shop at the cost of the runner's original purchases with extra alternatives and zero hints. Leave Fast Learner off. Custom receives the course and a mixed nine-runner expectation for the event comparison. The tuned search also gets the actual allies and access to event opponents. Give each search 40,000 trials. Then rematch the selected builds in the full simulator against the same held-out teams, with the original allies, using 4,096 new seeds per runner or 2,048 for alternate courses. The alternate-course test moves historical teams to different tracks. Their aptitudes and purchases may be atypical there.

Report the paired change in percentage points. Resample runners within events and whole course groups for the alternate tracks. A gap within one percentage point on the point estimate was the target. Only call the results equivalent on a panel if its entire paired 95% interval fits inside ±1 point. All arms use the same game engine for judging. These results measure performance in that engine and do not verify live player win rates.

### Measurements for the previous release candidate

The event comparator in this table is the archived search. See [the updated comparison](#comparison-with-the-updated-event-search) for the current event optimizer. All numbers in this table are percentages of full-field simulator rematches. Brackets give paired 95% intervals for the personal win rate change in percentage points. Each runner has the same weight within its panel.

| Panel | Runners | Custom | Tuned event | Change | Custom team | Tuned team | Custom exhausted | Tuned exhausted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Event courses | 384 | 23.72 | 24.35 | −0.62 [−0.82, −0.43] | 39.71 | 40.18 | 16.41 | 15.24 |
| Two events withheld from fitting | 96 | 24.68 | 25.84 | −1.15 [−1.62, −0.71] | 38.98 | 39.98 | 23.76 | 15.14 |
| New runners on six training events | 288 | 23.40 | 23.85 | −0.45 [−0.66, −0.24] | 39.95 | 40.25 | 13.96 | 15.28 |
| 111 alternate courses | 222 | 34.79 | 35.50 | −0.71 [−1.09, −0.36] | 48.41 | 49.04 | 21.23 | 22.15 |

The two middle rows partition the first row. The first Custom candidate won 23.04% on event courses and 34.54% on alternate courses. The current candidate improved by 0.68 points [0.47, 0.92] and 0.25 points [−0.07, 0.57] respectively. The aggregate event interval fits inside the one-point target. Both the alternate courses and the two withheld events retain wider uncertainty. CM17 alone shows a deficit of 1.71 points, with exhaustion 17.24 points higher. Recheck recovery when several rival debuffers are plausible.

On the original 336 comparisons outside the development group, the previous shipping time search won 17.765%, Custom won 23.774% and the tuned event optimizer won 24.524%. The gain over the time search was 6.010 points [5.510, 6.530] with gains on 323 runners. Team wins increased from 36.98% to 41.21%. The gap to the tuned search was −0.750 points [−0.991, −0.524].

The field correction was evaluated on 260 kits held out from the field-size fit. The baseline model already knew these kits in a nine-runner field. Across 29,494 conditional skill observations outside nine, average absolute error fell from 14.20 to 9.72 percentage points with automatic strategies, and from 12.64 to 7.89 with measured strategy proportions. The reference already used rank rules for the actual size. The check excludes forced activations, linked counters and deterministic roster conditions.

On the 144 field-size cases, personal wins were 32.83% at the default of nine, 33.03% with the actual size and 33.59% with the actual size and strategies. Team wins were 44.43%, 44.54% and 45.05%. The change in personal wins from giving the correct size was +0.203 points [−0.343, 0.684]. Specifying strategies as well gave a further +0.563 points [0.127, 1.044]. Together these inputs gained +0.766 points [0.328, 1.214] against the default.

The effect varies by field. Among 108 runners in fields of six or more, size alone moved personal wins by −0.273 points [−0.892, 0.250] against the default. Giving the strategies as well added +0.660 points [0.123, 1.255] over size alone. The combined change against the default was +0.387 points [−0.054, 0.852]. These are comparisons with known formations. Guessed strategies can be wrong.

### Comparison with the updated event search

I reran the event optimizer with the revised skill exchanges and the original 40,000-race budget. Each of the 606 cases reproduced the archived three purchases' personal wins, team wins and exhaustion counts on the original judge. The new event search chose different skills in 312 of 384 event cases and 182 of 222 alternate-course cases. The two Custom purchases per case stayed fixed. This isolates the event search update on the existing fields. There were no new opponent downloads.

| Panel | Cases | Custom wins | Updated event wins | Custom minus event, pp (95% interval) | Team gap, pp | Exhaustion gap, pp |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Event courses | 384 | 23.72% | 24.42% | −0.69 [−0.88, −0.51] | −0.50 | +1.52 |
| Two events withheld from fitting | 96 | 24.68% | 25.98% | −1.29 [−1.72, −0.88] | −0.96 | +8.06 |
| New runners on six training events | 288 | 23.40% | 23.90% | −0.49 [−0.70, −0.30] | −0.35 | −0.66 |
| 111 alternate courses | 222 | 34.79% | 35.65% | −0.87 [−1.25, −0.51] | −0.72 | +0.02 |

Only the combined event panel and the six training events meet the one-point interval criterion. The two withheld events have different risks. In CM16, exhaustion was below 1% in both arms. In CM17 it was 46.64% for Custom and 30.51% for the event optimizer, with a 1.78 point win gap. This makes recovery selection a priority for the next *new* event test. It does not establish that adding a recovery always improves wins. CM16 and CM17 now serve as regression checks because their results have been inspected.

To reproduce this comparison, use the `--event-candidate` and `--from-event` commands below. The event model digest starts with `c8b29d8dd836`, the event worker with `4df54cd6fc1c` and the judge with `6160f0879158`. The SHA-256 of the separate CSV with LF endings is `987e20e12b00ef5a5dabecdec15e5b321403e1b6fea94ef428011ef6605c0d78`.

### Strength and changing skill pools

The strength model uses shifts in the same race with different opposing stats, skill availability and evolutions. The training catalog freezes the scenario limits and the eligible support cards at collection. Evaluations on generated fields test sensitivity. They cannot establish which rosters players will build after a new scenario. The default retains the original field mix.

We also tested real CM23 teams. The weaker and stronger groups averaged 5,006 and 5,618 total stats per ace, 16.88 and 21.56 skills, and 0.92 and 1.63 evolutions. Each search received 40,000 trials. The comparison used 4,096 fresh races per selection and group.

| Opposing teams | Typical | Weaker setting | Stronger setting | Tuned event |
| --- | ---: | ---: | ---: | ---: |
| Weaker | 47.51% | 47.33% | 47.30% | 48.42% |
| Stronger | 23.77% | 23.69% | 23.89% | 24.65% |

Matching the field changed 21 of 60 purchases against weaker teams and 22 against stronger teams. Its average difference from Typical was −0.03 points [−0.23, +0.15] personal and +0.09 [−0.04, +0.23] team. Matching did slightly better than selecting the opposite extreme, +0.12 [−0.03, +0.28] personal and +0.14 [+0.01, +0.27] team. Use **Typical** when strength is unknown. These checks cover one event.

#### Does a strong field reward a high ceiling?

An offline stress test used 528 training runners on their event course and a different course each. We selected from 16 legal purchases per shop. Each had 128 single-runner trials. We compared the list with the fastest average over its best 13 runs to the list with the fastest average over its worst 13. We chose both before reading any full-field results. The lists differed in 724 of 1,056 comparisons.

For each shop we generated 32 trios and drew 192 races. We held the outfits, gate draws and strategies fixed while shifting the stats of all eight other runners, their available upgrades and the size of their skill lists. One step changes Speed, Stamina, Power, Guts and Wit by 62, 68, 94, 96 and 70 before clipping, adds up to four skills and allows one more evolution. This changes allies as well as opponents. The 9,732,096 total starts include all 16 purchases at all three strengths.

| Rest of field | Best tenth wins | Worst tenth wins | Difference in personal wins, pp | Difference in exhaustion, pp |
| --- | ---: | ---: | ---: | ---: |
| Weaker | 66.97% | 67.67% | −0.70 [−1.11, −0.30] | +7.09 [5.95, 8.29] |
| Similar | 34.44% | 34.73% | −0.29 [−0.69, 0.12] | +7.53 [6.36, 8.78] |
| Stronger | 11.75% | 11.68% | +0.06 [−0.18, 0.31] | +7.77 [6.61, 9.00] |

As the field went from weaker to stronger, the relative return to upside rose by 0.76 points [0.38, 1.15]. The evidence for an outright win advantage in the strongest field remains weak. The intervals resample runners within each event, pairing both tracks and all settings. The two rules here use only a tail of the time distribution. The actual priority settings below also consider traffic, activation conditions and the rest of the timing distribution. This diagnostic uses training runners and generated fields. It cannot predict future strategy usage or isolate which part of a scenario change is responsible.

### Priorities in traffic

The table compares the selected builds against the same historical teams. Negative times mean a faster finish than Balanced in that part of the distribution. Each tail is the mean of its tenth of finishes in the full simulator. Intervals below use paired resampling of runners within events.

| Priority | Changed purchases | Personal wins | Team wins | Exhaustion | Mean shift | Fastest tenth | Slowest tenth |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Balanced | — | 27.30% | 41.87% | 15.17% | — | — | — |
| Consistent | 110/160 | 26.31% | 41.17% | 9.23% | +2.5 ms | +18.0 ms | −58.2 ms |
| High roll | 81/160 | 27.33% | 41.83% | 16.76% | +2.3 ms | −3.2 ms | +27.9 ms |

Consistent reduced exhaustion by 5.94 points [4.54, 7.38] and the slowest tenth improved by 58.2 ms [43.9, 73.5]. The cost was 0.99 fewer personal wins per 100 starts [0.63, 1.38]. High roll increased exhaustion by 1.59 points [0.69, 2.54]. Its fastest tenth was 3.16 ms faster [0.76, 5.53], with an inconclusive change in personal wins of +0.03 points [−0.15, +0.21].

### Repeating the same search

Matching the initial skill draws keeps the same random windows and Wit checks for common skills when one skill changes. An omitted skill occupies a random draw slot without taking a skill slot or activating. Later race decisions can still differ. This applies to Custom comparisons on the current worker. Unrelated dashboard races, ordinary simulator runs and event searches retain their own draw handling.

The matched search repeated its entire recommendation on 21 of 48 runners, up from 14. The mean overlap in selected purchases rose from 91.82% to 93.61% (+1.79 points [0.08, 3.48]). Overlap is twice the count in common divided by the sum of the list lengths. The average absolute change in personal wins between repeats fell from 0.79 to 0.65 points (−0.14 [−0.44, +0.15]). Personal and team wins averaged over both seeds changed by +0.07 [−0.16, +0.32] and +0.14 [−0.04, +0.34] points. Selections shared slightly more skills. The evidence for higher win rates is inconclusive. The two searches used 40,000 trials each, then 4,096 common rematches per runner, with paired resampling within event.

### How to interpret a field preference

The model has no win-rate scale. Holding out one event at a time in the final ranking fit gave the following results for 36,960 local exchanges on historical and alternate layouts. Agreement measures whether the higher-ranked build won more full-field rematches, counting ties as half. A small advantage can reverse, particularly when the field is uncertain. The upstream predictors already knew the source events. These rates describe the exchange study and cannot be applied as probabilities to an individual build, a group of purchases or a new race.

| Label | Absolute score gap | Exchanges | Agreement | Range across source events |
| --- | ---: | ---: | ---: | ---: |
| No clear favorite | Below 0.03 | 19,060 | 59.5% | 58.3–60.7% |
| Slight edge | 0.03 to below 0.06 | 8,501 | 73.9% | 67.1–77.8% |
| Favors | 0.06 or greater | 9,399 | 90.4% | 87.0–94.7% |

### Local cost

The eight model exports total 4,667,298 bytes of Python source. They are loaded once in the service. Only aggregate estimates are retained for follow-up comparisons. A 40,000-trial search took a median 3.34 seconds on six development runners using eight CPU threads on a Ryzen 7 7800X3D. The separate worker peaked at 25.04 MiB of resident memory. This excludes the already running application and game catalog. In a smaller two-runner check the portable CPU build took a median 3.79 seconds and returned the same picks. These timings exclude loading the UI and reading a new catalog. Slower machines and concurrent workloads can take longer.

There is no 1 MB limit on a fit. In an exploratory comparison that left out one event at a time, increasing the traffic estimator from 48 leaves and 540 rounds to 128 leaves and 900 rounds reduced mean absolute activation error from 10.49 to 10.01 percentage points. Increasing the three purchase estimators from 48 leaves and 540 rounds to 96 leaves and 780 rounds did little for their errors. A lower error on individual skill estimates still needs to translate into better complete purchases on fresh races.

### Stamina pressure

The stamina check compares known role counts, separately from the fixed drain experiment. The standard nine-runner study uses 1,056 shops across original and alternate courses, 16 contrasting complete purchases per shop, and 192 matched draws at each of five rival counts. The variable-size study uses 2,416 training kits. The exhaustion model learns from timed HP reserves, spurt decisions, pace, conditional recoveries, field size and course features. It has no runner or event identifiers. It cannot see the actual rival skills. Holding out one source event at a time in the exhaustion fit reduced the mean absolute error from 17.11 to 5.97 percentage points on the standard study and from 11.59 to 7.09 on variable fields. The first-stage activation estimates had already seen these events.

The UI shows the validation error for the chosen count, or the range for the counts shown in Auto. More debuffers add uncertainty about which skills will activate and when. An explanation mentions a change in estimated exhaustion only for a matched comparison with at least 64 runs per option and a difference of at least ten points and twice the typical error at that count. This is a practical threshold, not a confidence interval.

In the primary stamina check, specifying the count changed 56 of 120 recommendations. The difference in personal wins was small and uncertain. Team wins changed by +0.05 points [−0.13, +0.22]. Auto remains the default. When the count was known, the exhaustion forecast for the builds chosen by Auto had a mean absolute error of 2.64 points. Reading exhaustion directly from the single-runner timings gave 13.84 points of error.

| Rival debuffers | Runners | Wins Auto | Wins given count | Change in wins | Exhausted Auto | Exhausted given count | Change in exhaustion |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Zero or three | 120 | 23.68 | 23.78 | +0.09 [−0.12, +0.31] | 16.71 | 12.61 | −4.09 [−5.96, −2.34] |
| Zero | 60 | 25.13 | 25.53 | +0.40 [+0.22, +0.59] | 5.28 | 7.50 | +2.22 [+0.98, +3.70] |
| Three | 60 | 22.23 | 22.03 | −0.21 [−0.60, +0.18] | 28.13 | 17.73 | −10.40 [−13.91, −7.22] |
| Two, separate repeat | 48 | 23.12 | 23.03 | −0.10 [−0.43, +0.28] | 19.61 | 14.79 | −4.82 [−8.06, −2.00] |

The tradeoff changed with the field. With no rival debuffers, spending less on stamina bought more wins despite extra exhaustion. With three, the adjustment prevented about ten exhaustion cases per hundred starts. Its effect on wins in that group remains uncertain.

A separate check used 260 kits reserved from the field-size and exhaustion fits. For each kit and size, group the rematches by observed rival debuffer count and weight the absolute errors by starts. These runners may have appeared in the earlier nine-runner activation study. There were 62,400 starts. Of these, 5,742 exceeded the four-debuffer limit and are excluded. The 6–10 group skips nine. The other estimates below are percentages, with errors in percentage points.

| Runners | Starts | Actual exhaustion | Estimate | Solo error | Error assuming one debuffer | Error given the count |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All supported | 56,658 | 18.56 | 18.74 | 10.78 | 7.78 | 5.69 |
| 2–5 | 15,600 | 14.50 | 14.64 | 6.28 | 5.52 | 3.90 |
| 6–10 | 15,384 | 18.66 | 18.86 | 10.56 | 7.14 | 5.47 |
| 11–14 | 13,704 | 22.28 | 21.25 | 14.00 | 10.01 | 7.03 |
| 15–18 | 11,970 | 19.46 | 21.05 | 13.26 | 9.02 | 6.76 |

The one-debuffer comparison is a diagnostic. Auto leaves the original build ranking unchanged and displays a range of outcomes. At four debuffers the reserved error was 11.73 points across 3,966 starts. A good average across runners can conceal uncertainty for a particular build.

## Offline workflow

Use the [event archive instructions](advisor-retraining.md) to prepare an immutable archive and a local Python training environment. Pin the plan, reference worker, current worker, catalog and Python packages. The reference directory contains the original installed simulation manifest and binaries. The current directory contains the worker with compact timing and checkpoint support. Keep all raw data, snapshots and staged models outside source control. This example uses PowerShell variables.

```powershell
$archive = 'path/to/advisor-training'
$held = 'path/to/withheld-snapshots'
$reference = 'path/to/reference-bundle-root'
$bundle = 'path/to/current-bundle-root'
$strength = 'path/to/strength-study-bundle-root'
$study = '.cache/custom-study'
$env:PYTHONUTF8 = '1'
$env:OPENBLAS_NUM_THREADS = '1'
python -B scripts/retrain-solo.py $archive $study --reference $reference --bundle $bundle
```

The first pass collects measurements and fits all eight exports into `$study/models`. Repeating the command resumes an unchanged study. Start a fresh directory when changing the collection protocol. The training archive and application files are never the output directory. To refit frozen measurements without running races and compare them byte for byte with the active exports, use the following command.

```powershell
python -B scripts/retrain-solo.py $archive $study --fit-only --check
```

Freeze the support-card cutoff with `--as-of` on the first collection. This accepts Unix time in seconds. The archived support pool is used for refits. A later card release must never alter an earlier fit. The previous release candidate used a cutoff of `1797350400`, with 279 released support cards and 263 hint sources. The archive `custom-5-9fb801493ba036c7.zip` has SHA-256 `370be24e8680ee4676260113d80e4653d910de6661fd5cd4a3ae27a4de79e049`.

The [release ledger](advisor-solo.json) records hashes, counts and sizes of inputs for each stage, training package versions, worker hashes, model hashes and the result fingerprint. Compare it with `$study/models/report.json`. These reports exclude the reserved validation folders. Keep the files behind them private.

The build fit now requires the three field-strength panels. Regular retraining collects them automatically. For an older study, run the collection command once using the exact worker in the strength manifest. It reuses the archived support pool and both sets of swap measurements. The report is optional. Never add the withheld evaluation events to this study.

```powershell
python -B scripts/sample-solo-competition.py $archive $study --bundle $strength
python -B scripts/sample-solo-competition.py $archive $study --report
```

The original proposal generator rounded tree thresholds. A value just below zero could become zero and put a runner on the wrong side of a split. The current exporter preserves the threshold and checks predictions against the training library. The release measurements preserve the original choices of which builds to measure. A fresh collection may therefore choose different probes. Use the frozen measurements for exact reproduction.

Run the reports without any personal runner data. For an exact replay, supply the original pinned inputs and the two withheld snapshots named `cm16-post.json` and `cm17.json`. The CSV files contain case numbers, skill IDs and aggregate results. They are insufficient for reconstructing a player's team.

```powershell
python -B scripts/summarize-solo.py
python -B scripts/report-solo-validation.py
python -B scripts/report-solo-validation.py --fields
python -B scripts/report-solo-validation.py --pressure
python -B scripts/validate-solo-stability.py
python -B scripts/validate-solo-stability.py --root $archive --judge $reference --bundle $bundle
python -B scripts/validate-solo-priorities.py
python -B scripts/validate-solo-priorities.py --root $archive --withheld $held --judge $reference --bundle $bundle --study "$study/priorities" --output "$study/priority-results.csv"
python -B scripts/replay-solo-advisor.py $archive $held --judge $reference --search --bundle $bundle --verify
python -B scripts/validate-solo-search.py $archive $held --judge $reference --bundle $bundle --verify --tuned
python -B scripts/validate-solo-strength.py
python -B scripts/validate-solo-strength.py --root $archive --corpus $study --bundle $bundle --models "$study/models" --study "$study/strength-check" --output "$study/strength-results.csv"
python -B scripts/validate-solo-fields.py $archive "$study/field-check" --reference $reference --bundle $bundle
python -B scripts/report-solo-validation.py --fields --from-study "$study/field-check" --archive "$study/field-results.csv"
python -B scripts/validate-solo-opportunities.py $archive $study --bundle $bundle
python -B scripts/validate-solo-fatigue.py $archive $study --bundle $bundle
python -B scripts/validate-solo-endurance.py $archive "$study/pressure-check" --reference $reference --bundle $bundle
python -B scripts/report-solo-validation.py --pressure --from-study "$study/pressure-check" --archive "$study/pressure-results.csv"
python -B scripts/check-custom-runners.py $archive --bundle $bundle --search
```

To re-run the event optimizer on the same 606 cases, use a separate directory for the new contender. Each case must reproduce the original three picks’ rematch counts before it is written. The reference judge and Custom purchases remain frozen. The event worker can add skills and courses, but each original definition must match. Use `--tuned` above to check the archived event version.

```powershell
python -B scripts/validate-solo-search.py $archive $held --judge $reference --bundle $bundle --event-candidate "$study/event-update"
python -B scripts/report-solo-validation.py --from-event "$study/event-update" --archive "$study/versus-event-update.csv"
```

`--archive` keeps the regenerated summary separate from the reference CSV. The variable-size stamina script also accepts `--measured` to review an existing check. These evaluations use frozen opponent pools and run entirely offline.

## Adding a CM

Run the new event comparison **before** fitting that event. Keep the old weights and baseline results. Repeat the exercise with the candidate in a separate directory. Inspect performance by event, surface, distance, field size, strategy and stamina outcomes. Avoid choosing a candidate by repeatedly testing it on the same reserved cases. Refresh the roster and course probes after catalog updates. A promotion needs local UI review, including an unknown field, a fixed lineup, an eligible evolution and a budget-constrained swap.

After the event guide's `measure` step, capture the first result. Use the same two worker directories and the same archive for both comparisons. The worker versions may differ from each other when the newer worker adds skills, as long as the older worker can judge every purchase and both agree on their common definitions.

```powershell
python -B scripts/compare-solo-event.py $archive $cm "$run/custom-before.json" --judge $reference --bundle $bundle
```

Run the event guide's `fit` step, then use the staged event ledger for the expanded Custom race fit. Keep the previous study for reproducing the old measurements.

```powershell
$next = "$run/custom"
python -B scripts/retrain-solo.py $archive $next --plan "$candidate/candidate.json" --reference $reference --bundle $bundle
python -B scripts/compare-solo-event.py $archive $cm "$run/custom-after.json" --judge $reference --bundle $bundle --models "$next/models" --before "$run/custom-before.json"
python -B scripts/validate-solo-search.py $archive $held --judge $reference --bundle $bundle --models "$next/models" --candidate "$run/custom-regressions"
```

The new-event script compares personal wins, team wins and exhaustion in that order. It checks the original shop, the two worker hashes, the old model IDs and every reference rematch. A candidate run uses the same fixed event baseline, even when separate event weights have been trained. Run it before promoting either set of weights. The regression script uses the original plan and course catalog for the frozen panels. Preserve that snapshot when adding courses.
