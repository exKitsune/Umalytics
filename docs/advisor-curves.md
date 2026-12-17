# What a faster curve tells us

A time curve further left means earlier finishes. Its width measures variability. Competitive win rate also depends on which opponents and teammates are present in each race. Two aggregate curves lose that pairing. A large time gain in an easy win can have no effect on win rate.

## Reading the comparison

- Custom times the runner without rivals. The field model separately estimates interactions. When five landmarks all lead by at least 10 ms, the paired mean clears its margin, and the same build is faster by at least 10 ms on 55% or more draws, the comparison calls out a disagreement with the field estimate. These are presentation thresholds. They do not prove every quantile is faster.
- CM records the number of matched draws where one build finishes at least 10 ms earlier and how many of those have a different win outcome for the selected objective. A change can go either way, especially for team wins. The paired win totals give the direction.
- The worker records HP on the first simulation tick crossing the line, rounded to 0.01% of maximum HP. The histogram has a separate zero reading and at most 100 positive intervals, each inclusive on the right. The median and low-reserve frequency use the original readings. Exhaustion is a separate race flag. A runner can recover after running out, and tiny positive readings can round to zero. The 3% guide describes the reserve, not the result of adding a debuff at another time.
- A comparison without complete HP data omits the graph. Updated workers still support old requests. A paired rematch gets its own bins and counts. No individual race log is saved for either graph.

## Does weighting the curve improve selection?

[Anonymous measurements](advisor-curves.csv) cover 510 finalists in 92 Custom searches. Each search used the Thorough 40,000 budget, mixed field, typical strength, balanced risk and zero extra drain. Each finalist then raced on 4,096 common competitive draws per shop using the same held opponent trios and matched rolls. The first 56 shops repeat the CM16 and CM17 alternatives panel. We checked the same ordered buys before reusing those competitive results. The next 36 shops used 12 additional runners each from CM16, CM17 and CM18. CM18 is represented in training. These are simulator tests with a small number of events.

Changes below are mean percentage points relative to the first field-model recommendation, weighting each shop equally. Negative exhaustion means fewer races with empty HP.

| Selection rule | First 56 personal wins | Additional 36 personal wins | Additional 36 team wins | Additional 36 exhaustion |
| --- | ---: | ---: | ---: | ---: |
| Lowest average time | −1.65 | −2.30 | −1.61 | +4.64 |
| Reward a consistent time lead | −0.67 | −0.94 | −0.62 | +2.28 |
| Most median HP | −0.40 | −0.48 | −0.36 | −1.77 |
| Fewest finishes at or below 3% HP | −0.14 | −0.34 | −0.21 | −1.75 |

To reproduce the table, group the CSV by case and preserve build order for ties. For the second rule, take the smallest lead in seconds over Build 1 at the mean of the fastest tenth, p10, median, p90 and mean of the slowest tenth. Floor the lead at zero and subtract scoreGap. Choose the highest result among builds within 0.06 model units. The remaining rules directly compare meanMs, hpMedianPct or atMost3PctCount. Subtract the Build 1 field counts from each choice and divide by fieldDraws. The score gap is an internal preference, never a probability.

The follow-up panel uses the same draw procedure as the [alternatives replay](advisor-alternatives.md). Use probe offsets 200 through 211 inclusive, case keys event × 1,000 + 701 through 712, search seed 678330 + key, test seed 746325 + key. Keep all named inventories private. Score held fields only after finalizing the recommendations. Use the separate withheld-only replay for model promotion.

## Search decision

Keep the existing competitive ranking. Custom 12 can spend one existing confirmation seat on a close candidate leading all three screening favorites at every decile from 10% to 90% by at least 20 ms. It must be within 0.06 model units and within two points of the leader on exhaustion and five points on the low-reserve rate when measured. This uses the second screening heat with at least 64 runs and fresh confirmation draws. Comparing with and without the rule yielded identical ordered lists in all 36 additional shops. There is no measured win-rate gain from this rule. No model was retrained.

## Worker checks

Across 6,912 paired layouts on each of two courses, native CPU, CUDA-assisted and forced reference runs agreed on all returned race fields, including finish HP. Another 216 small-batch CPU and reference results matched. This exercises the compact rematch and full result formats. The GPU-assisted batches included both GPU and CPU work.
