# Umalytics

A replay and telemetry viewer.

[Download the Windows app](https://github.com/exKitsune/Umalytics/releases/latest)

## First-time setup

1. Download **Umalytics.exe** from the [latest release](https://github.com/exKitsune/Umalytics/releases/latest), then open it.
2. Open **Settings → Collection & Certificate → Install certificate**. Approve the Windows prompt once.
3. Under **Steam setup**, click **Copy launch option**.
4. In Steam, right-click the game → **Properties → General → Launch Options**. Paste the copied line.
5. Launch the game from Steam. Look for **Game connected** in Umalytics, then play or open a replay. Captured races appear in the sidebar.

App files are saved in `%LOCALAPPDATA%\Umalytics`. Keep that folder private: it holds your races and capture certificate key.

Closing the window keeps collection running in the tray. Use **Exit** in the tray menu to stop it.

## Import existing races

Already have JSON files from horseACT or another collector? Click **Import race
JSON** or drop them onto the app. Importing files does not need certificate or
Steam setup.

## Updates and reference data

The app checks GitHub once an hour. Choose **Update** in the sidebar or
**Settings → Updates** to install the latest app and data. The updater reuses
matching parts of your current installation when available and can download
up to four parts at once. The progress bar tracks the bytes to download.
If the connection drops, choose **Resume update** to continue the same
version, even after restarting Umalytics.

Update requests share normal connection information, such as your IP address,
with GitHub. Your races and logs stay on your computer.

Names, skills, outfits and course information come from the game's installed
master database (MDB) where available. We open it read-only and use its public
reference tables, not account or save databases. Course shapes and elevation
come from bundled game assets.

Missing data uses bundled or cached references, including JP skill definitions
and translations. Some references originally came from GameTora, but the app
does not download catalogs from GameTora in the background. Reference updates
come from this repository. Analysis still works without an installed MDB.

## Grandmasters and the Career advisor

Enable **Career** under **Settings → Collection & Certificate** for future races.
Use **Settings → Storage & cache → Scan for archived races** for older starts.
The scan checks exact replay matches and previews missing races. Recovery adds
new files and preserves existing captures. Select a race split to seek the replay.

**Advisor → Custom** lets you enter a runner or import English screenshots with
local OCR. When you pick an outfit, the shop starts with its Potential 5
skills. You can change Potential and add or edit hints. The simulator equips
the highest natural tier in each family. You can replace any of these skills.
Imported runners keep their own inventories.

Include skill selection screenshots to capture offers, hints and
remaining SP. Scroll between screenshots and keep the Skill Points bar visible
in at least one. Review stats, outfit, strategy, learned skills and Fast Learner.
A shop alone updates your draft. A profile alone starts at zero SP. Gold skills
and their prerequisites have separate hint controls. **Test runner** races the learned build as entered. **Rebuild with
refunded SP** converts paid skills into offers and adds their estimated cost
at the entered discounts. Check any career milestones needed to evolve them.
Drafts last for this app session and stay separate from career captures.

**Advisor → Career** opens once when a Grandmasters or auto-career final shop arrives.
This happens automatically while collection is enabled. No debug setting is needed.
Pausing collection also pauses new career captures and automatic opening.
The shop requires matching final race history. If reopening the game sends
only the skill screen, the Advisor can use the same career’s earlier race
results, including those captured by an older version. It checks the career
ID, start time, outfit and turn. Reloading the same shop or switching tabs
keeps untested skill edits in this window. Restarting Umalytics restores the
last compared selection when it matches. A simulator or dataset change can
require a fresh run before scores are shown.

The shop includes stats, aptitudes, available points, Fast Learner, hints
and outfit skills unlocked by awakening.
The last reconciled checkout is available after completion. In **My Build**,
evolutions sit above gold with their requirements always visible. A count
like **1 → 2 / 2** includes the effect of buying that tier. Gray evolutions
are unavailable until the requirements and SP budget are met. Pick an
evolution directly to buy the chain once, or click gold to downgrade for
free. Choosing gold also keeps that form in future searches until you
select the evolution. Each build is checked against the captured rank,
race history and counters. Previously tested
builds keep their original forms and scores. The controls remain available
at zero SP. Changes in Advisor never make purchases in the game.

**Compare forms** races the current build. It holds the rest of the
inventory fixed and tests
gold and evolved forms on identical draws. Choose up to 16,384 pairs or one
pass through all eligible teams. Each metric has a paired 95% range. Usage
counts cover the same outfit across the loaded dataset before rival filters.

Choose an event and strategy for Champions Meeting. It defaults to **Runner
wins**. Team Trials uses a distance category and strategy to maximize runner
points. Custom race estimates competition from the course, conditions, field
size and strategies you choose. League of Heroes is disabled for now.
For model maintenance, see [Retraining Advisor after a Champions Meeting](docs/advisor-retraining.md).

Advisor matches opponents to the selected event. Where an event has no
&#72;akuraku snapshot, the source is marked as a stand-in. Course matching
prefers the same layout, then surface, distance category and distance.
**Filters** narrows rival ranks and strategies. CM uses Great mood. Team Trials
draws a random mood per runner. Builds in a comparison share opponents, course
conditions, gates, mood and seed. **Compare My Build** has its own race count.

In CM, both teammates are optional.
Open slots draw from a single event team each race. Competing builds share
the same lineup. Team win rate includes wins by those rotating teammates.
Choose a veteran or guest to hold a slot fixed, or use × to release it.
The veteran picker opens newest first and checks the local roster whenever
you open it. Open Veterans in the game with collection enabled to refresh it.
Borrowed legacies are excluded. Team Trials still autofills by course fit.
Random draws search all loaded teams locally. Combine minima for individual
and team win rate, races and the five stats with required skill IDs. All
selected skills must be present. Rates describe the original event lineup.
Older snapshots without win records support stat and skill filters only.
Guests keep their original race grades. A Debuffer retains the underlying
racing style for the simulation. A guest missing from a new dataset is redrawn
by role where possible. Their original teams are excluded from the opponents.

Use **Edit runner** for what-if stats, aptitudes, SP or Fast Learner.
The skill shop shows the highest tier first. Choosing an upgrade highlights
its prerequisites below it. Only the selected tier’s total counts toward SP.
Select **Downgrade** to refund the difference. Learned skills stay locked.
**Reset all skills to optional** removes locks and exclusions while preserving
your picks. **Clear optional skills** removes only unlocked purchases.
The SP bar counts affordable purchases and upgrades and shows how many fit
this race. Click the count to see them, with compatible skills first.
Grayed-out prices show the SP shortfall. **Details** shows condition code,
effects and duration. **Compare My Build** runs your current selection
alongside available recommendations on the same race draws.

Hints come from the captured shop and are read-only. The lock cycles through
**Optional**, **Locked** and **Excluded**. A lock reserves SP and requires
that tier in every proposal. Select a build for its full shopping list and
evolutions. **Use list** copies those purchases into your local selection.

**Thorough** is the default and runs 40,000 races. **Quick** targets five
seconds using the speed of recent searches on this device. **Custom** accepts
whole race counts starting at 2,000, including values like 200,003.
The total covers skill comparisons, competing builds and final validation.
Expand the results to see how those races were spent. **Opponent insights**
shows how many distinct teams the search and each finalist faced. Hover over
elapsed time for the GPU, CPU and reference counts. See the
[benchmarks and statistical design](docs/advisor-performance.md).

Skill impact averages changes in points or win rate across different builds.
The optimizer removes a purchase, then replays the race against the same
rivals. It preserves the initial rolls when the rest of the inventory stays
the same and recalculates affected skill tiers and evolutions. Hover over a
score to see its uncertainty and how many builds contributed. An ≈ marks a
range that includes zero or fewer than 30 matched races.

**Test skills in this build** measures the contribution of each purchase in the
selected build. Choose the total number of additional races. The complete
build and every version missing one purchase share a fresh set of opponents
and conditions. The freed SP stays unspent. Removing a trigger can affect
other skills, so the estimates can overlap. **Across builds** restores the
search estimates. **This build only** returns to the saved test. The skill shop always keeps the original search scores.

A grouped knapsack search and randomized purchases seed a tournament.
Accelerated CM win searches at 20,000 races and above also test recovery
packages and use early results to propose one- and two-skill exchanges.
Finalists race against a separate set of opponent teams. Preliminary lists
may change. **Unique active** shows how often the runner's native unique fired.

**My Build** stays beside the recommendations. Editing purchases or forms
shows **Not yet tested** until an exact match has results. **Compare My Build**
reruns your plan and saved finalists together on fresh draws. The default
is 4,096 races per build. Choose up to 8,192 or **All eligible teams** for
one pass through the field. An odd CM field needs one repeat. Larger fixed
counts reshuffle teams within each half and use fresh seeds.
The comparison preserves the original list numbers and search skill estimates.
The matchup table reports full-race outcomes when a given rival trio appears.
Two different rival trios can count in one CM race. Identical trios count once.

CM scores team or individual wins.

Team Trials estimates runner points from skill activations, starts, positioning
and rush penalties. It assumes one award per learned skill per race. Ordinary
skills earn 500, gold and evolved skills 1,200, and native uniques an award by
level. Points per SP deducts replaced tiers. Strong Start earns 1,000 when
delay is under 0.020 seconds. Leading the base running style at entry to
mid-race or late-race earns 1,000 each. Runaway counts as Front. Rushing
costs 500 plus 100 per elapsed second. The ace estimate adds 10% to positive
awards only. The estimate excludes placement, time, margin, team, rating,
support and other bonuses.

The five categories use the 83 Team Race layouts in the Global master. The model
weights layouts equally within a category and the five season entries equally.
Spring and Sakura together account for 40%. Weather and going use the joint
seasonal rates in the master. The solver enumerates fixed eligibility and
simulates conditional triggers, including applicable Wit checks. Team Trials uses local veterans and fills remaining
positions with Career NPCs. Simulation
results depend on the lineup and may differ from live matchmaking.

For CM win rates, **Optimize** checks the selected &#72;akuraku dataset
automatically. On the first run, a popup shows progress and estimated time remaining.
A full CM23 download on the test machine took about 3½ minutes. Hide the
popup to keep the download running in Advisor, or cancel to stop before
the search. Optimization starts as soon as the teams are ready.

The desktop client reuses each dataset for 24 hours. The next optimization
checks the manifest. It downloads teams again if the snapshot changed, the
cache is incomplete, or an engine update added support for skills that kept
teams out of the saved dataset. Opening Advisor and switching events read local
data only. Choose **Use saved teams** to skip a check for the current
dataset, or use the same action during a download to start with the saved copy.
**Filters → Check for updates** checks even within 24 hours and after an event ends.
Repeated checks share a manifest for one minute. **Download now** loads teams
before choosing guest aces or comparing builds. &#72;akuraku receives ordinary network information
such as your IP address. Local builds stay on your computer.

Team Trials and Custom race run offline without loading CM opponents.
Switching back to CM reuses the last validated snapshot when the file contents,
event, layout and simulator catalog still match.

**Custom race** works offline. **Expected field size** counts everyone,
including your runner and any teammates. Choose 2–18 runners, then pick a
strategy mix or set the runners you know. **Auto** uses the local outfit
catalog to estimate the remaining strategies. **Field strength** adjusts
estimated opportunities for conditional skills when the other runners have
different stats, skills and evolutions. Use **Typical** if unsure.
If a CM has no matching data,
**Use this course in Custom race** carries over the track and conditions.

GlobalSim times your runner on the chosen course. Advisor estimates which
skills can activate in company, including rank requirements, passes, blocking
and linked activations. **Balanced** weighs the whole build. **Consistent**
gives more weight to avoiding exhaustion and slow finishes. **High roll**
favors the fastest tenth of runs. The results distinguish measured solo
times from estimated chances of activating in the pack. Neither is a win rate.

**Stamina pressure** defaults to Auto. Use a known number of rival debuffers
to adjust the value of recovery and compare exhaustion estimates in traffic.
With Auto, the range on each build spans the displayed debuffer counts.
**HP drain** tests a fixed loss of up to 30% of max HP at halfway. A typical
white stamina debuff drains 1% and a gold one 3%. Timing and strength vary
by skill. Each finalist also runs without the hit on the same seeds.
Open **Why this skill?** to check what changed when it was removed.
Test up to six purchases together to see when skills help each other
activate or overlap. Compare a swap on the same draws. The field estimate
can favor a different purchase from the one with the fastest solo time.

[Custom race methods, checks and retraining](docs/advisor-solo.md)
covers the data behind these estimates and the limits of the model.

In a close CM comparison, **Rematch** runs 20,000 fresh races per build.
Each race uses the same teammates and opponents for both builds. Switch
between the original and new results without changing the ranking.
[How to read the comparison](docs/advisor-transfer.md#precision-of-a-close-comparison)

The [100-ace comparison](docs/advisor-cross-engine.md) runs the same purchases
through GlobalSim and uma.moe Team Compare. For close **Runner wins** results,
**Faster finish** opens a finalist that placed better and finished sooner on
average. Build 1 keeps the highest measured win rate. The [30-ace rematch](docs/advisor-rematch.md)
covers search changes and the [first comparison](docs/advisor-ace-benchmark.md)
also covers solo time trials, recovery and traffic.

For an offline import, choose **Import JSON** under **Filters**.
Use a JSON object with the matching event manifest entry as `snapshot` and six public
team responses as `pages`. Include each page's zero-based `offset`. Use 100
teams per page, unique players and descending lower-bound rank. Each of the
six equal rank bands must contain one whole page. Only import pages from
the same snapshot. Imported rankings are user supplied. Advisor keeps using an import offline until you choose **Use &#72;akuraku** in Filters.

Only snapshots larger than 40,000 teams use a capped sample. Those
downloads use rank bands and a random rotation to give each rank an equal
chance. The opponent panel shows the sample and total sizes.
Teams can repeat with new seeds within a panel. Gates, seed and mood
are shared across each set of checkouts. Popularity is recalculated per field.
The results measure changes against this sample. They cannot predict live
matchmaking or qualification chances. Trying multiple plans can change which
one looks best. Confirm a promising plan with a fresh sample.

After a game update, run `python scripts/refresh-grandmasters.py --check`
to compare the installed master with the bundled references. It reports added,
changed and removed IDs without rewriting the bundle. A nonzero exit means
the tables differ or the installed master could not be read.

## How capture works

The Steam launch option starts the game with a local proxy. It applies to the
game and its child processes; it does not change your Windows system proxy or
route your browser through Umalytics.

The proxy inspects HTTPS connections only when the TLS hostname exactly matches
the game API. Other hostnames, or connections without a hostname, pass through
encrypted. The proxy still verifies the real game server's certificate before
connecting upstream.

The collector can see API traffic, including traffic unrelated to races.
Normal collection checks the port, hostname, request method and route before
decoding race, roster or career data. Other routes stream through. Recognized authentication and session fields are
removed when the capture is saved, but race and runner data can still identify you.
Race JSON export uses that saved capture, not our analysis model or the full API
response. Trainer names and IDs are anonymized by default. Turn this off in
Settings → Storage to export the saved capture unchanged.

Capture, analysis and simulation run on your computer. **Umalytics does not
automatically upload races, API archives or logs.** Exporting or sharing files is
your choice. The game still connects to its servers, and app updates still use
GitHub, so the app is not completely disconnected from the internet.

### Restoring deleted races

Use **Undo** just after removing a race, or open **Races → Recycle Bin**,
find the race by track, date, category or tag, and choose **Restore**.
Auto-delete defaults to **Never**. Choose **After 30 days** in the bin or
under **Settings → Storage & cache** to permanently delete races after
30 days in the bin. This includes existing entries. If the app is closed
when a race expires, cleanup runs the next time you open it.
The desktop bin is stored locally. The web viewer keeps a separate bin in
each browser profile, so clearing site data also clears that bin.

### What is saved

Files live under `%LOCALAPPDATA%\Umalytics`.

| Files | What they contain |
| --- | --- |
| Saved races and runner data | Replay information used by the viewer and simulator. |
| `recycle-bin/` | Removed races, including their original replay data. Clear them with **Empty Recycle Bin** or **Delete all saved data**. |
| `cache/final-shop.json` | The latest final-turn career only, including the runner, SP, offers, hints, evolution counters and final checkout. |
| `veterans/latest.json` | Latest complete local roster, including career and legacy details, favorite markers and memos. New records omit trainer account IDs. |
| `cache/responses/` and `cache/api-trace.jsonl` | Older versions may have retained full responses with personal data. Scan for missing races before clearing captures. This removes the latest shop and archived responses. Route logs, saved races and veterans are separate. |
| `cache/pisces.json`, `cache/advisor-cm*.json` and `cache/last-comparison.json` | Public opponent race inputs and the latest local comparison. Clearing captures leaves these files in place. |
| `logs/` | Routine diagnostics, such as startup, shutdown, errors and build information. These logs exclude HTTP bodies, game launch arguments and free-form error messages. |
| `development-captures/` | Raw game API requests and responses, including headers, bodies, tokens and personal data. Created only when you enable raw debug capture. |

Keep this folder private. Removing known secret fields does not make every saved
file anonymous or safe to share.

### Raw debug capture

**Raw debug capture is off by default.** It is separate from routine diagnostics
and the decoded API archives above.

In **Settings → Diagnostics**, turning it on opens a warning. You must accept
three acknowledgements, type `CAPTURE SECRETS`, and wait five seconds. **Enable**
keeps it on until you turn it off, including across restarts. **Enable for 30
minutes** stops after 30 minutes or a service restart. The switch turns red and
the app shows a warning while it is on.

These files can contain account secrets. Do not publish them or share them
without removing secrets first. Body and storage limits apply, so raw capture
is not guaranteed to preserve every byte.

**Delete all logs and debug captures** turns raw capture off and deletes those
files after confirmation. It keeps races, normal decoded API archives and
analysis data. Use **Delete all saved data** to remove those too. Routine logs
may appear again while the app is running.

## Why a certificate is needed

HTTPS normally prevents a proxy from reading traffic. To collect replays,
Umalytics presents its own certificate for the game API, which you explicitly
allow Windows to trust.

Setup creates two separate key pairs: one for a certificate authority (CA), and
one for the proxy's server certificate. The CA signs that one server certificate,
then its signing key is discarded. **The app never saves the CA private key to a
file.** Only the separate server key is kept, encrypted for your Windows account.

**Copying the public certificate does not let someone forge certificates.**
An attacker needs a private key. Even if they decrypt the saved server key, it
is not the CA signing key and cannot issue valid certificates for other sites
under normal certificate validation. Ignoring the CA's hostname constraints
alone does not give an attacker the missing signing key.

The saved server key could still let an attacker impersonate the game API if
they also redirect a connection through their server. That could expose game
tokens or let them change API responses.

**Unexpected certificate trust prompt? Choose No.** Only approve after you click
**Install certificate** in Umalytics Settings. Do not approve an unexpected
prompt just because it says Umalytics. Opening or updating the app never
silently installs new trust.

### Protections and their limits

Windows trusts the public CA certificate under **Current User → Trusted Root
Certification Authorities**. This trust applies to your Windows user, not just
the game. We reduce its scope and protect the keys in several ways:

- **The CA is restricted to one hostname.** Its critical Name Constraints permit
  only the exact game API hostname, exclude subdomains and IP addresses, and its
  extended key usage permits only TLS server authentication.
- **The server certificate cannot act as a CA.** It has one exact DNS SAN,
  `CA=false`, no certificate-signing permission, and TLS-server-only usage. The
  proxy serves this fixed certificate instead of creating certificates on demand.
- **The saved key is protected at rest.** Windows DPAPI encrypts it for your user.
  The capture folder's access rules allow your user and SYSTEM.
- **The services listen only on your computer.** The proxy and app API bind to
  `127.0.0.1`, not a LAN interface. The app API checks Host and Origin and requires
  a CSRF token for changes, helping prevent websites from controlling it.

These protections have limits. Some applications do not enforce constraints on
trusted roots. If an attacker stole the CA signing key while setup held it in
memory, those applications could accept forged certificates for other sites,
provided they also trust our root and the attacker can redirect their traffic.
Current Chrome and Edge document enforcement; other clients and older versions
can differ. See the [Chrome](https://chromium.googlesource.com/chromium/src/+/refs/heads/main/components/policy/resources/templates/policy_definitions/Miscellaneous/EnforceLocalAnchorConstraintsEnabled.yaml)
and [Edge](https://learn.microsoft.com/en-us/deployedge/microsoft-edge-policies/EnforceLocalAnchorConstraintsEnabled)
documentation.

DPAPI and file permissions do not protect the key from malware already running
as your user, an administrator or SYSTEM. Such malware may read captures,
decrypt the server key, change the app or add its own trusted certificates.
Discarding the CA key also does not guarantee that no copy could remain in
memory, paging or a crash dump.

The proxy, local API, file parsers and updater add software that could contain
bugs. These measures reduce specific risks; they do not make a compromised PC
safe or replace an independent security audit. A certificate alone grants no
administrator rights and does not decrypt arbitrary past HTTPS connections.

## Stop capture or uninstall

Pausing race collection stops normal saving, but it does not remove certificate
trust or stop API TLS inspection.

1. Close the game. In **Settings → Collection & Certificate**, choose **Remove
   certificate** and approve Windows removal. This stops collection and deletes
   the local capture certificates and key. Capture stays disabled until you
   create and explicitly trust a new certificate.
2. Clear the game's Steam Launch Options.
3. Optionally choose **Settings → About & uninstall → Delete all saved data**.
   It asks for confirmation and removes races, saved builds, settings, caches,
   logs and the capture identity. Downloaded runtime and active browser-profile
   files remain. Files exported elsewhere are untouched.
4. Exit Umalytics from its tray menu. To uninstall, delete `Umalytics.exe`.

Removing trust does not need the CA private key. It prevents new connections
from trusting certificates issued under that root for this Windows user. Any
other user or device where you installed it needs its own removal.

If you suspect a compromise, clean the PC and revoke exposed account sessions
or credentials from a trusted device. Removing a certificate cannot undo stolen
data, and deleting files is not guaranteed forensic erasure. Do not restore an
old capture identity from backup.

## Verify the implementation

The source is available for inspection:

- [Certificate creation and key protection](desktop/capture_identity.py),
  [Windows trust operations](desktop/certificate_trust.py), and
  [fixed-certificate TLS integration](desktop/capture_store.py).
- [API hostname and export checks](scripts/proxy/observer.py) and
  [local control API](desktop/service.py).
- [Routine diagnostics](desktop/diagnostics.py),
  [raw capture](scripts/proxy/development_capture.py), and
  [debug controls and deletion](desktop/debug_capture.py).

Use `certmgr.msc` to compare the trusted root's fingerprint with Settings, and
`certutil -dump` to inspect the public certificates. In `capture/`, the server
key is `umalytics-api-key.dpapi`; the identity record is `identity-v3.json`.
There should be no CA private-key files named `umalytics-ca.pem` or
`umalytics-ca.p12`. Inspect folder permissions through Windows Security properties.
The default API/proxy listeners are ports 4317 and 4327; check them with
`Get-NetTCPConnection -State Listen -LocalPort 4317,4327`.

Our [Windows constraint tests](tests/root-constraints-workflow.py) reject
out-of-scope certificates, including ones signed with a simulated stolen CA key.
[Identity tests](tests/capture-identity-workflow.py) check key separation,
permissions and restart behavior. [HTTPS capture tests](tests/capture-inspection-workflow.py)
check verified connections and replay export against a local test server.
They do not install roots in Windows or prove that every application enforces
the same rules. The constrained-CA build still needs a live-game capture check.
See [capture security details](docs/capture-key-security.md) for the full test
setup and file layout.

## Release checks

Run `npm run checks:install` once to prepare the pinned runtimes and enable
automatic checks for pushes to `master`. See [release checks](docs/release-checks.md)
for setup, local verification and testing a packaged simulator.

## License and source

Umalytics original software is licensed under [AGPL-3.0-only](LICENSE),
without warranty. You may redistribute and modify it under those terms.
Third-party material retains its own licenses; see [NOTICE](NOTICE).

Each desktop release includes **Umalytics-source.zip**, containing the matching
application, modified GlobalSim, worker, dependency sources, and build instructions.
Download it beside the executable for the same version. See
[source and licensing](docs/licensing.md) for rebuilding and release checks.

## Notices

Third-party code, data and artwork retain their copyrights and licenses. See the [code notice](src/data/THIRD_PARTY_LICENSE.txt), [data notice](public/data/NOTICE.txt), [portrait notice](public/portraits/NOTICE.txt) and [icon notice](public/icons/NOTICE.txt).
