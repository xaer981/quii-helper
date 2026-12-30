# Changelog

All notable changes will be documented in this file.

## 1.4.0 - 2026-12-30

Measure a short LAN preview from Python, or monitor a running RTSP stream
without opening another connection to the camera.

### Stream Diagnostics

- [`Camera.probe(seconds=10)`](docs/api.md#lan-stream-probe) opens one LAN
  preview and closes it before returning a typed `CameraProbeResult`. Compare
  resolution, frame rates, audio format and gaps without saving media.
- [`session.stats`](docs/api.md#live-session-statistics) adds `source` for
  current input measurements and `lifetime` for frame and reconnect totals
  across the run. Use the age of the last video frame to spot a stall
  even when audio keeps arriving.

### Connection Handling

- A timed-out LAN keepalive write now closes the failed connection instead
  of being treated as an idle read. The CLI reports `transport_error` in
  JSON rather than a partial success, even if video arrived earlier.
- A successful LAN recovery is counted before `wait_ready()` returns,
  even if the session closes immediately afterwards.
- The [release gate](RELEASE_CHECKLIST.md#unified-release-gate) now tests
  a complete synthetic LAN session with concurrent viewers, stalls,
  reconnects and shutdown. See the [device reports](COMPATIBILITY.md)
  for the separate Tantos checks and community results for Vimar and VIDOS.

### Upgrading From 1.3.0

No migration is required. Existing RTSP counters, CLI probe JSON schema and
exit codes are unchanged. Keep your saved credentials and settings. LAN
reconnection remains opt-in.

## 1.3.0 - 2026-12-29

Send speech from a server, browser or text-to-speech application while
watching the same LAN preview. No second preview, local microphone or
optional audio dependencies are required.

### Application Talk During RTSP (Experimental)

- Call `session.wait_ready()`, then use
  [`session.start_talk_sender()`](docs/audio.md#send-pcm-during-rtsp-experimental)
  as a context manager. Pass signed 16-bit little-endian PCM (8 kHz mono)
  to `CameraTalkSender.send_pcm()` in batches of 1-25 complete 40 ms blocks.
- The sender opens a separate G.711 talk connection without waiting for
  incoming audio. Starting talk can interrupt a call. Closing the sender
  leaves video running. Only one talk mode can use the preview at a time.
- Preview loss stops the sender. Even if RTSP reconnects, start a new
  sender explicitly. Interrupted speech is never replayed automatically.
  See the [Tantos playback check](COMPATIBILITY.md#tantos-pcm-during-video-only-rtsp).

### Upgrading From 1.2.0

No migration is required. Existing `Camera.talk()` and `session.start_talk()`
work as before. RTSP alone never starts talk or activates a microphone.

## 1.2.0 - 2026-12-29

Measure what the camera sends over LAN and correct squeezed JPEGs without
changing the RTSP stream or MP4 recordings.

### LAN Stream Diagnostics

- Run [`quii-helper probe`](docs/setup.md#lan-stream-probe) with your saved
  credentials to open one short LAN preview. Check resolution, H.264 pixel
  and display aspect ratios, audio format and gaps. `doctor` stays offline.
- Compare full-window FPS with the rate between the first and last frames.
  Add `--json` for a redacted report. Check `audio.format_changed` even if
  each audio frame uses a supported format.

### Media Compatibility

- Pass [`square_pixels=True`](docs/api.md#jpeg-proportions) to `snapshot()`
  or `snapshot_bytes()` on the camera or active session. JPEGs use the
  declared H.264 pixel aspect ratio when available, never a guessed ratio.
- Preserve the first H.264 unit when a frame mixes three- and four-byte
  Annex B prefixes. This prevents snapshot timeouts caused by a missing SPS.
- Accept a zero channel count as mono for incoming 8000 Hz G.711 A-law and
  mu-law audio in RTSP, MP4, archive downloads, listening and talk.
  [Audio frames](docs/audio.md#incoming-channel-count) expose the effective
  count separately from the original header.

### Upgrading From 1.1.0

Keep your existing settings, saved credentials and archive lists. JPEGs keep
their original dimensions by default. RTSP audio remains opt-in.

## 1.1.0 - 2026-12-21

Keep watching RTSP while taking JPEG snapshots and recording MP4 clips. All
three use one camera connection, even when a snapshot overlaps a recording.

### Live Capture

- Wait for a playable preview with `session.wait_ready()`. A timeout leaves
  the session open.
- [Capture a JPEG](docs/api.md#snapshots-during-rtsp) to a file with
  `session.snapshot()` or in memory with `session.snapshot_bytes()`.
  Without an RTSP session, `camera.snapshot_bytes()` opens its own preview.
- [Record MP4](docs/api.md#recording-during-rtsp) with `session.save_video(15)`.
  For up to 10 seconds of pre-event footage, start the preview with
  `buffer_seconds=10` and pass `prebuffer_seconds=10` when saving. The clip
  starts at the first available keyframe in the requested window.
  See the [LAN example](examples/lan_rtsp_clip.py) and
  [Tantos validation](COMPATIBILITY.md#tantos-recording-during-rtsp).

### Device Errors

- Device results expose `success` and [`error_info`](docs/api.md#error-codes).
  For nonzero device codes, `DeviceErrorInfo` provides the original number,
  a command-specific name and a message.
- Archive CLI searches and the archive watcher now distinguish rejected
  queries from incomplete results. Neither returns a partial list as a success.

### Upgrading From 1.0.0

No configuration or saved-file migration is required. Existing integer `error`
codes and dataclass fields are unchanged. RTSP history and audio remain off
by default. Use `serve_rtsp(audio=True)` for sound in session clips.
Standalone `camera.save_video()` still includes supported audio automatically.
JPEG and MP4 rendering require FFmpeg; serving RTSP does not.

## 1.0.0 - 2026-12-17

The first stable release defines the [core API](docs/stability.md#what-applications-can-rely-on)
for `1.x`. It changes the compatibility policy, not how the library connects
to a device.

### Compatibility

- The core covers the documented Python API, CLI options and exit codes,
  configuration, and versioned credential and archive JSON. Breaking changes
  to the core require a major release. See the [change policy](docs/stability.md#change-policy)
  for deprecation and safety exceptions.
- RTSP and MP4 audio are core. Standalone audio sessions, two-way talk,
  cloud call history and the Python archive transfer API remain
  [experimental](docs/stability.md#experimental-interfaces).
- New offline checks compare Python signatures, defaults, model fields,
  exception bases, CLI options and saved files with the 0.10.0 release.

### Upgrade Notes

- No application code or configuration changes are required when upgrading
  from 0.10.0. Keep your saved credentials and archive lists. The upgrade
  does not require a new cloud login.
- If you use experimental interfaces, pin a tested version and review the
  [upgrade checklist](docs/stability.md#upgrade-checklist) before updating.

## 0.10.0 - 2026-12-16

Reuse saved LAN credentials consistently across Python and the CLI. This
release also protects existing raw recordings and tightens validation of
cloud connections and device replies.

### Added

- `CameraStreamCredentials.lan_config(config, auth_only=False)` builds a LAN
  copy of your settings without a network request. Set `auth_only=True` to
  use local CGI without passing a stream key.
- Separate guides for [app settings](docs/app-settings.md),
  [audio and conversation](docs/audio.md) and the [archive API](docs/archive-api.md).
  Existing reference links still lead to the relevant guides.

### Security

- Require final HTTPS endpoints for cloud HTTP calls and refuse redirects.
  Reject ambiguous login/session results and device tokens identifying a
  different device. Local CGI keeps its own HTTP/HTTPS selection.
- Honor the configured TLS policy in `quii_helper.main` and verify the
  cloud/P2P MQTT broker hostname by default.
- Mask credentials, service discovery parameters and MQTT user keys in
  diagnostics and model representations. Raw fields remain available to
  applications and must still be kept private.

### Fixed

- Ignore unrelated MQTT replies, conflicting session identifiers and short
  UDP probe packets during cloud/P2P setup. Respect the remaining timeout
  when waiting for MQTT messages and active handshake packets.
- Reject missing, malformed or ambiguous XML and JSON CGI status codes instead of
  treating them as successful device or archive reads.
- Preserve existing raw H.264 siblings when saving media. Resolve explicit
  capture paths from the working directory and reject incompatible suffixes
  or invalid archive page limits before device I/O.
- Reject mismatched `DEVICE_ID` and saved credentials in `doctor` and `rtsp`
  before starting a connection, consistent with the archive CLI and Python
  examples that load saved credentials.
- Pass the configured `CAMERA_CHANNEL` to the archive watcher example instead
  of always querying channel 1. The API default remains unchanged.

### Upgrade Notes

- No public API was removed. Existing credential files and archive list
  exports need no conversion. Check the device ID and LAN address before
  reusing a file. Upgrading alone does not require another cloud login.
- Use final HTTPS URLs without embedded credentials, query strings or
  fragments for `CLOUD_AUTH_URL` and `CLOUD_SERVICE_URL`. Disabling certificate
  verification does not enable HTTP or redirects.
- Check [capture paths](docs/api.md#paths-and-output) if your application
  supplies relative filenames. Use `.jpg` for snapshots and `.mp4` for video.
  Explicit output files can still be replaced.
- Review the [upgrade checklist](docs/stability.md#upgrade-checklist) before
  updating integrations that import internal modules.

## 0.9.0 - 2026-11-27

### Added

- Installed `quii-helper archive list` command for local CGI archive metadata
  listing and optional private JSON export, without cloud access, preview,
  downloads or device control. Accept device-local time bounds, configured or
  explicit channel and native archive filters; logical `all` combines video
  and picture searches. Require complete results, preserve native selectors,
  exclude raw responses/URLs/credentials, and never overwrite an output file.
  No stream key is needed; an existing key/auth JSON can be passed explicitly
  for its auth code. Extend offline and installed-package checks.
  Reject invalid Windows output filenames and parent folder names before
  loading settings or querying the camera.
- Installed `quii-helper archive download` command: select a record from a
  LAN archive search in the terminal, or use a saved list and row number in
  scripts. Both archive commands accept `--date` for a device-local day.
  Downloads save a JPEG or MP4 over LAN TCP using existing credentials and the
  default Python download protocol, with bounded transfer and atomic
  no-overwrite output. No repeated CGI query, cloud fallback or live preview.
- Optional `cli` extra for styled terminal tables and status messages. JSON
  and redirected output remain plain. Improve CLI help and show next steps
  after `doctor`, `bootstrap` and RTSP startup.

### Fixed

- Keep archive CGI search sessions and pages direct: ignore system proxies
  and refuse redirects without changing TLS verification. Report search,
  download and write errors separately, validate download credentials before
  searching, and preserve Unicode paths in terminal messages.
- Resolve the nested alarm-schedule model annotation on Python 3.10, without
  changing parsed data or protocol behavior.
- Make `Camera.list_record_files()` search whole calendar days and filter
  returned metadata to the requested inclusive device-local interval. This
  avoids empty Tantos results for upper bounds near midnight without changing
  caller intent or converting timezones. The same fix covers archive CLI and
  watcher queries. Retain overlapping videos, treat pictures as points, preserve
  native error/completion status and raw pages, and reject ambiguous record
  timestamps rather than silently discarding them. The low-level CGI helpers
  still send caller-supplied time bounds as-is. The page cap applies to the
  expanded whole-day window.
- Make the default `Camera.list_record_files(file_type="all")` combine explicit
  video and picture searches instead of a native `all` filter, which returned
  false-empty results on tested Tantos firmware. Share this policy with CLI and
  watcher, deduplicate in query order, and expose no partial aggregate on a
  failed/incomplete subquery. Preserve per-search statuses, session ids and pages
  in the new optional `searches` result field; explicit types keep a single
  native session. The page cap is per type, with no retry or silent fallback.

### Changed

- Discover public docstring contracts automatically from package exports,
  public methods/properties and returned sessions. Check model field and
  Camera argument descriptions plus fully resolved nested annotations.
- Document public model fields, native units/missing values and sensitive raw
  data. Type RTSP connectors and RTSP/H.264 statistics without changing their
  ordinary dictionary layout; add explicit constructor return annotations.
  Add offline consumer typing and statistics compatibility regressions.

## 0.8.0 - 2026-11-23

### Added

- Installed `quii-helper bootstrap` command for explicit cloud login/key
  acquisition and private JSON persistence, without preview or device calls.
  Refuse an existing destination before contacting cloud unless `--overwrite`
  is supplied; atomic publication also prevents a racing writer from being
  overwritten. Honor configured TLS, warn if verification is disabled, and
  report failures without printing credentials or raw exceptions.
  Reject `.env` output paths, including Windows filename/NTFS stream aliases,
  before loading settings or contacting cloud, even with `--overwrite`.
- Optional `CameraStreamCredentials.save(path, overwrite=False)` for atomic
  non-replacement saving. The existing default continues to replace files.

### Changed

- Extend Windows/Linux x86_64 CI to CPython 3.10-3.15 for source checks and
  isolated wheel/sdist installation and tests. Retain the Python 3.10 minimum,
  existing dependency pins and separate Python 3.11 ARM64 smoke check.

## 0.7.0 - 2026-11-12

### Added

- Opt-in LAN RTSP recovery via `serve_rtsp(reconnect=True)` or
  `quii-helper rtsp --reconnect`. Retry lost or stalled preview after startup
  without changing the RTSP URL or contacting the cloud. Off by default.
  After recovery, reopen the same URL if your player does not reconnect.
- Native Linux ARM64 wheel smoke check in CI: binary dependency installation,
  `pip check`, offline `doctor` and synthetic loopback RTSP.

## 0.6.0 - 2026-11-11

### Added

- Installed `quii-helper doctor` command for offline LAN configuration checks
  and optional FFmpeg/miniaudio availability. Failures identify the setting,
  its source and a fix without displaying values. Saved credentials are read
  only with `--credentials FILE`. No preview, cloud login or device connection
  is started.
- Installed `quii-helper rtsp` command for video-only LAN preview on loopback.
  It validates settings before connecting, reports startup failures by stage,
  and prints the URL after initial H.264 is available. It never uses cloud.

### Fixed

- Report RTSP video as ready only after an H.264 keyframe and parameter sets
  are available, rather than after parameter sets alone.
- Use an exclusive RTSP listener bind on Windows so a second server cannot
  silently start on an occupied port.

## 0.5.1 - 2026-11-10

### Fixed

- Serialize archive watcher bounds as native CGI `YYYY-MM-DDtHH:MM:SSz`,
  keeping the public device-local `YYYY-MM-DD HH:MM:SS` arguments and clock
  unchanged. On tested Tantos, the old space-separated wire values returned
  a successful empty result despite matching archived videos. Add regression
  checks against actual outgoing XML, including midnight and leap-day bounds.
- Make `watch_archive_events(file_type="all")` combine explicit video and
  picture searches, avoiding firmware-dependent native `all` filtering.
  Each poll performs two fresh searches; either failed or incomplete search
  stops observation without partial delivery. Keep one shared deduplication
  limit and preserve direct `list_record_files()` behavior.
- Correct the documented archive-download example to use native device-local
  time strings and reject failed or incomplete searches before downloading.
  Test the exact documentation block with empty, populated and failed results.

## 0.5.0 - 2026-11-10

### Added

- Explicit `Camera.get_cloud_call_events()` alias for cloud incoming-call
  history; preserve the signature and behavior of `get_call_events()`.
- Synchronous LAN-only `Camera.watch_archive_events()` and typed
  `CameraArchiveEvent` for new picture/video archive entries. Fresh search
  sessions, initial baseline, per-run deduplication, bounded memory/time and
  explicit failure on incomplete reads; no preview or cloud fallback.
- `python -m examples.watch_archive_events`, API/setup guidance and offline
  regression tests. Document recording-setting/storage dependencies and that
  `manual` is not a confirmed call: a manual monitor video can have the same
  type. Photo-on-call timing remains untested. Refs #17.

### Changed

- List cloud history and local archive observation as distinct read-only
  features, with direct navigation, a shared example index and minimal local
  CGI setup. Keep archive additions separate from confirmed incoming calls.
- Route first-time setup by operation before cloud/media configuration. Reuse
  the LAN RTSP credential JSON in the archive example, retry invalid clock
  input and handle Ctrl+C during both the prompt and polling. The library's
  local auth-code API and wire protocol are unchanged.
- Apply the Signal README layout with an original SVG banner, compact feature
  overview and collapsible full cloud bootstrap. Preserve LAN/cloud boundaries,
  compatibility limits, existing navigation anchors, Boosty and the cat GIF;
  validate HTML links and public image URLs alongside Markdown links.

## 0.4.1 - 2026-11-09

### Added

- Explicit `protocol="pipelined"` archive downloads with dynamic-password/OEM
  authentication and Open/Seek/Playback/`07` sent before reading. The default
  auth-code/wait-for-Open path is unchanged. Refs #20, #27.
- `python -m examples.watch_call_events`: explicitly opt into cloud history
  polling every five seconds for a three-minute window. Initialize a baseline
  on the first successful page, print unseen record ids once per run, retain
  that baseline after connection errors and support Ctrl+C. Offline tests cover
  timing, duplicates, empty pages, failures and interruption. Only the first
  15 history rows are checked; this is not a live subscription or a door trigger.

### Fixed

- Read archive selectors from nested `address` metadata when flat values are
  missing, preserving zero and zero-padded `idx`. Refs #20, #25.

### Documentation

- Add community compatibility reports for Intelbras Allo wT7 `IDS9478AW`
  (Home Assistant integration) and `IDS94B1W` (public-API pipelined JPEG download
  verified on `main` on 2026-11-02). Distinguish model IDs, tested builds,
  integration-only workarounds and features from unmodified Camera API support.
- Align README, setup/API guides, protocol notes, archive docstrings, Allo Plus
  package keywords, and the device-report form with that evidence. Record the
  unresolved Vimar audio limitation without claiming a hardware resolution limit.
- Add cloud-history setup and example commands to README, setup/API guides,
  navigation and `.env.example`. Separate cloud history credentials/assets
  from LAN media keys, clarify TLS policy and distinguish historical live
  validation from offline watcher tests. Existing `get_call_events()` and the
  one-page example are unchanged.
- Document the pipelined archive variant as available since 0.4.1 and remove
  temporary instructions to install unreleased archive fixes from `main`.

## 0.4.0 - 2026-10-29

### Added

- Experimental LAN-only `Camera.download_record(entry) -> bytes` for archived
  pictures (original JPEG) and H.264 video (MP4, with optional G.711 converted
  to AAC). Uses a saved stream key/auth pair, without cloud requests or live
  preview. Bounded transfers validate framing and authenticated EOF; video
  export requires FFmpeg and cleans private temporary files. Native layouts
  were compared with both vHome and vEye Pro through GhidraMCP. Refs #20.
- Archive metadata preserves native picture `idx` and reported FPS, with
  explicit parsing of nested `record/datalist/data` and `record/page`.
- Experimental LAN-only `Camera.talk()` and context-managed `CameraTalkSession`:
  send caller-supplied PCM16 LE (8000 Hz mono) as paced G.711 A-law/mu-law and
  receive encoded CPacket audio through preview of the selected panel. Wait
  for the first preview audio frame, then transmit over generic talk selector
  65535. `talk(channel=...)` selects the preview panel, not the talk selector;
  zero is no longer a high-level generic-talk override. Half-duplex is the
  default; both modes continue draining preview audio.
- Native-checked talk setup/Open/C/D negotiation, compact/full outgoing
  packets, bounded buffers, validated ACKs/digests, cancellation and worker
  error propagation across both sockets/workers. No cloud fallback, microphone, speaker, automatic
  retransmission, RTSP backchannel or change to existing preview behavior.
- Explicit `examples.talk` WAV transmission and offline/loopback regressions.
  Compared with both vHome and vEye Pro native via GhidraMCP. A preceding
  Tantos/Pi probe confirmed audible tones with panel-2 preview and generic
  talk. Shared-preview speech and reply were later confirmed on Tantos panel 2
  with a file-backed audio adapter; Vimar talk remains untested.
- Explicit `Camera.converse()` PC microphone/headphones bridge and
  `examples.converse`, with optional `audio` extra (`miniaudio`), device
  selection, G.711 decoding, 200ms PCM buffers, cancellation/Ctrl+C cleanup
  and `AudioDeviceError`. No audio capture on import or ordinary preview;
  no recording, cloud fallback or acoustic echo cancellation. Offline/fake
  and virtual-device tests only; physical duplex quality remains unverified.
- LAN RTSP session `start_talk()` / `stop_talk()` with an active
  `CameraConversationSession` handle. Reuse the existing preview reader and
  completed audio frames; add only the generic talk connection. Talk stop,
  startup failure and local audio errors leave preview running, while parent
  close/failure shuts down both. Explicit PC audio only; ordinary RTSP opens
  no microphone or talk socket. The interactive example now starts preview
  first and toggles conversation on Enter. Native checked for both apps;
  physical Tantos/Pi speech/reply and stop-with-video coverage with a file-backed
  adapter on 2026-10-29. Both directions were intelligible to the owner; physical
  PC microphones/headphones and overlapping-speech quality remain unverified.

### Fixed

- Preserve native archive filename selectors independently of CGI media type,
  including nonzero-selector video files. Accept equal video timestamps
  without dropping frames or stretching the timeline; when FPS is absent,
  infer the final sample duration from positive observed intervals only.
- Prevent concurrent TCP session close from clearing an in-flight receive
  buffer and returning a truncated header or payload. Interrupted reads now
  fail with the existing connection error instead of leaking `IndexError`.

### Documentation

- Record two successful Tantos/Pi archive-video downloads and owner-confirmed
  image/sound playback on 2026-10-29. At release, archived JPEG downloads and
  Intelbras / Allo Plus compatibility were unverified; later results are
  recorded under 0.4.1 and in COMPATIBILITY.md.
- Record the Tantos shared-preview conversation acceptance test and separate
  it from physical PC audio-device and Vimar coverage. Talk and archive
  downloads remain experimental in this release.
- Add an optional Boosty support link and GitHub funding configuration.
- Document observed saved-key replacement: a key worked for about four days
  but failed by day six, while a freshly fetched key restored LAN media.
  No fixed TTL or automatic cloud renewal is implied.

## 0.3.0 - 2026-10-26

### Added

- Accept named quality profiles in `CAMERA_STREAM`: `high` / `main` / `1`
  resolves to stream 1 and `low` / `sub` / `2` to stream 2. Positive numeric
  ids and the legacy `QUII_STREAM` variable remain supported; the default
  stays stream 2. The standalone main no longer forces high quality, so
  channel/profile settings are honored consistently by the media examples.
- Experimental receive-only `Camera.listen_audio()` for saved-key LAN preview,
  returning encoded `CameraAudioFrame` payloads and per-frame codec, sample
  rate, channels and raw device-local timestamp metadata. It owns a closeable
  synchronous session, has no cloud fallback, and starts no microphone,
  speaker, talk session or file writer.
- Automatically retain supported G.711 A-law/mu-law (8000 Hz mono) in MP4
  recordings as AAC from the same preview connection. Align to the first
  retained video timestamp, trim/pad audio to the produced video duration,
  clean up temporary audio, and preserve video-only output when audio is
  absent or unsupported. RTSP audio remains an explicit opt-in.
- `examples.listen_audio` inspects ten frames without playback or commands.
  Tantos/Pi read-only reception verified 298 G.711 A-law frames at 8000 Hz mono
  in 15 seconds. Vimar audio remains unverified.
- Opt-in `Camera.serve_rtsp(audio=True)` shares one preview/CFrame producer for
  H.264 and G.711 audio, with independent per-track TCP/UDP transports and
  bounded shared viewer queues. Native device timestamps provide the A/V
  timeline; late A/V viewers wait for a keyframe and receive SPS/PPS in SDP.
  FFprobe/FFmpeg A/V decoding was checked on Tantos/Pi. RTSP remains video-only
  by default; the source `quii_helper.main` opts into audio. No talkback or
  guaranteed cross-player lip-sync is introduced.

### Fixed

- Warn about unsupported LAN live-play options instead of silently ignoring
  them or rejecting earlier callers. LAN uses `live_play_payload="path"`,
  `live_inner=False`, and `live_newcn=False`; cloud handling is unchanged.
  Remove the ineffective `live_newcn=True` override from the standalone main.
- Normalize RTSP paths, including root and trailing-slash paths, and return
  a `Content-Base` using the client's request authority so relative SDP track
  URLs resolve correctly for both local and remote viewers.
- Stop announcing speculative `RTP-Info` sequence/timestamp values in live
  PLAY responses: keyframe gating and concurrent publication do not guarantee
  that those values describe the first packet actually delivered.
- Encode the selected LAN TCP channel and zero-based stream in the binary
  live-play header, matching native `ParseURL`/`OnSendPlay`. Previously only
  the URL changed while the header always selected channel 1 / stream 1.
- Reject LAN selectors outside the header's 16-bit channel / 8-bit stream
  index range instead of silently truncating them.
- Interpret E3 CPacket audio fields as frequency/channel count instead of
  reporting them as video dimensions/FPS. Preserve video parsing behavior.

### Documentation And Validation

- Verify the MP4 writer from an isolated wheel installation on physical
  Raspberry Pi ARM64: both Tantos panels at high/low profiles, H.264/AAC
  decoding and matching track durations, plus warning-only legacy LAN flags.
- Extend the installed-wheel RTSP soak and CI to test video-only and combined
  A/V for two minutes each, checking separate track sequences/audio timestamps,
  slow-client eviction, bounded queues and worker cleanup.
- Add the first community-confirmed device beyond Tantos: Vimar K40955,
  firmware `V401R001B002`, with vEye Pro 1.9.4.0.2. The owner confirmed
  saved-key LAN RTSP in [issue #5](https://github.com/xaer981/quii-helper/issues/5#issuecomment-6397243080)
  on 2026-10-25; other features and strict cloud TLS remain unverified.
- Record a Tantos/Pi recheck using the original saved key after 55 h 13 m,
  without client-side cloud requests or renewal. A 10-second capture yielded
  141 H.264 frames decoded without FFmpeg errors. This is not a maximum-lifetime,
  reboot-persistence or camera-WAN-isolation guarantee.
- Align README, setup, API and protocol notes with these evidence boundaries.
  Include vHome and vEye Pro in package search keywords and the compatibility
  issue form.

## 0.2.0 - 2026-10-23

### Changed

- **Breaking:** `Camera` defaults to LAN-only playback. Supply the camera IP
  and a saved stream key/auth pair for snapshots, recording and RTSP. No cloud
  login, automatic key renewal or P2P fallback occurs in this mode.
- To retain the `0.1.x` cloud/P2P behavior, explicitly pass
  `connection_mode="cloud"` or set `CAMERA_CONNECTION_MODE=cloud`. Cloud
  metadata/history methods and key bootstrap also require this opt-in.
- Local CGI methods still work without a stream key. Door `password_mode="auto"`
  cannot look up an unknown capability through cloud in LAN mode; select cloud
  mode for that lookup or a verified explicit password mode.
- LAN recording uses the camera's FPS, without stretching sparse frames to the
  collection window. Recording payload is limited to 256 MiB with explicit
  failure; RTSP does not retain a recording buffer.

### Added

- Direct TCP media transport for the native-checked AES-256/SHA256 profile
  without separate media encryption. Preserve partial reads across timeouts,
  validate packet lengths/digests and reject unsupported profiles explicitly.
- `STREAM_KEY` and `CAMERA_STREAM_PORT` settings; LAN playback needs no cloud
  account or extracted APK assets when credentials are supplied.
- Explicit cloud-only `Camera.fetch_stream_credentials()` and public
  `CameraStreamCredentials.save()` / `load()`. Atomically persist only device id,
  stream key and matching auth code, never cloud passwords or sessions. Secret
  fields are hidden from representations and redacted from diagnostics.
- `examples.cloud_key_rtsp` for cloud fetch/save followed by LAN RTSP, and
  `examples.lan_rtsp` for later saved-file starts without cloud requests.
- Offline regressions for LAN policy, synthetic TCP media, credential storage,
  cancellation, failure propagation and documentation examples.

### Fixed

- Direct TCP play now uses native seconds timestamps and default play flags.
- LAN capture/RTSP suppresses frames before the first keyframe and releases
  startup/receive sockets on shutdown. Existing RBUDP behavior and runtime
  dependencies are unchanged.

### Documentation And Validation

- Simplify the PyPI quick start: obtain/save a key explicitly, then reuse it
  locally. Align setup, API, security and compatibility guides with that flow.
- Separate the complete first-run cloud configuration (all 10 mandatory
  settings) from saved-key LAN starts. Add offline checks for both documented
  configurations and make bootstrap an explicit, non-recurring application step.
- Physical Raspberry Pi checks on Tantos Marilyn Wi-Fi s verified saved-key
  capture/RTSP, cloud bootstrap/save/load, and independent LAN reconnect without
  client cloud requests. A cached key worked after more than two hours; saved
  media decoded without FFmpeg errors. The cloud probe used an explicitly
  authorized temporary TLS bypass; no settings were changed or door commands sent.
- Key lifetime, reboot/rotation persistence, camera-WAN isolation and Vimar
  compatibility remain unverified. This work relates to
  [issue #5](https://github.com/xaer981/quii-helper/issues/5) without
  claiming fully cloud-free key acquisition or support for that device.

## 0.1.1 - 2026-10-23

- Rework README and setup around PyPI installation and a first application;
  separate cloud/preview, LAN inspection, and explicit door-control inputs.
- Align the API reference with all current public Camera methods, arguments,
  result types, capture timing, and firmware/transport error semantics.
- Consolidate compatibility evidence, contributor/release instructions, and
  safety notes. Restore the README GIF through a verified historical URL.
- Add offline documentation regressions for API tables, snippet syntax,
  environment coverage, and repository links/anchors.
- Update Black to `26.10.1` consistently in development requirements and
  pre-commit for GHSA-cg8m-r9f2-5wm2. The affected bundled GitHub Action is not
  used by this repository; CI invokes the formatter CLI directly.
- Include the revised README in the PyPI package description and keep current
  installation instructions independent of a specific release number.
- Runtime behavior, public APIs, protocols, and runtime dependencies are
  unchanged from `0.1.0`.

## 0.1.0 - 2026-10-22

- Published the first final release as `0.1.0` on PyPI and `v0.1.0` on GitHub.
  The library runtime and public API are unchanged from `0.1.0rc6`.
- Validated entrance-bot commit `40680ee` with the published PyPI `0.1.0rc6`
  package in a fresh Windows Python 3.11 environment: dependencies are
  compatible and all 140 integration tests pass using synthetic settings,
  loopback-only networking and fake door openers. The consumer repository and
  deployed services are unchanged.
- Retained pre-release normalization coverage in final-release tag checks.
- Verified published wheel/sdist installation and unpinned pip resolution in
  clean Windows Python 3.11 environments, including dependency and library
  isolation smoke checks. This is offline validation, not a live-device retest.

## 0.1.0-rc.6 - 2026-10-22

- Normalize expected paths in installed-package smoke checks, so Windows
  short-path aliases do not cause false installation failures. Runtime path
  handling is unchanged; a noncanonical-working-directory regression covers it.
- Keep RTSP `wait()` responsive to `Ctrl+C` on Windows, with or without a
  timeout, so context-manager cleanup can run without losing a live producer.
- Accept short (1-31 byte) continuations of active QUII media before applying
  the new-header length check. Preserve independent-stream prefixes and chained
  remainders; verified against the native player through GhidraMCP.
- Finalize the same AES context used for encryption/decryption. Malformed full
  blocks now fail instead of silently truncating; valid partial command bodies
  and metadata remain buffered. Valid wire bytes and public APIs are unchanged.
- Add a unified, non-publishing release gate with frozen public-source/archive
  hashes, complete tests of isolated wheel/sdist installs, a 2-minute synthetic
  RTSP backpressure/lifecycle soak and an aggregate required CI result. Dirty
  or shortened local runs cannot be mistaken for release-candidate approval;
  live camera and consumer checks remain an explicit owner-run step.
- Preserve dotted output stems throughout capture/rendering, so numbered
  destinations such as `clip.1.mp4` and `clip.2.mp4` cannot collapse onto
  `clip.mp4`. Automatic name reservation uses the same literal-base rule.
- Bound upper QUII pending assembly across both collectors (32 stream keys /
  32 MiB) and reject invalid or over-20-MiB declared media bodies before body
  decoding. Decode errors fail clearly rather than retaining corrupt prefixes.
  Valid incomplete/chained packets still assemble normally.
- Propagate camera-originated KCP disconnect requests for connected lanes to
  capture/RTSP consumers. Unknown IDs and response flags remain ignored; a
  matched disconnect aborts the session without automatic reconnect. Parsing
  and request matching were checked against native through GhidraMCP.
- Separated RBUDP transport occupancy from incomplete KCP frames. Contiguous
  bytes are drained before ACK generation, so frames larger than 64 KiB no
  longer close the receive window while waiting for their own remaining bytes.
- Reject unknown/zero local connection IDs before allocating receive state,
  acknowledging or delivering data. Each registered lane owns one stream;
  changing the peer word cannot create extra buffers or reset its sequence.
- Dispatch complete KCP frames incrementally before validating the next header.
  Invalid headers/lengths now fail the receiver explicitly instead of silently
  discarding a valid prefix and continuing with already acknowledged bytes.
  The three receive-path fixes were checked against native code through GhidraMCP
  and offline regression tests; no new live camera check was performed.
- Removed unbounded retention of full wrapped-frame HEX strings for debugging.
  Disabled RBUDP diagnostics do no fingerprint/HEX work; enabled deduplication
  keeps only 128 recent SHA-256 fingerprints.
- Matched native 64 KiB RBUDP receive-window admission, including uint32
  wraparound. Reordering caches also have host-side packet/byte limits with
  explicit overflow errors. ACK layout and window formula are unchanged;
  occupancy now refers only to the drained transport buffer, not KCP data.
- Isolated ordinary cloud cookies per camera/credential-fetch flow, preserving
  login-to-token/device-list continuity without a process-global cookie jar.
  Alarm userauth and alarm-service cookies remain separate.
- Always release the tunnel socket even if legacy fragment emission or worker
  joining fails; failed emission no longer retains the partial-fragment map.
- Updated README/API RTSP examples to call `session.wait()` and stop with
  `Ctrl+C`, so producer errors are visible instead of hidden behind `input()`.
- Isolated RTSP client sending from the camera producer with bounded queues,
  per-access-unit deadlines and slow-client disconnection. Closing a client
  interrupts blocked sends and cannot resurrect UDP sockets during SETUP.
- Bounded pending RBUDP application payloads to 4096 packets / 32 MiB. Receiver
  failures and consumer overload now wake readers with `QuiiConnectionError`,
  allowing RTSP to stop its listener instead of hanging without media. Intentional
  closure/timeouts remain non-fatal; wire commands and ACKs are unchanged.
- Validate the verified vHome 2.2 arm64-v8a ELF/table profile before UST key
  derivation. Native table offsets/content were checked through Ghidra; wrong
  ABI/build or truncated assets now fail clearly instead of deriving bad keys.
- Documented installed-wheel setup separately from source-only examples,
  updated Windows/Linux CI coverage, and added FFmpeg prerequisites plus an
  actionable missing-executable error for JPEG/MP4 rendering.
- Fixed premature termination of chained QUII parsing, including remainders
  after fragmented media. Capture stop requests now apply after all complete
  packets in the received buffer are processed; short tails remain buffered.
  Verified against `CQUIIStreamBase::OnRecv` in the original native player.
- RTSP streaming no longer retains decoded payloads indefinitely. Recent frame
  metadata is bounded to 128 entries while lifetime counters remain accurate.
- Clean up UDP/tunnel resources after failed preview startup. RTSP shutdown
  cancels subsequent startup stages, retains a still-stopping worker, rejects
  overlapping restarts, and closes the listener after producer failure.
- RTSP now handles fragmented requests, request bodies and interleaved RTCP;
  rejects malformed/oversized headers, bodies and transport values; expires
  incomplete messages and caps concurrent clients at 32.
- **Default change:** RTSP binds to `127.0.0.1`, not every interface. LAN use
  requires an explicit host; the server still has no authentication or TLS.
- Standalone examples now honor configured TLS verification instead of silently
  disabling it. An installation requiring the vendor TLS workaround must
  explicitly opt out with `TLS_VERIFY=false`. The repository's editable
  `main.py` retains an explicit `tls_verify=False` for the owner's tested setup;
  the library and examples verify TLS by default.
- Retain and report raw H.264 when any requested render fails, validate finite
  capture durations, and reserve automatic output names atomically. Ignore
  virtual environments, private `.env.*` variants and build artifacts in Git.

- Published package version `0.1.0rc6` on PyPI with GitHub pre-release tag
  `v0.1.0-rc.6`. Replaced legacy license metadata with the SPDX `MIT`
  expression and an explicit license file, using setuptools 77.0.3 or newer.
- Expanded CI to Windows/Linux on Python 3.10/3.11. Build wheel from sdist,
  validate metadata and archive contents, then install both distributions in
  fresh Windows/Linux environments without camera or cloud access.
- Added manual, tag-only PyPI publishing after the same CI gates, using
  a protected `pypi` environment and Trusted Publishing instead of API tokens.
  GitHub environment protection and the PyPI publisher must be configured
  separately before the first upload.

- Completed source distributions with documentation, examples, tests, and the
  empty environment template while excluding private assets and runtime data.
  README documentation links are absolute so they also work on package indexes.
- Kept the optional unlock password empty in `.env.example` and clarified its
  inline comment to avoid a multiline secret-scanner false positive.
- Hid authentication material and raw runtime credentials from dataclass
  `repr` output without changing their fields or values. The call-history
  example's offline test now mocks settings/logging as well as the camera,
  so it cannot read the developer's local `.env`.
- Removed unused external `kcp` and direct `cffi` requirements. The internal
  RBUDP implementation is unchanged; cryptography owns its transitive native
  dependencies. This avoids an unnecessary source build on Linux ARM64.
- Library configuration migration: `Camera()` now reads process environment
  values only; use `Camera(config=load_config())` to opt into `.env`. A plain
  `AutonomousConfig` no longer reads environment values. Explicit file loading
  does not mutate `os.environ` or share cached settings between cameras.
- Added per-camera `assets_dir` and `auth_version`; TLS paths and UST table
  loading follow application configuration rather than the installed package.
  Output paths honor explicit destinations and default to the application's
  working-directory `data/`, rather than a package-installation directory.
- Importing the library no longer loads settings or replaces Loguru sinks.
  Library messages are disabled until explicitly enabled. The optional console
  helper preserves application sinks unless `replace_existing=True` is passed.
  Standalone entry points/examples explicitly opt into file loading and logging.
- Added offline regression tests for isolated configuration, runtime paths,
  installed-library import behavior, and an entrance-bot-style async unlock
  adapter. No live commands are sent by these checks.
- Added a separate tokenless alarm `client-login` before journal queries to
  address native `ALARM_RESULT_SESSION_ERROR` (`1012`). It uses a stable reader
  identity and isolated cookies, without push credentials, notification changes,
  existing-client logout, or retries. The login may create a server-side client
  record/session. The user confirmed successful history reads on the tested
  installation; this is not a push subscription or a guarantee for other
  accounts/firmware.
- Corrected the cloud journal URL to use the discovered address + `UserAlarm`,
  without adding the separate discovery `uri`, matching the original client.
- Aligned cloud XML HTTP transport with OkHttp: advertise only gzip and decode
  compressed responses before XML parsing. Invalid responses now report HTTP
  metadata without dumping private bodies; decoded debug XML redacts alarm
  sessions and media-resource URLs.
- Improved call-history discovery errors to report response/service status
  codes without exposing private service URLs.
- Fixed call-history discovery rejecting `query_result=1` despite a successful
  envelope and a returned service address. The original Java client checks
  service type and address availability; per-service and envelope results must
  not be interpreted as the same error code.
- Added experimental read-only `Camera.get_call_events()` cloud journal access,
  typed call/page models, native event-19 filtering, pagination, and time bounds.
  No push registration, read acknowledgements, media sessions, or door commands
  are issued. After the initial discovery/login fixes, the user confirmed
  history records and observed a new call during the entrance-bot polling
  check. Android-independent delivery and a bounded arrival latency are not
  established by those checks.
- Added `python -m examples.call_events`, protocol parity tests, and documentation
  distinguishing journal history from a live call subscription.
- The library is installed as a local wheel in entrance-bot on a physical
  Raspberry Pi ARM64. Its isolated integration suite passed 140 tests on
  2026-10-21, including the local door adapter and HTTP handlers with fake
  openers. These tests do not verify live preview/media capture on ARM64 or
  send a real door command.

## 0.1.0-rc.5 - 2026-10-16

- Restored RTSP serving in `python -m quii_helper.main`. Moved the real
  door-opening check to the explicit `python -m examples.open_door` example.
- Added regression checks for RTSP context cleanup, absence of door commands
  from the normal entry point, and explicit execution of the door example.
- Updated README and API documentation with the separate entry points.

## 0.1.0-rc.4 - 2026-10-16

- Added explicit LAN `Camera.open_door()` control, `UNLOCK_PASSWORD`
  configuration, typed acknowledgements, and native unlock error descriptions.
  Commands are never retried or redirected automatically.
- Select the unlock body password format from native capability 24, with
  explicit `plain`/`sha256` modes when discovery is unavailable. Unknown
  capabilities never trigger an opening command in automatic mode.
- User-confirmed physical door opening in `auto` mode on Tantos Marilyn Wi-Fi s
  (2026-10-16), with capability 24 enabled and device result `error=0`.
- Updated the manual `quii_helper.main` check to print capability 24 and send
  one real door-opening command in `auto` mode.
- Corrected public API examples and aligned package metadata with the release.
- Included the dependency-group update merged after `v0.1.0-rc.3`.
- Included Dependabot PR #2 (`cryptography==50.0.0`) and raised the package's
  minimum version to `50.0.0` so both installation paths avoid older affected
  versions. The upstream update drops wheels for 32-bit Windows and Intel macOS.

## Earlier Pre-Releases

- Narrowed the root package API to stable user-facing entrypoints.
- Added typed capture and packet summary models.
- Split RTSP server internals into smaller modules.
- Added explicit environment settings loading.
- Added explicit TLS verification configuration and debug-log redaction.
- Added initial packaging and quality-tooling configuration.
- Added pre-release CI smoke checks and RTSP usage documentation.
- Added Gitleaks configuration and CI secret scanning.
- Pinned development tool versions used by CI.
- Added compatibility notes, runnable examples, and GitHub issue/PR templates.
- Expanded `.env` extraction documentation and added cloud discovery helper.
