# Does the Advisor transfer across events?

[Per-runner purchases and rematches](advisor-transfer.csv) · [Search mechanics](advisor-performance.md) · [Latest multi-skill swap test](#searching-for-multi-skill-swaps) · [Previous 200-ace experiment](advisor-repurchase.md)

**The original transfer benchmark improved both measures on all eight event averages against the previous Advisor.** The improvement persisted on courses excluded from training. Against uma.moe the **24 fresh shops were too close to call**, even after extending the test to 12,288 rematches per build. Comparing the two on GlobalSim can favor the search optimized on GlobalSim. The smaller independent comparison below tests for that concern.

## Results on fresh runners

| Matched GlobalSim result | Aces | Prior WR | New WR | Change in percentage points, 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Fresh aces, Runner personal | 384 | 24.033% | 24.626% | +0.593 [+0.446, +0.740] |
| Fresh aces, Team | 384 | 41.226% | 41.684% | +0.458 [+0.320, +0.599] |
| Held-out events, Runner personal | 96 | 22.320% | 22.917% | +0.597 [+0.295, +0.899] |
| Held-out events, Team | 96 | 41.258% | 41.743% | +0.485 [+0.163, +0.803] |

The held-out events are a subset of the 384 fresh aces. On the 328 fresh aces with no incompatible original purchases, the gains were +0.578 points personal and +0.490 team. Removing one event at a time gave +0.543 to +0.648 personal and +0.414 to +0.493 team. Resampling entire events yielded 95% intervals of +0.421 to +0.757 personal and +0.340 to +0.584 team. These estimates describe the eight tested events and available game mechanics.

### Which events improved?

Each event contributed 48 fresh aces. Entries compare the new search with the previous Advisor, in percentage points. Individual-event intervals include zero on some courses. CM16 and CM17 were held out completely.

| CM | Surface and distance | Runner personal | Team |
| --- | --- | ---: | ---: |
| 16 Leo | Turf 1,200 m | +0.373 | +0.358 |
| 17 Virgo | Dirt 2,000 m | +0.820 | +0.612 |
| 18 Libra | Turf 1,600 m | +0.699 | +0.441 |
| 19 Scorpio | Turf 2,200 m | +0.942 | +0.768 |
| 20 Sagittarius | Turf 2,500 m | +0.637 | +0.314 |
| 21 Capricorn | Turf 1,200 m | +0.210 | +0.215 |
| 22 Aquarius | Dirt 1,600 m | +0.750 | +0.631 |
| 23 Pisces | Turf 2,000 m | +0.312 | +0.329 |

All four strategy groups improved on average against the previous release. The biggest gains were on Pace Chasers, +0.847 personal and +0.780 team. That group remained difficult against uma.moe.

### How does it compare with uma.moe?

On **24 fresh shops across two held-out events**, the personal win rates were 26.117% for Advisor and 26.061% for uma.moe. The gap was **+0.056** [−0.629, +0.731]. Team rates were 48.620% and 48.664%, a gap of **−0.045** [−0.672, +0.568]. Both differences are consistent with a tie. The previous Advisor scored 25.765% personal and 48.130% team on the same shops. All differences use unrounded rates.

On personal wins Advisor finished ahead on 10 aces, tied on two and behind on 12. On team wins the split was 10 / 0 / 14. Among the 20 whose original inventory had no statically incompatible skills, the differences were −0.211 personal and −0.208 team. The largest negative subgroup average was for Pace Chasers, −0.419 personal and −0.773 team. Each strategy has **six** observations in this comparison.

The first 200 shops averaged **+0.413 personal** [+0.143, +0.697] and **+0.120 team** [−0.090, +0.333] against uma.moe. Advisor was ahead, tied or behind on 109 / 5 / 86 for Runner and 94 / 5 / 101 for Team. Half the sample comes from CM23. Giving each of the six events equal weight reduces the gaps to +0.214 [−0.023, +0.452] and +0.020 [−0.232, +0.253]. These shops informed development, and most of the apparent win comes from one event.

| Event | Matching shops | Personal gap vs. uma.moe | Team gap vs. uma.moe |
| --- | ---: | ---: | ---: |
| CM16 Leo, held out | 12 | −0.065 | +0.059 |
| CM17 Virgo, held out | 12 | +0.177 | −0.149 |
| CM18 Libra | 24 | +0.465 | +0.359 |
| CM19 Scorpio | 16 | +0.232 | +0.311 |
| CM20 Sagittarius | 20 | +0.153 | −0.439 |
| CM21 Capricorn | 20 | −0.106 | −0.088 |
| CM22 Aquarius | 20 | −0.156 | −0.291 |
| CM23 Pisces | 100 | +0.700 | +0.268 |

Pooling all 224 shops gives +0.375 personal and +0.102 team. Giving each event one vote across all eight changes the means to +0.175 personal and +0.004 team. This combined result mixes development and new shops. It is useful for checking the effect of the uneven sample. The separate fresh comparison is the more credible test of transfer. The equal-event intervals, [−0.005, +0.376] and [−0.189, +0.191], both include zero.

As a [second check](advisor-transfer-repeat.csv), I repeated the comparison on the **same 24 shops** with 8,192 extra GlobalSim draws per distinct build. The gap was +0.024 personal [−0.672, +0.737] and +0.215 team [−0.313, +0.748]. Combining both streams for 12,288 draws per build gives **+0.035 personal [−0.614, +0.692] and +0.128 team [−0.400, +0.648]**. The team gap changed sign. These extra draws reduce simulation noise on the existing shops. The number of independent aces stayed at 24.

Of 224 website recommendations, **211 spent more than 3,200 SP**. A 3,200-SP preview in an earlier import template was unrelated to the live budgets. Earlier recommendations for the original 200 were reused where available, and the remaining shops were completed. The site can drop the fan field on import. Rechecking 35 earlier shops with fan-dependent rules and verified fan counts left all 35 chosen lists, prices and displayed forecasts unchanged. The 24 new imports included an explicit check of the fans field. These checks validate the observed purchases. No claim about hidden settings or the site's internal race count follows from them.

The tables compare purchases on the same draws. The site's displayed optimizer win rate can differ sharply from a rematch result. No estimate of the site's training method is necessary for this test. For example, case 1711 showed 0.0% in the website optimizer. Its selected purchase won 83 of 4,096 local rematches, about 2%. The original purchase won twice and the new Advisor build won 88 times. A difference in race count says little about the quality of proposals, the sampling design or the accuracy of the underlying simulator.

### Separating team wins from personal wins

A shared shortlist eliminates one source of variation between objectives. The same four purchases race the same fields. Changing the objective selects the purchase with the most wins for that objective. This can still select the wrong winner on fresh races. Team win rates include two allies, and the personal win rates can move in the opposite direction. A runner taking first from an ally improves personal win rate without increasing team win rate.

To quantify this effect, count transitions on each draw between three outcomes. A rival wins, a teammate wins, or the focal runner wins. The archived table records the nine possible transitions for each pair of recommendations. Its row and column totals must match both win rates and sum to 4,096.

On the 384 fresh aces the two objectives agreed 257 times. Across the 127 different purchases, the Team pick turned 152.11 losses per 1,000 races into team wins and turned 152.47 wins into losses. It replaced a teammate as winner 45.03 times and ceded a win to a teammate 47.20 times. Its personal rate fell by 0.409 points [−0.597, −0.220] in those 127 cases. Team wins were effectively tied, with a gap of −0.036 [−0.211, +0.141]. Across **all** 384 aces, Team minus Runner on team WR was −0.012 [−0.071, +0.048]. On the two held-out events it was +0.026 [−0.079, +0.141].

The leader in any search benefits from measurement noise. Across all fresh aces, reported personal WR was 0.233 points above its independent rematch on average. Team WR was 0.298 points higher. The median absolute gaps were 0.553 and 0.579 points. That is enough to change which of two close builds ranks first. Team still measures the correct outcome for support and disruption. With a conventional ace and two close builds, personal win rate can be a useful deciding factor.

### Does a different ranking help?

I re-raced **all four** finalists for the 84 development shops on 8,192 fresh draws each. This isolates the ranking decision after candidate generation. Scoring by average placement cost 0.027 points of team WR and by average finish time cost 0.038, with wide intervals for both. Picking by personal wins changed 18 shops and added 0.098 points of team WR [+0.010, +0.192]. Scoring each team win as one and each personal win as an extra half changed eight shops and added 0.059 points [+0.011, +0.122]. These are exploratory comparisons on the same development data. Choosing the highest team rate *after seeing the rematch* would have gained 0.293 points. That optimistic figure includes noise from picking the largest measurement.

The [development finalists](advisor-transfer-finalists.csv) and [fresh finalists](advisor-transfer-ranking.csv) have separate ledgers. The ranking experiment was added after inspecting the original control comparison and the development shortlist. Both the coefficient and the decision to use it for the entire fresh set were fixed before re-racing any fresh finalists.

I then applied the same half-weight rule to all 384 fresh aces. It changed 39 picks, including 37 where it selected the personal leader. It gained **+0.036 points of team WR** [+0.008, +0.066] and +0.079 personal. The gap was positive in six events, with −0.022 on CM16 and −0.011 on CM23. Picking the fastest average time lost 0.138 team points and picking the best average placement lost 0.095. This is a small secondary finding. The primary comparisons above still use the original Team rule.

The Team view now highlights a **Balanced pick** when this rule prefers a different build. It is offered in contextual 40,000-race ace searches, has no extra race cost, and leaves the measured leader and every reported win rate unchanged. A teammate converting a loss to first counts once. The selected ace winning counts one and a half. If the team picks are close and you want to rely on your ace, inspect the SP and skill trade in this option. A support runner has a different job.

On the extra 8,192 draws the original personal leader still finished first or tied on 251 of 384 shops. The team leader did so on 193. The original leaders were within one percentage point of the highest measured rates on 359 and 346 shops respectively. These tests quantify ranking stability **within the final four**. All four can still miss the best possible combination.

## Independent judging

The [Team Compare table](advisor-transfer-external.csv) comes directly from [uma.moe Team Compare](https://uma.moe/simulator/teams). For each case, load the original shopping list, uma.moe’s top recommendation, and both Advisor recommendations with the original two teammates. Identical trios only need one slot. Set 2,000 shared rooms and seed 9246300 plus case number. Confirm all runner names, stats, styles, skill counts, the CM opponent label and the seed before running. Each slot uses the same rooms, gates and race seeds within that website comparison. Count individual wins from the accessibility labels, including tiny segments rounded away in the chart. Require exact agreement between the team total and gains and losses relative to the original. A stale result invalidates a run.

I used the public UI at a minimum interval of 220 seconds between new website runs in the paced portion. The local batched searches and rematches made no optimizer calls to the site. Each engine samples its own field. Team Compare cannot take the sealed GlobalSim rematch panel. Team Compare’s field may overlap the optimizer's own opponents. These are independent calculations on matched purchases with different simulators. Neither is a live-game outcome.

The five cases chosen before the primary evaluation were cases 1–5. They all come from CM23. On those five, Team Compare gave Advisor +0.550 points personal and +0.340 team compared with uma.moe’s picks. On the same five GlobalSim gave +1.045 and +0.791. Case 1, Kitasan Black, gained 42 personal wins and 27 team wins across 2,000 rooms. Case 2 gained two personal wins and both trios won 259 rooms. Small subsamples can move substantially with a single result.

The eight additional comparisons were the first four fresh site shops from each of CM16 and CM17. That covers all four strategies once per event. I chose this expansion after the original evaluation plan. The first five and the eight extra cases are reported separately to avoid conflating the site samples.

The 13 independent tests used 26,000 shared rooms and 86,000 simulated races across distinct lineups. Positive numbers favor Advisor.

| Sample | Aces | Team Compare personal | GlobalSim personal | Team Compare team | GlobalSim team |
| --- | ---: | ---: | ---: | ---: | ---: |
| Planned CM23 | 5 | +0.550 | +1.045 | +0.340 | +0.791 |
| Extra CM16 and CM17 | 8 | −0.081 | +0.598 | +0.050 | +0.586 |
| All website checks | 13 | +0.162 | +0.770 | +0.162 | +0.665 |

The independent 95% intervals across 13 aces were −0.558 to +0.873 personal and −0.727 to +1.046 team. Both engines favored the same build in ten personal comparisons and ten team comparisons. Three personal and two team comparisons switched direction, with one team tie. On the eight extra checks, both website differences are near zero despite positive local averages. This is evidence to treat local estimates cautiously. A simulator can favor the skills targeted by its own search. Opponent selection and finite sample noise can also move the results.

Two results explain why an overall average can hide useful information.

* **Narita Taishin, case 1604.** The website spent 610 SP on Burning Spirit SPD and Sprint Corners ◎. Advisor’s Team pick used 600 SP for the lower corner tier, two straightaway skills, Focus and Hesitant Pace Chasers. It won **43 more team races** in 2,000 website rooms, up 2.15 points, and 2.12 points more in GlobalSim. The ace personally won 30 fewer races in Team Compare. A metric limited to the ace misses this trade.
* **Oguri Cap, case 1702.** The website favored a package including Gourmand, Straightaway Recovery, Superb Gait and Unstoppable. Advisor used Hydrate, Corner Recovery ○, Professor of Curvature and several cheaper options among its changes. In 2,000 website rooms every team win came from Oguri. The website won **50 more rooms**, a 2.50-point lead. It also won on GlobalSim’s original 4,096 draws. This is a different shop from the UF4 practice example.

Several purchases changed at once in each comparison. The experiment measures the value of those packages. It cannot attribute the gap to a single recovery or acceleration skill.

## What changed

When an ace enters a Champions Meeting with a large shop and a budget of at least 20,000 races, Advisor builds a profile for that runner on that course. It draws the opponent profile from the training portion of the selected event. Every course uses the same four offline models. Switching events changes the live measurements, including the opponents, without retraining the app.

The search uses five steps.

1. Apply locks, exclusions, available SP, skill groups and conflicts. Run checkout with the locked purchases to recover the starting inventory, including any evolution decisions. A tier replacing an owned skill competes on its **incremental** value.
2. Summarize course geometry, phases, eligibility, weather, ground, runner attributes, team composition and rivals. Sample up to 384 training trios for field features such as pace, stat gaps, skill counts and potential stamina drain. Historical popularity and outcomes from rival simulations are additional sources of proposals.
3. Solve many versions of a grouped SP knapsack. A forward and backward pass can price a completion with each skill forced in. Simulate legal inventories and matched omissions on common fields. Measure speed, placement, spurt, stamina, activation and changed winners. Shrink noisy measurements with small regression trees. For comparable tiers, share information only about a common effect with matching trigger rules. Keep an independent estimate too.
4. Race complete alternatives. A timing calculation considers when enough recoveries are likely to activate, including backups. Other proposals explore activators, simultaneous upgrades and downgrades, paid substitutions, empirical skill interactions, and exchanges around the leaders. In training heats, compare finishes with the best rival and teammate and with other draws from this field. A close alternative can survive by winning different races from the leaders.
5. Compare up to four finalists with fresh opponent trios and the actual checkout. Finalists share draws for unchanged skills and [compatible upgrades](#comparing-upgrades). Independent benchmark rematches retain ordinary skill draws unless specified. Count personal and team wins directly. The search model gives no credit in the reported win rates. A winner breakdown distinguishes skill swaps that turn a loss into a team win from those that change which teammate finishes first.

The small-shop path still enumerates all legal checkouts when they fit its limit. The large-shop path is a bounded search. Pair coverage means skills appeared together in a legal purchase, with no promise that every interaction or spending plan received a precise estimate. The group model and timing calculations approximate values for screening. The simulator still decides actual triggers and race results. Quick can step below 20,000 on slower machines. Debuffer, League of Heroes, Team Trials and [Custom race](advisor-solo.md) objectives use their own search paths.

## Training without future opponents

The training set used 88 separate aces from each of CM18 through CM23. Each contributed its original inventory and four legal variations with different priorities for stamina, acceleration and spending. Each full build shared fields with controls that suppressed one skill. For each purchase, 144 draws supplied features and a separate 208 supplied labels. The count was **17,531,008 simulated races** for 47,164 paired effect estimates on 528 aces. Reused build variants share the same runner. They do not count as independent aces.

Four compact tree ensembles estimate mechanical and win effects before and after the pilot. No outfit, runner, event, course or skill ID enters the fitted feature matrix. The app can still recognize a skill's rules from the catalog and use current event data for same-outfit proposals. Geometry and rule combinations can identify familiar settings indirectly. Cross-event testing matters for that reason.

For the model targeting 65% personal and 35% team win changes, leave out one entire event, fit on the other five, then repeat for every event. Root mean squared error fell from **2.099 to 1.559 percentage points** versus the raw paired pilot on the independent labels, a 25.7% reduction. The exported, rounded trees achieved 1.560 points on a separate numerical replay. This measures one-purchase prediction error. It cannot establish the improvement in complete builds. The deployed model uses all six training events. Two additional events, CM16 and CM17, were excluded from fitting and from development comparisons.

The export uses deterministic numeric splits in Python. LightGBM is an offline fitting dependency only. The shipped model contains no player inventories or network calls. Its normalized SHA-256 is `c8b29d8dd8361130f0fd522eafee8ddee272b9081b46c206806e3decb16e8dcc`.

## The test design

* The **earlier 200** are the shops from the [repurchase study](advisor-repurchase.md). A subset of 84 informed design decisions. The entire group is a development benchmark.
* The **384 fresh aces** are 48 per event drawn from separate source trios. Selection cycles across strategies in a shuffled pool of eligible runners. There are 99 Front Runners, 99 Pace Chasers, 98 Late Surgers and 88 End Closers. The **96 across CM16 and CM17** also test new course and event combinations. The two held-out events predate the training data. Their results test transfer to unfamiliar settings. A future patch could change the mechanics.
* Each shop has its actual native unique, the observed paid inventory and extra options including inexpensive, situational and low-value skills. The budget exactly covers every original endpoint at hint level zero without Fast Learner, including prerequisites and the gold price of an evolution. Recorded evolutions are treated as available. These are simulated repurchases. Shops have 40–63 paid options, including 23–39 added offers. Budgets range from 2,540 to 5,210 SP (median 3,650) on the earlier 200 and from 2,280 to 5,660 SP (median 3,560) on the fresh 384. The 24 new site comparisons use 2,760–4,140 SP (median 3,485). Actual hint levels, alternatives at career end and unrecorded evolution progress cannot be recovered from an archived runner.
* Every source inventory passes a purchase replay. Focal aces have a single level-five unique, compatible supported skills, A or S for distance, style and surface and at least 13 skills in the new sample. The study excludes focal debuffers and Runaways. Opposing teams keep their debuffers. An original purchase may be ineffective in that race, so the report also checks the subset without such purchases.
* Each internal search gets 40,000 races. Each recommendation then competes in **4,096 extra rematches** on the same two opposing trios per draw, with the same teammates, course, Great mood, gates and race seeds. Identical inventories share one simulation. A new seed stream is used for rematches. The external site's own estimate is stored separately. The main tables use GlobalSim as the judge. The independent check uses uma.moe’s Team Compare.
* For Runner, take the finalist with most personal wins. For Team, take the one with most team wins. Break ties by lower cost, then display order. Compare the first [uma.moe optimizer](https://uma.moe/simulator/skills) recommendation against both. The website optimizer and Advisor have different internal opponent and ally options. The rematch equalizes these conditions.
* Each ace receives equal weight. Report paired differences in percentage points and 95% percentile intervals from 20,000 bootstrap samples of **aces**. Also resample whole events and omit one event at a time. Aces from one event face the same population. With eight events, and only two completely unseen ones, uncertainty about future events is much larger than a race count alone suggests. Subgroup comparisons are exploratory.

## What the estimates can and cannot identify

The skill-only check hides all other paid purchases, fits on five events and scores the sixth. Across 2,640 inventories the best measured effect appeared in the five highest-ranked offers 55.2% of the time under the initial mechanics heuristic and 64.4% under the combined proposal score. This stress test removes popularity and SP costs. It ranks **observed purchases** by paired omissions. It does not ask whether every offer in a shop would be worth buying.

On the same inventories with 144 paired pilot draws, the raw measured win effect placed the best skill in its top five 65.5% of the time. The exported model reached 73.8%. Its error was lower on all six events, even when evaluating the rounded trees used by the app. The pilot targets a 65/35 personal/team mixture, while the initial win prior uses 59/41. The two stages are separate comparisons. A pilot pair suppresses an effect within a real build. A skill's contribution can change when combined with different purchases.

### Why can a suggested purchase have negative impact?

The displayed average is the observed change when the search removes a purchase from several different combinations. A team win still counts if another teammate wins. A high activation rate alone tells us little about how often the winning team changes. The model proposes contenders. Complete builds compete on fresh races to determine their order. The small early estimates can have the wrong sign and their effects can overlap.

In the UF4 Oguri Cap practice example, the 40,000-race CM23 Team search gave each complete finalist 3,289 races. The balanced alternative (Build 2) won 1,979 team races, seven fewer than Build 1. Oguri won 86 herself, 24 more than in Build 1. Five of the 17 purchases had a negative early estimate. Beeline Burst gained four team wins and lost six over 142 matched races spread across 73 builds. That is −1.41 percentage points, with an exploratory 95% range of −9.8 to +6.6.

We tested those five purchases again on Build 2 alone. Each of two checks used 65,536 fresh draws against the same CM23 population of 16,083 eligible trios, cycling through shuffled teams. Each draw had six versions, the full build and five single omissions. Freed SP stayed unspent. The first check held random skill rolls aligned as in the Advisor build check. The second rebuilt the purchases and let the engine roll each list normally. Each used 393,216 simulations. This is a follow-up on the same runner and event, outside the search budget.

| Purchase | Early team estimate | This build, team | This build, personal | Ordinary rolls, team |
| --- | ---: | ---: | ---: | ---: |
| Beeline Burst | −1.41 | +0.58 [+0.17, +0.99] | +1.28 | +0.79 [−0.07, +1.64] |
| Nimble Navigator | −0.70 | +0.34 [+0.15, +0.52] | +0.97 | +0.18 [−0.67, +1.02] |
| Medium Corners ○ | −0.70 | +0.28 [−0.02, +0.59] | +0.60 | +0.37 [−0.51, +1.24] |
| Fighting Spirit | −0.70 | +1.23 [+0.85, +1.61] | +2.52 | +0.83 [−0.02, +1.68] |
| Superb Gait | −0.70 | +0.70 [+0.32, +1.08] | +1.13 | +0.60 [−0.26, +1.46] |

Values are changes in percentage points with the skill included. Each check used matched intervals with 5% error divided across five skills and two win metrics. Seeds were 81534537 and 92380175 respectively. All five personal intervals cleared zero in both checks. Four team intervals cleared zero with aligned rolls. The second check changed more unrelated outcomes and had wider team intervals, all including zero. Swapping in another skill would require a separate test. This example says little about other runners or the best alternative use of the SP.

Build 2 spent 3,200 SP on Right-Handed ○, Firm Course Menace, Spring Runner ○, Corner Adept ○, Corner Recovery ○, Beeline Burst, Nimble Navigator, Homestretch Haste, Medium Straightaways ○, Medium Corners ○, Pace Chaser Straightaways ○, Pace Chaser Corners ○, Triple 7s, Head-On, Fighting Spirit, Unstoppable and Superb Gait.

### How much does each part of the field matter?

Refit each model with a group of inputs removed and evaluate it on the omitted event. Each entry is the extra prediction error in percentage points after removing those inputs. A positive number favors retaining them. Parentheses show the number of events where retaining the group improved error.

| Inputs removed | Initial win estimate | After the pilot |
| --- | ---: | ---: |
| Rival profile | +0.0523 (5/6) | −0.0054 (0/6) |
| Teammate profile | +0.0555 (5/6) | −0.0006 (3/6) |
| Course and timing features | +0.0078 (3/6) | +0.0030 (3/6) |
| All three and runner stats | +0.2214 (6/6) | −0.0031 (3/6) |

The measured races capture much of the context on their own. They still use the actual course and field in every run. The feature groups overlap, some indirect proxies remain and no individual row is an estimate of win rate gained. The table gives a reason to keep context in the initial ranking and test a leaner model after the pilot.

## How much of the search space did it cover?

All 584 searches used exactly 40,000 races, a total of 23,360,000 races for the new Advisor alone. The [per-ace coverage ledger](advisor-transfer-coverage.csv) records the full allocation.

* The typical shop had about 108 billion legal purchase lists. The median search scored about 99,500 possible moves and raced 98 distinct builds in the competitive screen. A scored move can be a duplicate or a change to a single list. It is not a simulated race.
* Across all shops, the pilot included all 24,375 eligible offers and all 493,103 SP-feasible two-skill combinations at least once. The subsequent competitive screen included 493,093 of those pairs and 8,896 of 9,000 selected triples. An offer had at least 89 paired observations across at least 18 purchase contexts in this test. Larger shops may have fewer observations per offer.
* Every search used every trio in its eligible pool at least once. Pools spanned 6,591–13,453 different trios. Training and finalist groups were disjoint. A candidate can only see a subset. Each finalist received a median 3,703 validation races, with 3,514–3,889 across shops. The study paid for 4,096 additional judging races per distinct purchase.
* A typical list can still be beaten by a missed combination. Testing two skills together once cannot isolate whether their effects reinforce one another. Aim for a good legal shortlist and measure its performance on new opponents.

## How often does it give the same advice?

I repeated 40,000-race searches with three seeds on the first four development shops in each of six events. Each list then faced the same 4,096 fresh draws for that ace. Every shop contributes three comparisons between seeds. These 72 comparisons share 24 aces.

| Difference between seeds | Runner | Team |
| --- | ---: | ---: |
| Identical purchases | 1 / 72 | 1 / 72 |
| Mean overlap, shared skills divided by the union | 73.2% | 72.5% |
| Median rematch win rate gap, absolute | 0.90 pp | 0.66 pp |
| 90th percentile gap | 2.36 pp | 1.97 pp |
| Gaps of at most one point | 40 / 72 | 47 / 72 |

[Seed-by-seed purchases](advisor-transfer-seeds.csv) show a typical change of about three purchases. Similar estimated win rates can hide different solutions. A fixed purchase list is reproducible on the same seed, while the best result of a new search remains variable. Rematch differences also contain some measurement noise. The UI shows net changes to skills and SP between builds and how many paired races actually changed the team outcome. The “too close to call” label is useful here. It does not guarantee equivalence.

## Development comparisons

We tried 19 combinations of purchasing, scoring and finalist rules on the same 84 development aces. Each one used 40,000 races, then 4,096 matched judging draws with seed 1680920 plus case number. Reusing this panel helps compare proposals and makes the apparent winner optimistic. The fresh panel and new judging seeds address that selection problem. The [development counts](advisor-transfer-variants.csv) cover all 19. These examples show why the final version includes several ways to generate purchases.

| Candidate | Personal change vs previous Advisor | Team change vs previous Advisor |
| --- | ---: | ---: |
| Guided initial purchases | +0.218 pp | +0.094 pp |
| Matched skill draws | +0.326 pp | +0.212 pp |
| Sharing estimates across compatible tiers | +0.508 pp | +0.220 pp |
| Keep builds that win different races | +0.535 pp | +0.358 pp |
| Alternative packages around the leaders | +0.476 pp | +0.393 pp |
| Train a separate prior with all other purchases hidden | +0.530 pp | +0.293 pp |
| Selected search, including close finishes and backup recoveries | +0.689 pp | +0.396 pp |

Each row describes a whole design. Multiple details can change between designs. The separate opening model reduced error on a single purchase to 2.419 points from 2.593. In 84 full searches its results were 0.159 points lower for Runner and 0.103 lower for Team than the selected version. Neither gap establishes a reliable difference. The separate model would add another 77 KB and another fitting step, so it stays out of the app.

The [frozen search specification](advisor-transfer-plan.json) records the cases, events, source digests, primary comparison and planned site samples. Its SHA-256 was `2c0676068a523c73e6cc3ae1184de77d685f5617ae86b4682b4c1172dc152280` before running the main panel. Python hashes use LF line endings. The proposal model, sampling rules and ranking code stayed fixed. Five of 13 source files now differ from their recorded hashes. The on-demand skill check in `advisor_optimizer.py` now returns wins gained and lost from the same replays used for its intervals. A later worker compatibility change to `advisor_batch.py` recognizes the second margin-capable engine version. The post-run UI and `advisor_comparison.py` add pairwise winner counts and skill comparisons from the same finalists. They consume existing race results without influencing the search or its primary ranking. The optional Balanced pick was added after testing the ranking rule on the fresh panel. Later changes in `advisor_optimizer.py`, `advisor_context.py` and `advisor_personalize.py` support rotating teammates. The original panel used fixed teammates. See the [separate transfer check](advisor-retraining.md#optional-teammate-check).

## Latency and the return from more races

[Per-search timings](advisor-transfer-timings.csv) use a Ryzen 7 7800X3D with an RTX 3090 and a local dataset. Timing starts with the Advisor batch object and includes candidate generation, simulation, opponent observations and finalist comparison. It excludes download, loading the reference files, preparing opponent templates and rendering. These are single-run measurements. Machine load matters. The first 20,000-race measurements overlapped a Rust test build.

| Races | Shops | Median time | Range | Median competitive builds | Median races per finalist |
| --- | ---: | ---: | ---: | ---: | ---: |
| 20,000 | 15 | 4.83 s | 3.30–6.91 s | 61 | 1,680 |
| 40,000 | 15 | 7.25 s | 5.92–10.22 s | 98 | 3,704 |
| 200,000 | 5 | 21.17 s | 20.52–21.64 s | 299 | 20,075 |

Nine of the 15 searches at 20,000 finished within five seconds. All 15 replays at 40,000 matched the first worker's purchases, scores, coverage and search results exactly. A working host CPU remains necessary. The accelerated worker uses CUDA where supported and can run the races on the CPU alone. Hardware and contention change latency.

The five CM23 timing shops also raced 8,192 new draws per distinct purchase. Going from 20,000 to 40,000 changed mean personal WR by +1.257 points and team WR by +0.835. From 40,000 to 200,000 the gaps were +0.039 and +0.054 points, with movement in both directions on individual aces. The sample is too small to quantify the typical benefit. A larger budget tests more complete builds and gives finer measurements on the finalists, with no guarantee of a better purchase on any specific run.

In [five CPU-only searches](advisor-transfer-hardware.csv) all 100,000 races used the native CPU path. Their 20,000-race median was 6.69 s, range 5.95–9.97. Results, skill estimates and coverage matched the accelerated searches. Starting the CPU share at 45% beat the usual allocator in eight of 15 runs at 20,000 races and four of ten at 40,000. The median paired changes were −0.125 and +0.141 seconds respectively. Some runs overlapped a separate replay, including case 1704 at 40,000 and the early CPU runs. There is little evidence to fix a split for all machines. The dynamic split stays enabled.

### Trigger ordering

A delayed skill gains additional effects after other skills activate. The reference solver processes these increments at a specific point in the turn. The previous speed check required every ID to be in order. Evolving a skill can give it a higher ID in its original position, so that check routed large groups of races through the slower implementation.

The worker now permits inversions only when they remain on the same side of **every delayed turn**. Mixed-priority passes retain the older rule. There is no reordering of skills or changes to trigger probabilities. A test in `simulation/instrumentation/advisor/export.rs` checks both accepted and rejected cases. The new path had zero result discrepancies on 48,120 comparisons with the reference worker including ordinary draws, matched skills, omissions and margins. One 29,184-race stress test sent 16,384 races to CUDA and the rest to native CPU. The previous build used the reference path on every race in that batch.

For three Tamamo Cross searches with the same 40,000 seeds, every finalist, skill estimate, coverage count and score matched. Reference fallbacks fell from 35,334, 35,109 and 31,953 to zero. Results in the main table were collected with the earlier worker, whose SHA-256 is `ae15e98218cc44815acfb09f1e01b2f2fc9e2241d0ed036a356a3d6a24600d9d`. Only the Advisor checkout supports this shortcut. A full dashboard replay that needs frames still uses the reference mechanics.

## Reproducing the benchmark

[Winner transitions](advisor-transfer-changes.csv) and the [per-ace results](advisor-transfer.csv) contain skill IDs, roster digests, prices and integer counts. The [shop table](advisor-transfer-shops.csv) lists the stats, grades, offers, full SP costs and race forms in matching order. The conflict column uses a pipe delimiter so that an empty reason is preserved. The tables omit trainer names, account IDs and character exports. Columns named `search` refer to the finalist comparison within the 40,000-race budget. The other local win counts use 4,096 held-out rematches. `externalWR` holds the site’s own reported percentage. Never subtract it from a local percentage.

Install NumPy for the analysis and run the following command to reproduce the tables and an interactive report.

```text
python scripts/report-advisor-transfer.py --details --shops docs/advisor-transfer-shops.csv --ranking docs/advisor-transfer-ranking.csv --repeat docs/advisor-transfer-repeat.csv --finalists docs/advisor-transfer-finalists.csv --seeds docs/advisor-transfer-seeds.csv --external docs/advisor-transfer-external.csv --html compare.html
```

The report checks the panel, spending, application of both objectives, counts and transitions before reporting paired gaps. A partial dataset can be inspected with `--results path --subset`. A partial report cannot certify the complete panel.

To reconstruct the experiment use the same archives, a matching game catalog and a local installed GlobalSim bundle. A later cache refresh can change the opponents. The checks fail on a different digest. Use the following local directories.

* `archive` contains the desktop `data`, `engine-skill-catalogs` and the benchmark’s `cache/pisces.json`.
* `fields` contains the full event archives from `cm16-post.json`, then `cm17.json` through `cm22.json`.
* `historical` contains the earlier samples from `advisor-cm18.json` through `advisor-cm22.json`. Those trios were excluded when drawing the newer panels.
* `measurements` holds offline fitting inputs. Generation is expensive. `--check` on the sampling command compares a regeneration to saved files.

```text
python scripts/replay-advisor-transfer.py archive fields --historical historical
python scripts/replay-advisor-transfer.py archive fields --historical historical --cases 1 104 1601 2301 --search control final --replay
python scripts/replay-advisor-transfer.py archive fields --historical historical --finalists docs/advisor-transfer-finalists.csv docs/advisor-transfer-ranking.csv --cases 1 104 1601 2301 --search final --replay
python scripts/replay-advisor-transfer.py archive fields --historical historical --repeat docs/advisor-transfer-repeat.csv --replay
python scripts/sample-advisor-purchases.py archive fields measurements --historical historical --events 18 19 20 21 22 23
python scripts/fit-advisor-purchases.py measurements --events 18 19 20 21 22 23 --check --validate
python scripts/evaluate-advisor-priors.py measurements --events 18 19 20 21 22 23
```

The first command reconstructs the shops and prices every list. The second can replay every archived list and repeat the searches by omitting `--cases`. The third also checks all four finalists per shop in the ranking analysis. The fourth replays just the second comparison of the website purchases and the selected Advisor builds. Both extra checks use 8,192 draws with seed 2723480 plus case number. Searches use 137621 plus case number. Rematches use 2480920 plus case number. Routine app searches use new seeds. The original controls for cases 1–100 were retained from the previous engine. The other 484 controls run the earlier search on the refreshed opponents. Both use the original joint shortlist without the new contextual search. Each archived result is judged again for this comparison. The browser viewer uses a separate seeded bootstrap generator, so the last digit of an interval can differ from the console.

| Event | Course | Search pool for fresh runners | Rematch pool |
| --- | --- | ---: | ---: |
| CM16 Leo, post-balance | Nakayama 1,200 m turf | 13,453 | 8,192 |
| CM17 Virgo | Ohi 2,000 m dirt | 10,589 | 8,192 |
| CM18 Libra | Hanshin 1,600 m turf | 11,243 | 8,192 |
| CM19 Scorpio | Kyoto 2,200 m turf | 12,375 | 8,192 |
| CM20 Sagittarius | Nakayama 2,500 m turf | 11,543 | 8,192 |
| CM21 Capricorn | Chukyo 1,200 m turf | 11,953 | 8,192 |
| CM22 Aquarius | Tokyo 1,600 m dirt | 7,776 | 7,776 |
| CM23 Pisces | Nakayama 2,000 m turf | 6,591 | 8,192 |

Numbers count trios. Each search further separates its pool for proposal generation and finalist comparisons. Across partitions within an event the code rejects an identical outfit, strategy, stat line and inventory even when seen in two different trios. Public archives do not identify every owner across events. The original 100 Pisces searches retain their historical 7,791-trio pool, which includes the trios later reserved for sampling. This makes those results unsuitable for estimating transfer to new runners. The 48 fresh Pisces searches use the reduced pool.

## Precision of a close comparison

CM comparisons and final rankings reuse the same gates, opponents, teammates and initial random draws for common skills. Each runner keeps its own inventory. Eligibility, actual activations, traffic and the rest of the race can still diverge. A skill absent from a purchase cannot trigger or satisfy a requirement. For workers without this feature or panels covering more than 192 distinct skill IDs, the app falls back to the ordinary draw order. Each comparison is a fresh sample.

A narrow lead can reverse on the next panel. The comparison breaks out wins taken from opponents and wins that moved between teammates. It reports the change in HP depletion with a separate simultaneous interval. A difference in activation rate alone cannot establish a difference in wins. The original screen stores a digest and trial count for each final inventory it actually raced, including skill levels and evolutions. “Outside the original search” refers to the whole build. Its pieces may each have been tried. Older saves have no such record.

Use **Rematch** for a fresh comparison of two CM finalists or a tested My Build. It runs 20,000 new races per build and samples the eligible teams in shuffled passes. Each race uses the same rival trios, allies and conditions for both builds. Each keeps its own purchase and evolution choices. The count reports distinct opposing teams across passes. **Original** restores the initial figures. The app keeps the existing order and the saved original comparison, including when the rematch is stopped. The fresh check is separate from the search budget. Treat a rematch after selecting the most favorable of several results as exploratory.

### Two independent checks

When the dataset includes roles, **By rival debuffer count** splits a rematch by zero, one, or at least two debuffers on the opposing teams. The number of races in each group reflects the current event sample. A negative HP difference means fewer exhausted finishes. Each comparison uses the same opponents and seeds on both sides. The table uses simultaneous 95% intervals across its three groups and three outcomes. These groups can differ in other ways, including strategy and team strength. The comparison cannot isolate the effect of adding one debuffer.

The [precision test](advisor-pairing.csv) fixed four finalists for eight runners from each of CM16–23 and compared ordinary and shared draws over 2,048 matched fields per method. It used 1,048,576 simulated starts. Within each runner, we averaged the sample variance of differences in win indicators over all six pairs. Shared draws reduced this variance by 37.39% for personal wins [34.47, 40.42], 41.98% for team wins [38.75, 45.30] and 41.46% for exhaustion [36.71, 46.17]. The intervals are 95% bootstrap ranges from resampling runners within each event. No average shift in any of those three rates was resolved.

The [selection test](advisor-pairing-ranking.csv) repeated the final panels of all 384 archived 40,000-race searches with the four original contenders, team draws and seeds held fixed. The first runner of each event also reproduced all original win counts with ordinary draws. The new panel covered 5,690,376 finalist starts. We selected a winner by each objective, breaking ties by lower SP and then the original order. We scored both picks on the same [independent 8,192-race rematches](advisor-transfer-ranking.csv).

| Objective on fixed finalists | Pick changed | Ordinary wins | Shared draws | Change in percentage points, 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Runner | 169 of 384 | 24.582% | 24.610% | +0.028 [−0.025, +0.082] |
| Team | 201 of 384 | 41.615% | 41.674% | +0.060 [+0.004, +0.115] |

The team column ranks the same four contenders by team wins. Both intervals are pointwise and conditional on these events. The main reason to share draws is greater precision. The personal gain is uncertain and even the team gain is small. The historical replay scripts pin the original final-round protocol for existing records.

Run `python -B scripts/validate-advisor-pairing.py` to audit the saved precision results. Add `--selection` to audit the selection test. To regenerate either report, add `--root <sealed archive> --withheld <CM16 and CM17 directory> --bundle <worker bundle> --output <new CSV>` with the pinned course catalog, NumPy and the compact worker.

### Comparing upgrades

A higher tier can replace an otherwise identical lower tier. For a CM comparison, assign both versions the same random activation window and Wit draw if they share a shop group, check the same conditions in the same order and cannot appear together in any of the compared builds. Each equipped version keeps its own effects, duration and targets. Conditional alternatives, missing catalog entries and conflicting schedules keep separate draws. This does not force either version to activate.

The [upgrade test](advisor-tier-pairing.csv) compared four legal upgrades on each of 128 runners from CM16–23. It covered 84 distinct upgrades across 512 comparisons and 2,097,152 starts. For each comparison we verified the effective loadout differed only by those two tiers. A purchase which automatically became a different evolution at checkout was ineligible. Both methods used 1,024 matched races per tier and identical opponent draws. The reference method already shared all unchanged skills.

Sharing eligible tier draws reduced the variance of the paired personal win difference by 25.19% [22.77, 27.62] and team wins by 25.35% [23.07, 27.70]. The corresponding changes in the mean upgrade estimates were −0.007 percentage points [−0.122, 0.115] and +0.032 points [−0.090, 0.158]. These are 95% bootstrap ranges from resampling runners within each event. The precision gain applies to the tested tier comparisons. It does not measure search quality or establish how often a different list wins.

Run `python -B scripts/validate-advisor-tiers.py` to audit this archive. To regenerate it, supply the same `--root`, `--withheld`, `--bundle` and `--output` arguments as for the precision test with a worker that supports tier draws.

### Searching for multi-skill swaps

A good skill can be a poor purchase at its price. Conversely, replacing a gold with its white tier can finance a better combination. In a large CM ace shop the search now tries to pay for one or two additions or upgrades with as many as three cuts or downgrades. It considers several estimates of value and more than one starting list. A sufficiently complete My Build can provide one starting list. No particular skill or runner gets special treatment. Shortlists, including their cost and eligibility, still pass through checkout and race as complete purchases.

For the accelerated event search at 40,000 races or more, the comparison can reinvest up to 4,300 starts that would have gone to an unshown list with no discretionary spending. The search can race up to 13 extra proposals. Unused starts go to the surviving lists. Screening and the final comparison stay separate. Shops with more than 160 choices or very large starting lists skip this extra proposal step. The search remains approximate. The benchmark measures the combined effect of the new proposals and the change in how races are allocated.

Both tests below used CM16–23. Each search spent 40,000 races, ranked four finalists and selected the list with the most wins for each objective, breaking ties by lower cost and then by label. All selected lists faced 4,096 new, matched races per runner with ordinary skill draws. The runner column uses the personal-win pick and the team column uses the team-win pick. Differences are in percentage points. Brackets are pointwise 95% ranges from 20,000 bootstrap samples of runners within events. They describe those event populations and the simulator. They do not account for selection among research ideas or predict success on a future event.

| Panel and method | Mean lists raced | Mean races per finalist | Personal wins | Team wins |
| --- | ---: | ---: | ---: | ---: |
| [Standard](advisor-exchanges.csv), paired tiers | 97.53 | 3,705 | 24.659% | 41.702% |
| Standard, paired tiers and swaps | 110.49 | 3,743 | 24.781% | 41.798% |
| Change | | | +0.122 [0.038, 0.206] | +0.096 [0.008, 0.184] |
| [Varied shops](advisor-exchanges-hints.csv), paired tiers | 97.56 | 3,368 | 33.833% | 49.493% |
| Varied shops, paired tiers and swaps | 109.36 | 3,400 | 34.029% | 49.567% |
| Change | | | +0.196 [0.072, 0.323] | +0.074 [−0.046, 0.196] |

* The 384 standard cases reuse the transfer benchmark inventories, both teammates and the cost to repurchase the runner’s skills at hint level zero. Against the earlier method that shared draws for unchanged skills only, the combined improvement was +0.145 [0.046, 0.245] personal and +0.137 [0.039, 0.239] team. The extra swaps improved mean personal wins in all eight events relative to paired tiers alone. Individual runners can still lose. In 132 of 384 comparisons the personal pick won more often, in 159 it tied and in 93 it won less often.
* The 192 additional cases skip the first 248 eligible teams in each event and reject shared runners. Set two lower tiers as learned, sample hint levels from zero to five and recompute the exact remaining cost of the source purchases. Half have Fast Learner. Half each have a manual build, a lock or an exclusion, in overlapping groups. Rotate zero, one and two fixed teammates equally. This sample contains 119 Pace Chasers. The mean improvement in personal wins was positive in seven events. The team result remains uncertain.
* Across the two panels, picking by team wins instead of personal wins changed mean team wins by +0.008 and −0.016 points respectively. Neither difference was resolved. Even a better search can have a noisy final order. Where it matters, rematch specific finalists under the intended team setup.

Run `python -B scripts/validate-advisor-exchanges.py` and repeat with `--panel discounts` to audit the archives. Supply the same `--root`, `--withheld` and `--bundle` inputs as the tier test and pass `--archive docs/advisor-exchanges.csv` or its hints counterpart to compare a fresh replay against the archived selections and outcomes. Use `--cases 1601 1801 2301` for a spot check.

### Checking a close result

Rematch compares two saved finalists on 20,000 new fields each. Both sides face the same teams, gates and race conditions. This sample stays separate from the original ranking. The win counts tell you whether the runner took wins from opponents or teammates. A gain at a teammate’s expense increases personal wins without improving team wins. The 95% ranges cover the two win measures together. The HP check and the two other race conditions have separate error budgets. "Rushed" counts a race once, regardless of duration. "Full spurt" means there was enough stamina for maximum speed at the first spurt decision. It can still be followed by exhaustion. A missing measurement is never reported as zero.

Activation percentages count races in which the skill triggered at least once, including losses. A shared skill can become easier or harder to activate after a swap. For example, preventing Rushed can satisfy the precondition of a later acceleration skill. For shared skills at the same level, Rematch counts fields where just one copy activated. It reports the differences whose paired 95% intervals exclude zero after adjusting for every shared skill, including those that never activated. The note under the name describes a condition common to all its activation paths. These shifts cannot establish how many wins a trigger produced. There is no extra simulation or per-race storage for this check.

**Where wins changed** groups personal wins gained and lost by the place the other build finished in the corresponding race. For example, a second-place gain means the selected build won on a field where the reference finished second. Both versions ran separately.

**Results by lineup** uses entry information. Count rival debuffers as zero, one or two or more. Count other runners with the same base strategy as zero or at least one, including teammates. Runaway counts as Front Runner here. A debuffer can also have the same strategy. The three views adjust for up to nine, six and eighteen comparisons respectively within each view. Missing metadata suppresses the affected tables. Different lineups can also differ in strength, so the splits alone cannot identify the effect of adding a particular runner.

**Same speed boost** compares direct straight or corner velocity upgrades under the selected distance and strategy. It checks the original tier, race effects, activation rules, popularity bonuses and relevant evolution requirements. The cheaper list is a suggestion for My Build. It does not inherit the original win rate. Spending the savings can change activation order, linked skills and results.

## Updating the model

Follow the [per-CM retraining guide](advisor-retraining.md) and record each update in the [model ledger](advisor-training.json).

The offline trees guide larger ace searches for Runner and Team wins. At search time they take the current course, runner, purchases, allies and a profile of up to 384 opposing trios. The search gathers new evidence on that event and tests finalists there. Each new event can run with the existing trees. Solo time trials fit skill effects to simulated finish times during each search. Historical traffic advice is separate.

Keep a new event untouched until the existing version has been scored. Compare both early predictions and final build performance on the same shops and matched opponents. Investigate changed skill or race mechanics first. If performance deteriorates or new courses broaden coverage, refit offline and require fresh whole-event checks before shipping new weights. A better prediction score alone does not establish a better recommendation.

## What would change the conclusion?

Keep the next event completely out of development, freeze the purchase model and quotas first, and run both optimizers on identical new shops. Score all lists with the same teammates in both simulators. Track a runner’s personal wins, the team’s wins, and which runner replaced which winner. A ranking can appear to improve because a teammate wins less often. Transfer claims should survive different strategies, events and race engines. A larger race budget reduces simulator noise and cannot repair missing or incorrect mechanics.
