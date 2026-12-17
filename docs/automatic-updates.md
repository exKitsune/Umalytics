# Signed Windows desktop releases

One workflow, `.github/workflows/release.yml`, runs on each push to `master` and
publishes Windows releases. Keeping this workflow file preserves
its increasing release run number. Node.js 22.20.0, Python 3.15.2 and Rust 1.90.0
are pinned; Rust builds use `Cargo.lock` with `--locked`.

The frontend build runs alongside fast source/compatibility checks. After the
fast checks pass, the functional workflows and Windows build run independently.
Functional workflows use bounded concurrency of two. Set
`UMALYTICS_TEST_CONCURRENCY=1` for serial debugging, or up to four for an explicit
local benchmark. Windows uses the exact frontend bundle from this run.

| Job | Prerequisites and result |
| --- | --- |
| Frontend | Type-checks and builds the SPA and analysis workers |
| Fast checks | Audits source/reference inputs and simulator compatibility |
| Functional workflows | Starts after fast checks; runs application workflows |
| Windows | Starts after frontend and fast checks; builds and tests the EXE |
| Publish | Requires functional workflows and Windows; signs the tested EXE |

Packaged collector and engine checks run together. The native UI/lifecycle smoke
runs afterward so its browser startup does not compete with those processes.
It opens a normal application window on the GitHub runner and verifies the app
shell, Settings control, and readable desktop preferences. A fresh profile
must leave the legacy migration flag unset and create no legacy race database.
Separate browser cases cover stalled legacy detection, failed imports, safe
retries, and importing real legacy races/preferences. Later cases still verify
background/tray launches and Steam-owned shutdown.

The native test enables an ephemeral loopback debugger only in its disposable
WebView profile. The application does not enable remote debugging. Failures save
startup state, JavaScript errors, native event names, and a screenshot alongside
the other check results. Only synthetic test data is used.

The last complete baseline pipeline, which published `v0.2.5`, took about 14
minutes: validation took 368 seconds, the desktop build 320 seconds, native
helper checks 44 seconds and packaged/native smoke tests 51 seconds. These are
measurements of the previous pipeline, not a promised duration for every run.
The consolidated pipeline removes repeated validation and web builds and lets
validation overlap the Windows build.
The caption workflow's unchanged functional checks now complete in 2.59 seconds
instead of 63.21 seconds after correcting its test clock boundary. A warm native
relink measured 36.31 seconds with thin LTO and 16 codegen units, versus 98.09
seconds previously; the EXE grew by 1.02%. The same six expensive Node workflows
took 76.720 seconds serially and 47.119 seconds with two workers, a 38.6% reduction.
All 30 system workflows then passed in 89.155 seconds locally. Hosted full-pipeline
timing is measured after deployment rather than inferred by adding these separate
benchmarks from different machines.

The first consolidated hosted run published `v0.2.6` in about 8.5 minutes.
A Windows-only rerun restored all three dependency caches and completed in
263 seconds, including every Windows check. Its desktop build took 113 seconds,
native helper checks 36 seconds and parallel smoke tests 37 seconds. These
measurements precede the additional frozen restart regression below.

## Build caches and artifacts

Linux jobs reuse npm downloads keyed by Node version and `package-lock.json`.
Windows reuses its Python environment keyed by OS, architecture, exact Python
version and build requirements; pip downloads are restored only when that
environment is missing. Cargo source caches include both lockfiles. Compiled
desktop and helper targets additionally include their Cargo manifests and Rust
version, so dependency and release-profile changes select a different cache.
Each commit and rerun saves a fresh target cache and can restore the newest
compatible one.

Cache keys are computed before version stamping and reused unchanged on save.
Explicit cache saves run even after a later build or test failure, provided the
dependency setup succeeded. The final EXE and helper test executable are excluded
from target caches; current source is rebuilt and all tests run every time.
No test result, signing secret or installation data is cached. The workflow
accepts only trusted `master` pushes or manual runs; it does not create caches or
sign artifacts from pull requests.

The shared web artifact contains the SPA and only the package metadata and
license files required for offline frontend notices. Its reference manifest is
checked byte-for-byte against the source both before upload and after the Windows
build. The tested EXE travels as a separate uncompressed artifact to the Linux
signing job. Artifacts are scoped to the exact workflow run and retained for one
day. The private signing secret is exposed only to the final signing step after
all required validation succeeds. Pages and release publication each check that
the commit is still the newest `master`.

The local source version is `0.3.0`. The release workflow uses the version
from `package.json` when it exceeds the latest published version. Subsequent
commits increment the latest patch number. Rerunning a published commit keeps
its version. The workflow run number remains the independent build ID.

The workflow resolves the release version once and stamps it into the JavaScript
package and lock, Cargo package and lock, Tauri configuration and bundled
`desktop/build-info.json` in the runner checkout. Signing and publication use
that same version.
`scripts/build-desktop.ps1` writes the single distributable to
`.cache/dist/Umalytics.exe`; this build directory contains no installation data.
Copy the EXE into a writable installation folder. App files use
`%LOCALAPPDATA%\Umalytics`; an adjacent legacy `Umalytics-data` directory is
migrated after a verified copy. Updates and rollback accept only that per-user
directory or the legacy path during migration. The EXE can be on another drive:
an atomic replacement uses a temporary swap file beside it and keeps recovery
files in AppData. The temporary file is removed after the swap.

The draft release includes `Umalytics.exe`, `Umalytics-source.zip`,
`release-manifest.json`, `release-manifest.sig` and `Umalytics.blocks`.
The workflow checks that its commit is
still the current `master` before creating the draft and again before publishing
it as latest. A build superseded during upload remains a draft. Published version
assets are never replaced by a rerun. The workflow uses its temporary GitHub
token with `contents: write`; it needs no personal token or SSH key.
Rerunning a published version for the same commit succeeds without signing or
replacing its assets. A tag pointing to another commit is rejected.

## Configure the signing secret

Set the repository Actions secret `UMALYTICS_UPDATE_SIGNING_KEY` to the Base64
encoding of the raw 32-byte Ed25519 private key corresponding to the committed
`desktop/update-public-key.txt`. Keep a private backup outside the source tree.
The public file contains exactly 32 bytes encoded as 64 lowercase hexadecimal
characters and is safe to publish. The signing command rejects a missing or
mismatched private key and never writes or prints the secret.

This signature authenticates the updater's release assets. Windows Authenticode
signing and SmartScreen reputation are separate; the generated EXE may still
show a Windows reputation prompt.

## Release manifest

The detached signature is the Base64 encoding of a 64-byte Ed25519 signature
over the **original raw bytes** of `release-manifest.json`, including its final
newline. Never parse and reserialize the file before verifying it.

Schema version 1 contains exactly these fields:

| Field | Value |
| --- | --- |
| `schemaVersion` | `1` |
| `version` | Stable `major.minor.patch` version, e.g. `0.3.0` |
| `buildNumber` | Positive monotonically increasing workflow run number |
| `commit` | Full 40-character lowercase Git commit hash |
| `filename` | `Umalytics.exe` |
| `bytes` | Executable byte length, at most 512 MiB |
| `sha256` | Executable SHA-256 in lowercase hexadecimal |
| `dataSha256` | SHA-256 of bundled `public/data/update-manifest.json` |
| `releaseUrl` | Official repository release tag URL for this version |

The 0.2.104 updater accepts 0.3.0. Older clients that only recognize
`0.2.<buildNumber>` can download the new executable directly from the official
release. The first upgrade to 0.3.0 uses the previous full downloader.

The collector and native updater compare all three numeric version components
in order. For example, `0.3.0` follows `0.2.101` and `0.10.0` follows `0.9.9`.
A higher build number alone cannot trigger an update. Each component must be a
canonical unsigned 32-bit decimal number. The signed tag URL must match the version.

The client requests metadata from the official repository's
`releases/latest/download/` endpoint. It uses conditional requests after a
verified check and derives the executable URL from the verified version:
`https://github.com/exKitsune/Umalytics/releases/download/vVERSION/Umalytics.exe`.
It never follows a manifest-supplied executable URL. HTTPS redirects are bounded
and restricted to the official repository and GitHub's release asset hosts.
Metadata, executable size, socket waits and total download duration are bounded.

## Delta downloads and resume

On install, the updater looks for `Umalytics.blocks` next to the versioned
executable. Earlier clients continue to use the same signed v1 manifest and
full executable. Checking for an update only requests the manifest and signature.

The release signer generates one block map for the target executable. Its
Ed25519 signature covers a versioned binary prefix, the raw target SHA-256
and an ordered sequence of little-endian 32-bit lengths and raw SHA-256
digests. The signature occupies the final 64 bytes. The client checks the
signature, target identity, block sizes and full coverage before use.
Content-defined boundaries allow matching bytes to move between builds.
The updater keeps up to 24 large matching runs to bound the number of
requests. The source executable stays read-only. Clients with an older
installation can skip versions without downloading intermediate patches.

Full and delta downloads use the same scheduler. When at least 4 MiB remains
to download, up to four workers request missing ranges concurrently. Smaller
transfers run sequentially. Each worker reuses its HTTPS connection when the
host allows it. The workers share the validated redirect in memory only for
the current update. The updater checks the destination and exact response
range before accepting any bytes.

Segments start at up to 4 MiB. The scheduler targets half a second of data at
the median recent rate per connection, with limits of 1 and 12 MiB. Gaps and
final segments can be smaller. Only the coordinator writes the staging file,
in order. At most four segments wait in memory. If the app exits, a retry
can re-fetch segments that finished ahead of the saved prefix.

After 0.7 seconds, a worker can switch to a new connection when a recent
transfer was at least four times faster and the remaining data justifies
the extra handshake. It retains the bytes already received. The limit is
one switch per segment and four per update. A stalled parallel request
gets a shorter initial socket timeout and the normal timeout on retry.

The sidebar and Settings report progress against the network portion, a
recent speed in Mbps and an estimated transfer time. Reused blocks and
previously downloaded bytes do not contribute to speed. If the map is
unavailable or invalid, the client requests the entire executable. If a
server ignores ranges, its full response starts at byte zero. A malformed
range triggers a clean full request.

The updater retries transient errors up to twice per segment and eight times
per update. The staging directory retains one sequential prefix in
`Umalytics.exe.partial` and the signed
target digest in `download.sha256`. **Resume update** rechecks the release
and continues from the saved length if the target still matches. A different
target starts fresh. The full staged size and SHA-256 must always match the
signed manifest. A mismatch after reuse or resume triggers one clean download.
The native helper independently verifies the result before replacement.

## Installation behavior

The background service checks at startup, every hour, and on the next wake if a
check became overdue during system sleep. Checking does not download an EXE and
never installs it. When a newer version is available, Settings and the sidebar
show an update button. The app and its bundled reference data install together.
Collector changes wait for the game to close. App-only updates can keep the
existing collector running.

The AppData `cache/update/` folder holds downloads and recovery files. The current
EXE is copied there as `helper.exe`, with a transaction containing the exact
installation paths, expected current EXE hash and a one-use random restart token.
The helper independently checks the signature, executable and paths, then calls
the protected local restart API. That handshake expires after 60 seconds. A failed
download or helper preparation leaves the running app and user data in place.
The service continues watching the helper until shutdown. A helper crash or
authenticated abort restores an error status and allows a retry.

The native helper handles shutdown, replacement, new-version health checks and
temporary rollback. A successful update retains one active runtime and reference
dataset; settings, races, capture credentials, exports and the WebView profile
remain installation data. The helper removes temporary recovery copies after
the replacement has passed health verification.

On Windows, shutdown waits on the old desktop process, not just its executable
file. A running executable can still pass a file-sharing check. The replacement
must confirm that its window and tray were created and stay alive alongside a
healthy collector before the helper commits the update. A collector running
without its desktop is a failed restart and triggers rollback. Planned service
disconnects display restart progress instead of a connection error.

## Verification

Run the service and release packaging integration flow with the build Python:

```powershell
.cache/proxy-venv/Scripts/python.exe tests/updater/test_transfer.py
.cache/proxy-venv/Scripts/python.exe tests/updater/test_parallel.py
.cache/proxy-venv/Scripts/python.exe tests/updater/test_release_flow.py
```

The test uses the real loopback service and authenticated API routes, a local
HTTP server with an ephemeral fixture signing key, and a harmless native-helper
stand-in process. It checks invalid signatures, unsupported URL fields, invalid
redirects, wrong hashes, interrupted downloads, conditional checks, startup and
overdue checks, game deferral, failed helper preparation, the validated restart
handshake, helper crashes and aborts after acknowledgement, release version
stamping, manifest signing, and user-data preservation.
It never changes certificate trust or starts the game.

`tests/frozen-handoff-workflow.py` builds a small console-only frozen process
and calls the production update handoff through a native helper. It waits for
the original Python extraction directory to disappear before restarting the
same executable path. It reproduces the old missing-DLL failure without a
dialog, then verifies a fresh extraction and working HTTP service with the fix.
The app, update helper and rollback helper request a fresh PyInstaller runtime
at each independent launch; ordinary collector workers can still share their
living parent's runtime. Native helper workflows also check replacement and
rollback launches with stale inherited runtime state.

## Check a release locally

Run `npm run check:release` before publishing. It uses the same source checks as
Actions: frontend build, public-file audit, system workflows, compatibility
checks, and the Windows service/capture workflows when running on Windows.
Use `-- --python <executable>` if the build dependencies are in a virtualenv.
Each group stops on the first failure and names the failed command.

`npm test` alone is not the release gate. Run the full command above, including
compatibility and Windows checks, against the exact changes being published.
Per-command outcomes and timings are saved in `.cache/release-checks/`.

Actions runs source and compatibility checks first, without installing npm
dependencies. Windows packaging and the functional workflows start only after
those checks pass. The frontend builds in parallel. Linux build and test jobs use Ubuntu 24.04
instead of following changes to `ubuntu-latest`. Failed validation jobs upload
their check results for seven days; test failures are not retried or ignored.
The HTTPS inspection and service-lifetime workflows each run once, as explicit
checks rather than hidden children of the portable-storage workflow.

A frontend build alone does not test HTTP routes, Windows permissions, updater
process lifetimes, or simulator compatibility. Packaged and native smoke tests
still run against the release executable in Actions before publication.
