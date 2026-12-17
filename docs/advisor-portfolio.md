# Finding better skill combinations at 40,000 races

See [Choosing between competitive builds](advisor-alternatives.md) for the next iteration, its paired results and the finish-time comparison.

The primary check is the **personal win rate of the recommended purchase on fresh lineups**. Team wins and running out of HP are secondary checks. Finding a particular shopping list is a useful search diagnostic. Its presence alone does not earn a higher score.

## Results

[Paired counts for every case](advisor-portfolio.csv) compare the previous local optimizers (including Custom 5) with the shared search and Custom 10. Win rates are percentages. Changes are percentage points. Negative values in the HP column mean fewer races ended with the runner depleted.

| Test | Cases | Personal WR before → after | Change ± 95% half-width | Team change | HP depletion change | Better / equal / worse |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CM, fresh runners | 36 | 37.643 → 37.839 | +0.196 ± 0.387 | +0.167 | −0.288 | 12 / 15 / 9 |
| Custom, development replay | 132 | 35.755 → 35.798 | +0.044 ± 0.092 | +0.031 | −0.324 | 9 / 113 / 10 |
| Custom, final untouched slice | 20 | 30.958 → 31.127 | +0.168 ± 0.307 | +0.150 | −0.166 | 3 / 17 / 0 |
| Custom, all cases | 152 | 35.123 → 35.184 | +0.060 ± 0.088 | +0.047 | −0.303 | 12 / 130 / 10 |

These estimates include zero within their intervals. The final Custom slice changed only three results. On the full Custom panel, personal wins rose 0.082 points on CM16 and 0.038 on CM17. The exhaustion change came mostly from CM17 (−0.616 points vs +0.009 on CM16). This gives little evidence for a universal change in stamina value. The CM personal changes were +0.160 and +0.232 points respectively.

Each row in the CSV represents one shop and 4,096 matched evaluation draws. Compute the mean and a two-sided Student t interval on the **per-shop differences** in win percentage. Cases share a simulator and two events. The intervals are conditional on those events. Some shops appear in both modes. Never pool the modes as independent runners. These are simulator estimates. There was no live-game or external optimizer comparison.

### Runtime

A separate local timing check alternated the two versions on the same four shops, two from each course, with no other benchmark running. Mean search time was 5.74 s before and 5.74 s after in CM, and 3.21 s before and 3.18 s after in Custom. All 16 searches reproduced the saved purchases. These are warm search timings on one machine, excluding dataset loading and the offline judge. The separate CM review run took 8.88 s end to end.

### What was held out

- The fitted models use CM18–23. CM16 and CM17 and their specific courses were excluded from fitting. Earlier studies have inspected other runners from these events. They test transfer across courses and events, with limited evidence for future power levels.
- The CM comparison uses 18 new runners per event. For Custom, 50 per event from the first pool and 16 per event from the reserve pool informed iteration. The last 10 per event were kept separate until the recovery proposal rule was frozen. The final check uses the same two events.
- Each shop gets enough SP to repurchase the original skills at zero hints without Fast Learner, plus alternatives in the shop. No skills are forced. CM uses personal wins, Great mood and a separate event sample. Custom sees the runner, shop, course and a typical mixed nine-runner field with balanced risk. It receives no event lineups.
- Search budgets were 40,000 in CM and 39,998–40,000 in Custom, which assigns equal-size final batches. Evaluation is additional offline work. Both arms face the same teammates, course, seed and held-back opponent draws. The pinned simulator digest was `4df54cd6fc1c974977a7ff01d1180b93b775f9395e9ed7c520697e97ebba92ed`.

### A difficult real shop

An independent diagnostic used a 2,952 SP shop and a 17-skill, 2,946 SP reference containing In Body and Mind. The reference differs from the originally saved selection. Searches started empty. Reference matching happened after search. There are no runner IDs or reference purchases in the new scoring rules.

| Search | Exact list raced | Exact finalist | Exact winner | Winner included the skill |
| --- | ---: | ---: | ---: | ---: |
| Earlier CM | 1/16 | 0/16 | 0/16 | 6/16 |
| Updated CM | 13/16 | 7/16 | 5/16 | 10/16 |
| Updated Custom | 8/8 | 8/8 | 0/8 | 8/8 |

The search repetitions use different seeds across versions. The subsequent judge pairs the recommendations on fresh draws, with rotating teammates from a 19,216-team pool. Across 16 batches of 4,096, CM improved from 20.012% to 20.468% (+0.456 ± 0.369 points). The reference reached 20.874%. Across a separate eight batches, Custom moved from 20.184% to 19.977% (−0.208 ± 0.570 points), while the reference reached 21.46%. The remaining Custom gap here is in final ranking. A useful next check is disagreement between predicted and measured traffic effects on fresh shops with closely matched finalists. Keep this particular runner out of training.

## What changed

1. **Alternative ways to pay for a skill.** A grouped SP dynamic program prices each endpoint with six sets of weights. It can replace several purchases and downgrade a tier to afford another skill. It respects existing skills, legal tiers, exclusions and locks. This extra pass is bounded to 128 choices and 8,500 SP. The normal search still works beyond those limits.
2. **Shared skill interactions.** The two searches share prerequisite, activation, timing, overlap and net HP estimates. The scorer checks the whole inventory, including replacements and conditional evolutions. CM combines course expectations with observed activation rates, rival pressure and fatigue. Custom uses predicted field opportunities.
3. **Uncertain cuts.** When a candidate close to the elimination threshold loses on a few paired draws, CM can reconsider one challenger using the number of races where outcomes differed. Custom uses timing uncertainty. This is a screening heuristic. CM finalists still compete on fresh common draws.
4. **Competitive calibration.** Custom fits a ridge regression to within-shop errors left by the historical scorer. Equal weighting of weaker, comparable and stronger fields reduces dependence on the observed mix. Training reuses 1,056 runner/course cases × 16 purchases × 3 fields × 192 draws. Coefficients are halved at export and the ranker uses a quarter of that adjustment. The rank export grew by 1,655 bytes. The offline race records stay outside the app.
5. **Model disagreement.** A physical estimate gets a limited share of the existing race budget. The search also checks lists that score well under only one model. Median counts were 111 distinct lists raced in CM and 112 in Custom. Finalists received a median 3,665 and 2,712 fresh draws each respectively. These are sampled searches.
6. **Stamina tradeoffs.** Custom measures how far from the finish HP ran out. It limits the extra forecast penalty to the part beyond typical prediction error, capped by the selected risk preference. Auto checks zero and one debuffer where possible. Fixed HP stress is applied only once. If early depletion reaches 2%, full spurts fall below 95% or the reserve falls below 3%, Custom can spend up to four existing slots on alternative purchases gaining at least one percentage point of expected recovery. Merely adjusting a finalist score could never rescue an omitted recovery.

### Mechanical reference

[Course and skill estimates](../desktop/advisor_effort.py) read GlobalSim parameters once per shop. For a flat reference run, sum phase distance times HP cost per metre, including the late guts multiplier. Subtract course distance from that cost and divide by the strategy's HP per stamina point to estimate required effective stamina. The spurt planning budget ends 60 m early. Finishing with HP requires covering those last 60 m too.

A skill's net HP estimate includes healing, direct drain, stamina changes and the extra cost of running faster. The movement estimate integrates speed gain over useful duration and acceleration over the remaining ramp. The one-cast range allows a missed activation or ideal timing. It cannot bound a race result. Slopes, blocking, position changes, actual trigger timing, repeated activations and other skills can change outcomes. Use the reference for candidate selection and diagnosis.

## Repeat the check offline

Use the same archived training root, held snapshots (`cm16-post.json` and `cm17.json`), plan, engine bundle and test script for both revisions. Keep the private baseline file outside source control. Run the record step on the baseline and the compare step on the candidate with a separate file for each mode and panel.

```powershell
python -B scripts/check-advisor-portfolio.py $archive $held --bundle $bundle --mode cm --panel fresh --count 18 --record $private
python -B scripts/check-advisor-portfolio.py $archive $held --bundle $bundle --mode cm --panel fresh --count 18 --compare $private
python -B scripts/check-advisor-portfolio.py $archive $held --bundle $bundle --mode custom --panel last --count 1 --mechanics
```

Counts are per event. Custom uses `fresh --count 50` (marked `repeat` in the CSV), `reserve --count 16` and `last --count 10`. The mechanics export reports SP, effective stamina needed, HP reserve, net HP change, single-cast movement range, estimated movement and late share. It does not run races. Future tuning should reserve new event data before examining the results. See [Custom training and validation](advisor-solo.md).
