# Camera API Reference

[Documentation](README.md) | [Setup](setup.md) | [Compatibility](../COMPATIBILITY.md)

`Camera` is the public entry point. The API is synchronous; importing the
package or constructing a camera does not connect to a device.
Import from `quii_helper`. The [core API](stability.md#what-applications-can-rely-on)
includes the methods below except those marked
[experimental](stability.md#experimental-interfaces).

**Jump to:** [Configure a camera](#library-configuration) |
[Load a saved key](#stream-key-bootstrap-and-persistence) |
[Probe](#lan-stream-probe) |
[RTSP](#rtsp-streaming) | [Live statistics](#live-session-statistics) |
[Audio and talk](audio.md) |
[Archive](archive-api.md) | [All topics](#contents)

## Connection Modes

`connection_mode="lan"` is the default, including when cloud credentials
are present in the environment. It never fetches or renews credentials and has
no cloud/P2P/relay fallback. Cloud metadata/history methods reject this mode
before I/O. Local CGI methods remain available without a stream key; door
`password_mode="auto"` cannot perform a cloud capability lookup in this mode.

LAN `probe()`, `capture()`, `snapshot()`, `snapshot_bytes()`, `save_video()`, `record()`, `serve_rtsp()` and
`listen_audio()` use the direct TCP session and shared CFrame components.
Experimental `talk()` opens a separate active LAN TCP talk connection; it is
never started by preview, recording or RTSP. Experimental `converse()` adds
explicit local microphone/headphones I/O on top of `talk()`.
Invalid LAN settings
fail before connecting (and before RTSP binds a listener). Invalid keys,
unsupported profiles and connection failures never trigger a cloud fallback.
Select `connection_mode="cloud"` explicitly for the cloud/P2P pipeline.

LAN TCP requires an explicit IP, port (default `34567`), `auth_code` and a
saved `stream_key` containing exactly 32 UTF-8 bytes. The key is not hex/base64
decoded, silently padded, fetched through CGI, or loaded implicitly from a file.
AUTH_CODE may be raw or already encoded according to the native client rule.
No cloud account, device id, APK assets or TLS bypass is needed for TCP itself.
Initially only AES-256/SHA256 with media flag 15 equal to zero is supported.
Other profiles fail explicitly; maximum key lifetime and reboot persistence are unknown.

Use the separate [cloud bootstrap API](#stream-key-bootstrap-and-persistence)
to obtain/save the key explicitly, then create a LAN Camera with the loaded
key/auth pair. The LAN client itself never contacts cloud, discovers a saved
file, changes `.env`, or renews expired credentials.

## Contents

- [Constructor](#constructor) and [configuration](#library-configuration).
- [Result models](#result-models): missing values, native units and raw data.
- [Connection modes](#connection-modes), including direct LAN playback.
- [Stream-key bootstrap and persistence](#stream-key-bootstrap-and-persistence).
- [Measure a LAN stream](#lan-stream-probe) without playing or saving media.
- [Standalone capture](#capture-methods), [RTSP](#rtsp-streaming) and [logging](#logging).
- Capture from an active preview: [JPEG snapshots](#snapshots-during-rtsp) or [MP4 with optional history](#recording-during-rtsp).
- [Receive-only audio](audio.md#receive-only-audio-experimental); no talkback or playback.
- [LAN talk](audio.md#lan-talk-experimental); explicit active operation, not RTSP backchannel.
- [Computer conversation](audio.md#computer-conversation-experimental); microphone and headphones.
- [Cloud queries](#cloud-read-only-methods) and [call history](#incoming-call-history-experimental).
- [LAN discovery](#lan-discovery) and [local inspection](#local-device-read-only-methods).
- [Archive queries](archive-api.md#archive-queries), [local archive observations](archive-api.md#local-archive-observations), [door control](#door-control), and [errors](#error-codes).
- [Bundled examples](#application-entry-point).

## Result Models

Public dataclass models describe their fields in their `Attributes` docstrings,
available through IDE help or `help(type(result))`. Class/type hints are also
part of the installed package; no checkout is needed for completion.

For local CGI results, check [`result.success`](#error-codes) before interpreting
other fields. `None` usually means absent or unparseable data, not a
disabled feature. Empty strings/lists and parser fallback values likewise do
not prove support, absence, or a physical state after a failed query.

Identifiers retain native indexing. Configured resolution/FPS/quality are not
measurements of the received stream; encoder `quality` is not the live
`stream_quality="high"` / `"low"` selector. Where firmware units or numeric
scales are not established, models preserve the native value without guessing
a conversion. Archive timestamps remain device-local, and archive `file_size`
uses the native KiB interpretation, not an exact downloadable byte count.

`raw`, `content`, remote URLs, keys and device/account identifiers may contain
private data. Typed models do not automatically redact these fields: do not
log or publish them wholesale. Prefer explicitly selected normalized fields
and the existing CLI's whitelisted metadata export.

## Constructor

```python
from quii_helper import Camera, load_config

camera = Camera(config=load_config())
```

`config` is an optional `AutonomousConfig`. If omitted, `Camera()` reads
process environment defaults, **not `.env` files**. Every other constructor
argument is keyword-only. A non-`None` keyword overrides the base configuration
for this camera; the supplied configuration is copied.

### Account And Device

| Parameter | Meaning |
| --- | --- |
| `connection_mode` | `"lan"` by default; `"cloud"` is explicit opt-in to cloud/P2P operations. |
| `stream_port` | Native LAN TCP port; default `34567`, not the CGI HTTP port. |
| `stream_key` | Saved 32-byte UTF-8 LAN stream key; secret, hidden in config representations and diagnostics. |
| `device_id` | Device identifier; `DEVICE_ID` in environment-backed configuration. |
| `cloud_account`, `cloud_username` | Cloud login; `cloud_username` is an alias. |
| `cloud_password` | Cloud account password. |
| `device_host` | Explicit IP for LAN TCP; LAN host/IP for local CGI methods. Not discovered implicitly. |
| `auth_code` | LAN TCP/CGI authentication code, separate from the opening password. |
| `unlock_password` | Door-opening password used only by explicit `open_door()` calls. |
| `channel` | Video-panel channel; base default `1`. LAN accepts `1-65535`; the device determines which inputs actually exist. |
| `stream` | Numeric stream id; base default `2`. LAN accepts `1-256`, but available profiles are device-specific. |
| `stream_quality` | Friendly selector such as `"high"` (`1`) or `"low"` (`2`). Mutually exclusive with an explicit `stream`. |

For environment-backed configuration, use the same profiles in `CAMERA_STREAM`:
`high` / `main` / `1` selects stream 1, `low` / `sub` / `2` selects stream 2
(default). Other positive numeric ids remain available for device-specific
profiles. `load_config()` resolves the value to an integer; the numeric
`AutonomousConfig.stream` field and wire format do not change. Exact resolution
depends on firmware. An explicit `Camera(..., stream_quality=...)` or `stream=...`
overrides the loaded value; `channel` independently selects the panel.

### Cloud And Assets

| Parameter | Meaning |
| --- | --- |
| `client_id` | Stable per-install cloud/UST/MQTT client UUID. |
| `service_url` | Service-discovery base URL. |
| `auth_url` | Region/app user-auth endpoint. |
| `oem`, `app_id`, `client_type`, `ip_region_id` | App/OEM and region values, not universal defaults. |
| `auth_version` | Cloud XML auth version from the app build; base default empty. |
| `assets_dir` | Asset directory; base default `./assets`. Sets default TLS file paths. |
| `ca_path`, `cert_path`, `key_path` | Individual TLS file overrides, taking precedence over asset-directory defaults. |
| `tls_verify` | HTTPS certificate and cloud/P2P MQTT hostname verification; default `True`. MQTT still checks the CA chain when `False`. |

### Capture And Advanced Options

| Parameter | Meaning |
| --- | --- |
| `data_dir` | Output/diagnostic directory; default `./data`. |
| `preview_settings` | `PreviewCaptureSettings`; keep defaults unless tuning capture/diagnostics. |
| `emit` | Callback receiving structured diagnostic summaries. |
| `status` | Callback receiving user-facing status strings. |
| `live_play_payload` | Advanced cloud live-play variant: `"path"` (default) or `"oem"`. LAN always uses `"path"`. |
| `live_inner`, `live_newcn` | Advanced cloud packet/URL flags; defaults `False`. LAN always uses both `False`. |
| `live_keepalive_interval` | Live keepalive interval; base default `10.0` seconds. |
| `play_sync_iterations` | Extra post-play sync iterations; base default `0`. |
| `enable_play_probes` | Extra play probes; base default `False`. |

Advanced protocol options are compatibility controls, not general performance
presets. Change them only with device/native evidence. The defaults above are
plain configuration defaults; environment settings or a supplied config can
replace them.

LAN playback emits a standard Python `UserWarning` for non-default values of
`live_play_payload`, `live_inner`, and `live_newcn`, then uses the verified
default profile. Older examples keep working, without silent overrides or a
cloud fallback. Leave these options at their defaults; they do not select the
panel or quality. Invalid IPs, keys and selector ranges still raise errors.
The cloud path retains its existing handling, but support for alternative
combinations depends on the device and is not universally verified. Native
`inner=1` sets a play-header flag; the full firmware meaning of `inner` and
`newcn` is not established.

## Library Configuration

Choose one configuration source:

| Construction | What it reads |
| --- | --- |
| `Camera(config=load_config())` | Working-directory `.env` plus process values, which win for the same name. |
| `Camera(config=saved.lan_config(load_config()))` | Explicitly loaded credentials plus local settings. Selects LAN and checks the configured device ID. |
| `Camera(config=load_config(project_root=...))` | That directory's `.env`; relative `assets_dir` is resolved against it. |
| `Camera()` | Process environment values only. |
| `Camera(config=AutonomousConfig(...))` | Explicit fields; neither `.env` nor process environment values. |
| `load_config(env={...})` | Only the supplied mapping; no `.env` or process values. |
| `load_config(load_env_file=False)` | Process environment only. |

`load_config()` uses python-dotenv's non-mutating `dotenv_values()` reader.
It does not populate `os.environ` or share another application's loaded file.
Primary names are tried before aliases, even across sources. See the
[precedence example](setup.md#environment-settings).
`**overrides` use `AutonomousConfig` field names, for example `tls_verify=False`.

For application-owned local settings, no cloud credentials are needed:

```python
from quii_helper import AutonomousConfig, Camera

camera = Camera(
    config=AutonomousConfig(
        device_host="192.0.2.10",
        auth_code="replace-with-your-cgi-code",
    )
)
```

The example configures a client only; it does not query or open anything.
See [Setup](setup.md#what-your-operation-needs) for per-operation requirements.

### Paths And Output

Assets default to `./assets`; TLS files default to `ca.pem`, `client.pem`, and
`client.txt` inside it. Relative TLS paths in `AutonomousConfig` are resolved
against `assets_dir`. Asset files are read only by operations needing them.

Default media goes into `./data`, relative to the working directory at camera
construction. `load_config(project_root=...)` does not relocate default output:
pass `data_dir=application_dir / "data"` for that. Explicit `output_path`
destinations are honored, including paths outside `data_dir`; relative output
paths are relative to the working directory. Validate paths from untrusted users.

Automatic filenames use `DD-MM-YYYY_HH-MM-SS` and reserve a unique output base.
Dotted names such as `clip.1.mp4` retain their full stem. Use a fresh name
for JPEG/MP4 destinations: an explicit target can be overwritten. An existing
raw `.h264` sibling is never reused as scratch space. On render failure, use
the reported raw path rather than guessing it from the requested name.
Normal JPEG and MP4 captures do not retain diagnostic JSONL files.

## LAN Stream Probe

| Method | Returns | Purpose |
| --- | --- | --- |
| `probe(seconds=10)` | `CameraProbeResult` | Measure video and audio on one new LAN preview, then close it. |

**Stop other viewers first and avoid active calls.** This blocking check
can occupy the panel. For an existing RTSP session, read
[`session.stats`](#live-session-statistics) instead.
Use your [saved credentials](#stream-key-bootstrap-and-persistence) and
the camera's IP in `CAMERA_DEVICE_HOST`. No cloud login, retry, recording,
FFmpeg, audio playback or microphone is involved.

```python
from quii_helper import Camera, CameraStreamCredentials, load_config

saved = CameraStreamCredentials.load("data/stream_credentials.json")
camera = Camera(config=saved.lan_config(load_config()))
report = camera.probe(seconds=10)

if report.status == "ok":
    print(report.video.width, report.video.height, report.video.stream_fps)
else:
    print("No complete video frames arrived.")
print(report.audio.status, report.audio.codec, report.audio.format_changed)
```

- `seconds` is keyword-only: an integer from 1 to 60 after sending play.
  Connection and setup take extra time. An invalid duration raises
  `ValueError`; cloud mode or invalid LAN settings raise `ConfigurationError`.
  A read timeout alone lets the probe keep listening until the window ends.
  Connection failures, including a timeout sending a keepalive, raise
  `QuiiConnectionError` instead of returning a partial report.
- `ok` means at least one video frame arrived, not that it was decodable.
  `no_video` is a completed window: check `report.audio` independently.
  Audio status `not_observed` does not prove that the camera lacks audio.
- `report.video` (`CameraProbeVideo`) and `report.audio` (`CameraProbeAudio`)
  are immutable. Use `measured_fps` for the whole window and `stream_fps`
  for the rate between first and last video arrivals (`None` if unavailable).
  See [all metrics, aspect ratios and gaps](setup.md#lan-stream-probe).

`dataclasses.asdict(report)` matches the completed `quii-helper probe --json`
report (schema 1). It excludes addresses, credentials and media.

## Capture Methods

These `Camera` methods open their own preview. If RTSP is already running,
use its [snapshot](#snapshots-during-rtsp) or [recording](#recording-during-rtsp)
methods instead.

| Method | Returns | Purpose |
| --- | --- | --- |
| `snapshot(timeout_seconds=5.0, output_path=None, square_pixels=False)` | `Path` | Save one JPEG; stop when enough decodable media is available. |
| `snapshot_bytes(timeout_seconds=5.0, square_pixels=False)` | `bytes` | Return a JPEG via FFmpeg pipes, without starting RTSP or writing media files. |
| `save_video(duration_seconds, output_path=None)` | `Path` | Collect video for the requested window and render MP4. |
| `record(duration_seconds, output_path=None)` | `Path` | Alias for `save_video()`. |
| `capture(...)` | `CameraCaptureResult` | Select artifacts and inspect the structured summary. |

`duration_seconds` can be positional in `save_video()` / `record()`. All other
capture arguments are keyword-only. Durations must be positive and finite.
Use a `.jpg` output path for `snapshot()` and `.mp4` for `save_video()`.

```python
image_path = camera.snapshot(timeout_seconds=10, output_path="data/front.jpg")
video_path = camera.save_video(15, output_path="data/entrance.mp4")
```

For an in-memory image, use `jpeg = camera.snapshot_bytes(timeout_seconds=10)`
**instead of** the file call. It waits for a complete keyframe after setup,
closes the preview and gives FFmpeg a separate timeout of the same length.
No packet diagnostics are saved, even when enabled for `capture()`.

### JPEG Proportions

By default, snapshots keep the original frame size. If a viewer ignores
non-square pixels, pass `square_pixels=True` to a JPEG method.
For a standalone snapshot:

```python
path = camera.snapshot(output_path="data/front.jpg", square_pixels=True)
```

For bytes, use `camera.snapshot_bytes(square_pixels=True)` instead.
Already streaming? Use `session.snapshot()` or `session.snapshot_bytes()`
with the same keyword on the [active session](#snapshots-during-rtsp).

FFmpeg scales the width once, while encoding the JPEG. A 960x1080 frame
with sample aspect ratio (SAR) 2:1 becomes 1920x1080 with square pixels.
A 640x480 frame with SAR 1:1 stays 640x480. Do not apply a second stretch
in your application. Check the [LAN probe](setup.md#lan-stream-probe) first.

The width is rounded to the nearest pixel; height is unchanged. No scaling
is requested for missing or unusable H.264 aspect metadata or a target over
8192 pixels on either side or 16,777,216 pixels total. This is not a forced
16:9 mode. RTSP, MP4, archive downloads and `capture()` are unaffected.

With the option enabled, `camera.snapshot()` uses the same in-memory
capture and separate rendering timeout as `camera.snapshot_bytes()`,
then writes the JPEG. It does not save raw H.264 or packet diagnostics.
Use a regular file, not a symlink, for the destination.

### Timing

The collection window starts after credentials, connection, and live-preview
setup, when the packet-consumption loop begins. It does **not** wait for the
first successfully decoded frame. Connection startup, pending-fragment draining,
and FFmpeg rendering can make the call take longer than the requested window.

`camera.snapshot(timeout_seconds=...)` limits that collection window, not the complete
call including connection and rendering. `save_video()` disables early stopping;
the requested duration is a collection target, not a guarantee of frame count,
delivery quality, or an exact wall-clock return time.

LAN MP4 uses the first accepted video frame's FPS (or FFmpeg's H.264 timing
when it is zero); sparse frames are **not stretched** to the collection window.
Frames before the first keyframe are suppressed like the native player.
Recording buffers up to 256 MiB of combined video/audio payload, then raises
`CameraCaptureError` instead of returning a silently shortened clip. Use shorter
recordings or RTSP for long-running viewing. Variable-FPS preservation is not
implemented. The budget is payload size, not a bound on total process RSS.
RBUDP message limits, post-capture drain and sample-file diagnostics are not
used in LAN mode; its summary includes TCP, CFrame and NAL statistics instead.

### MP4 Audio

`camera.save_video()`, `camera.record()`, and MP4-producing `camera.capture()` calls automatically
include available G.711 A-law/mu-law audio at 8000 Hz mono from the **same
preview connection**. FFmpeg copies H.264 and encodes audio as AAC; no second
session, microphone or talk command is started. RTSP remains video-only unless
`audio=True` is explicitly requested. This also applies to `session.save_video()`.
For this G.711 profile an [unspecified channel count](audio.md#incoming-channel-count)
is treated as mono.

Audio is anchored to the first retained video frame using native timestamps;
leading samples are trimmed, a late start gets initial silence, and the tail
is padded/trimmed to the produced video's duration. Short audio never truncates
video, and video frames are not repeated to fill the requested window. Native
audio timestamp jitter is handled with a continuous sample clock, as in RTSP;
lost samples are not reconstructed. Precise lip-sync is not guaranteed.

Without audio, MP4 remains video-only. Unsupported/changed audio formats,
unusable timestamps, or unknown video duration cause a `UserWarning` and
video-only output; encoding/file errors remain render failures. The artifact's
`summary["audio"]` reports `included`, `source_codec`, `samples`,
`offset_seconds`, and `skipped_reason`. Private temporary audio is placed next
to the output and removed after rendering, including on failure. Snapshots
do not retain an audio recording. Live cloud/Vimar MP4 audio remains unverified.

### Capture Settings And Results

| `capture()` argument | Default and purpose |
| --- | --- |
| `duration_seconds=None` | Use `preview_settings.capture_seconds` (`35.0` by default). |
| `output_path=None` | Allocate a timestamped base in `data_dir`. Otherwise pass a suffixless base or a requested extension: `.jpg` for snapshots, `.mp4` for video, either for both, `.h264` for raw only. Other suffixes raise `ValueError` before connecting. |
| `stop_when_decodable=None` | Inherit the preview setting, which defaults to **`True`**. |
| `render_snapshot=True` | Request JPEG rendering. |
| `render_video=True` | Request MP4 rendering. |
| `save_diagnostic_artifacts=None` | Inherit diagnostic saving, disabled by default. |

To request both files across a full collection window, disable early stopping:

```python
result = camera.capture(duration_seconds=15, stop_when_decodable=False)
print(result.snapshot_path, result.snapshot_written)
print(result.video_path, result.video_written)
print(result.summary)
```

`CameraCaptureResult` also exposes `media_written`, `require_snapshot()`, and
`require_video()`. The latter methods return a `Path` or raise
`CameraCaptureError` / `MediaRenderError`. `capture()` reports render failure
in its result; it can still raise configuration, connection, or decoder errors.
`snapshot()` and `save_video()` require their requested artifact to succeed.

## Receive-Only Audio (Experimental)

[Read encoded audio frames](audio.md#receive-only-audio-experimental)
without starting the microphone or sending audio.

## LAN Talk (Experimental)

[Send PCM or a WAV file](audio.md#lan-talk-experimental) using a LAN talk
session. If RTSP is already running, [send PCM on that preview](audio.md#send-pcm-during-rtsp-experimental)
instead. Both are active operations that can interrupt an intercom call.

## Computer Conversation (Experimental)

[Start and stop a conversation](audio.md#computer-conversation-experimental)
from a computer, including on an existing RTSP preview. Requires the audio extra.

## RTSP Streaming

| Method | Returns | Purpose |
| --- | --- | --- |
| `serve_rtsp(host="127.0.0.1", port=8554, path="/live", audio=False, reconnect=False, buffer_seconds=0)` | `CameraRtspStream` | Start a listener and one background preview producer. Audio, LAN recovery and clip history are opt-in. |

After [LAN setup](setup.md#later-runs-load-and-view-locally), run this from
the directory containing `.env` and `data/stream_credentials.json`. It reuses
the saved credentials without contacting the cloud.

```python
from quii_helper import Camera, CameraStreamCredentials, load_config

saved = CameraStreamCredentials.load("data/stream_credentials.json")
camera = Camera(config=saved.lan_config(load_config()), status=print)

try:
    with camera.serve_rtsp(port=8554) as session:
        session.wait()
except KeyboardInterrupt:
    pass
```

Open the URL in VLC after `RTSP stream ready`. The helper forwards
the QUII H.264 preview; it does not enable native RTSP on the camera or require
FFmpeg. Each call opens its own preview session.

If you keep `STREAM_KEY` and `AUTH_CODE` in your LAN settings instead of a
JSON file, skip the file load and use `Camera(config=load_config(), status=print)`.
Keep `CAMERA_CONNECTION_MODE=lan` for direct playback.

Pass **`audio=True`** for H.264 plus G.711
A-law/mu-law, 8000 Hz mono. Both tracks use **the same camera connection and
CFrame assembler**; do not open `listen_audio()` as well. `serve_rtsp()` alone
starts no audio decoding, resampling, microphone, speaker or talk connection.
On LAN, explicitly choose `session.start_talk()` for a headset or
`session.start_talk_sender()` for application-supplied PCM.
The library default remains video-only; `quii_helper.main` opts into audio.
For 8000 Hz G.711, [`channels=0` is accepted as mono](audio.md#incoming-channel-count).

Pass `reconnect=True` in LAN mode to recover after the first
playable stream. This option is off by default and is not available in
cloud/P2P mode.
On a TCP failure or 15 seconds without video, the same RTSP listener
stays up while the helper opens a fresh LAN preview. It tries up to three
times per outage, with interruptible delays of 1, 2, and 4 seconds. The retry
budget resets only after 30 seconds of steady video, not after a single
keyframe. The listener keeps its port but does not accept viewers during
recovery. After `LAN RTSP reconnected`, reopen the same URL if needed.
Old viewer sessions are not resumed, and new viewers start at a keyframe.
If recovery is exhausted or setup/play is rejected, `session.wait()` reports
the error.
This does not retry initial startup, refresh credentials, contact the
cloud, or restart either talk mode.

RTSP paths are normalized (`"/live/"` becomes `"/live"`; `"/"` is supported).
DESCRIBE returns a `Content-Base` matching the authority used by the viewer,
so relative SDP track URLs work without relying on player-specific URL rules.
Live PLAY responses do not announce `RTP-Info` sequence/timestamp values that
cannot be known before the next keyframe; timestamps remain in the RTP packets.

With audio enabled, SDP advertises track 0 (H.264) and track 1 (PCMA/PCMU) only
after an IDR keyframe, H.264 decoder parameters and the audio format are
available. An early DESCRIBE can wait up to ten seconds, then return
`503`/`Retry-After`. Unknown audio profiles, a codec change within a camera
session, or invalid device timestamps fail explicitly and stop the producer;
use `audio=False` on unsupported cameras. A joining/resuming
viewer waits for a keyframe rather than receiving undecodable P-frames.
Source timestamps are mapped to a common device-relative A/V timeline, but
precise lip-sync is not guaranteed across players: RTCP sender reports are not
implemented yet. TCP interleaving and separate per-track UDP transports are
covered by offline tests; Tantos combined A/V was decoded on a Pi over TCP and UDP.
Vimar/cloud audio and subjective sound quality remain unverified.

| Stream handle | Meaning |
| --- | --- |
| `session.url` | Address, **not** a readiness check. |
| `session.ready` | `True` while the listener accepts viewers and the current source has provided an H.264 IDR with SPS/PPS and, if enabled, an audio format. False during recovery. |
| `session.wait_ready(timeout_seconds=15)` | Wait for `ready`, including after a reconnect. Returns `None` on success. A `TimeoutError` leaves the stream open; producer errors propagate. |
| `session.playback_started` | Whether the stream has become ready at least once in the current run. Stays true during recovery; use `session.ready` to check whether viewers can connect now. |
| `session.stats` | [Current input, per-run totals and RTSP counters](#live-session-statistics) without a second preview. |
| `session.snapshot(output_path=None, timeout_seconds=5.0, square_pixels=False)` | Save a [JPEG from this preview](#snapshots-during-rtsp) and return its absolute `Path`. |
| `session.snapshot_bytes(timeout_seconds=5.0, square_pixels=False)` | Return a fresh JPEG as `bytes` without writing any files. |
| `session.save_video(duration_seconds, output_path=None, prebuffer_seconds=0)` | [Record MP4](#recording-during-rtsp) from this preview and return its absolute `Path`. |
| `session.wait(timeout=None)` | Wait for completion; re-raise producer failure; remain responsive to `Ctrl+C`. A timeout alone does not close the stream. |
| `session.close()` | Request cancellation and release the listener; also called by the context manager. |
| `session.start_talk()` | Experimental [computer conversation](audio.md#computer-conversation-experimental) on the same LAN preview. Explicitly starts local microphone and playback. |
| `session.start_talk_sender()` | Experimental [application PCM sender](audio.md#send-pcm-during-rtsp-experimental) on a ready LAN preview. No local audio devices or incoming sound required. |
| `session.stop_talk()` | Stop either talk mode without closing RTSP. Only one can run at a time. Check `session.talk_active` and `session.talk_error` for state and errors. |

The stream reports `RTSP stream ready` once when it first becomes ready.
Use `status=print` as above to see the message, or enable library logging if
you use the default status callback.
A terminal producer failure closes the listener. Cloud/P2P and LAN without
`reconnect=True` do not open a new preview after failure. An in-flight
cloud/connection call can finish only at its own timeout during shutdown;
subsequent startup stages are cancelled and overlapping restarts are rejected
while the producer is stopping.
For LAN, closing the stream also shuts down its TCP socket during setup or
receive; a still-running connect must return at its configured timeout. Each
restart creates a fresh session; a closed session is not reused.

Slow viewers are disconnected rather than blocking the producer. This is a
best-effort stream, not lossless recording. See
[Runtime Limits](protocol-notes.md#runtime-limits-and-lifecycle) for queue,
packet-size, and request limits.

The default bind is loopback only. For a trusted LAN, pass `host="0.0.0.0"`
and connect using the server's LAN IP, not the wildcard address.
**There is no RTSP authentication or TLS.** Use a firewall/VPN and never expose
the port directly to the Internet.

### Live Session Statistics

Read `session.stats` inside the `serve_rtsp()` block. Each read returns
an independent, JSON-serializable dictionary with typed keys. It only reads
in-memory counters from the existing LAN or cloud/P2P preview. No viewer,
second connection, cloud request or FFmpeg process is needed.

This example runs one LAN preview, samples it after five seconds of playback
and closes it. **Already streaming?** Use only the lines from
`stats = session.stats` inside your existing `with` block.

```python
from quii_helper import Camera, CameraStreamCredentials, load_config

saved = CameraStreamCredentials.load("data/stream_credentials.json")
camera = Camera(config=saved.lan_config(load_config()), status=print)

with camera.serve_rtsp(reconnect=True) as session:
    session.wait_ready()
    session.wait(timeout=5)
    stats = session.stats
    source = stats.get("source")
    if source is not None:
        video = source["video"]
        print(video["width"], video["height"], video["stream_fps"])
        print("Seconds since last video:", video["last_frame_age_seconds"])
        print("Incoming audio:", source["audio"]["codec"])
    print("Successful reconnects:", stats["lifetime"]["reconnects"])
```

**Current input.** Read `source` and `lifetime` from the same snapshot if
you compare them: the stream can reconnect between reads of `session.stats`.
`source` is `None` during connection setup and retry delays.
After setup, it holds `duration_seconds`, `video` and `audio`. A new preview
resets all three. Input counts complete CPackets **before** keyframe gating,
including incoming audio even with `audio=False`. This does not enable RTSP
audio or prove playback. Check `session.ready` for RTSP availability.

| Field | How to read it |
| --- | --- |
| Both tracks: `frames`, `first_frame_seconds`, `last_frame_seconds` | Count and arrival times relative to the start of this source. Unknown times are `None`. |
| Both: `last_frame_age_seconds` | Seconds since the latest arrival, or `None` before the first. A rising video age can reveal a stall even while audio continues. |
| Both: `gaps`, `max_gap_seconds` | Number of gaps of at least one second and longest interval after the first frame, including an ongoing pause. Rereading does not count it twice. |
| Video: `declared_fps` | Rate from the latest video header, or `None` if missing or zero. |
| Video: `measured_fps`, `stream_fps` | As in [probe](#lan-stream-probe): frames per second over the whole source duration, and intervals per second between first and last arrivals. The latter is `None` until two distinct arrival times. Neither is a rolling average. |
| Video format | `codec`, `width`, `height`, `sample_aspect_ratio`, `display_aspect_ratio`, `display_width`, `display_height`. Unknown values are `None`. |
| Audio format | `status`, `codec`, `sample_rate`, `raw_channels`, `effective_channels`, `format_changed` follow the [probe fields](setup.md#lan-stream-probe). |

**Whole run.** `lifetime` counts `video_frames` and `audio_frames` across
sources. Its `duration_seconds` includes setup and downtime. `reconnect_attempts`
counts LAN retries actually started, not the initial connection or a cancelled
delay. `reconnects` counts only recoveries that restored playback readiness.
Once `wait_ready()` returns after a recovery, the count includes that recovery
even if you close the session immediately.
Failed attempts increase only `reconnect_attempts`. Both counters stay zero
when LAN recovery is disabled. `source` and `lifetime` appear on `start()`;
their measurements freeze when the producer exits and reset on a fresh start.

**Existing counters.** `rtsp_clients` includes registered clients not yet
playing; `talk_active` covers computer conversation and PCM sending.
`h264` keeps the current assembler's `frames` (after keyframe gating),
`access_units`, `audio_frames` (sent to the optional audio sink) and
`cframe_pack` counters. These reset when the assembler is replaced.

### Snapshots During RTSP

Use the handle from `camera.serve_rtsp()`, not `camera.snapshot()`. This works
with a LAN or cloud/P2P preview, with or without audio. Neither method makes
another device connection, signs in again or needs a viewer such as VLC.
Only JPEG conversion requires [FFmpeg](setup.md#media-prerequisites).
Both methods support [square-pixel correction](#jpeg-proportions) per call.

This standalone LAN example takes **two different pictures** and keeps
streaming until Ctrl+C. If your application already has a `session`, use only
the snapshot calls inside its `with` block, before the blocking `session.wait()`.

```python
from quii_helper import Camera, CameraStreamCredentials, load_config

saved = CameraStreamCredentials.load("data/stream_credentials.json")
camera = Camera(config=saved.lan_config(load_config()), status=print)

try:
    with camera.serve_rtsp(port=8554) as session:
        session.wait_ready()
        jpeg = session.snapshot_bytes(timeout_seconds=10, square_pixels=True)
        path = session.snapshot("data/visitor.jpg", timeout_seconds=10)
        print(f"First JPEG: {len(jpeg)} bytes. Second JPEG: {path}")
        session.wait()
except KeyboardInterrupt:
    pass
```

If you need the **same image** in memory and on disk, call `snapshot_bytes()`
once and write those bytes yourself. For `session.snapshot()`, omit the path
for a unique timestamped JPEG in `data_dir`. An explicit `.jpg` path (or a
name without an extension) can replace an existing file. Do not pass symlinks.

- The timeout covers waiting for the next H.264 keyframe and rendering it,
  not writing the file. Increase it for cameras with infrequent keyframes.
  A timeout raises `CameraCaptureError`; FFmpeg failures raise its subclass
  `MediaRenderError`. Neither stops the stream.
- Closing or losing the preview interrupts a pending frame wait with
  `QuiiConnectionError`. During LAN recovery, wait for `session.ready`
  before retrying. No frame from the previous connection is reused.
- Request one snapshot at a time. Calling either method from the preview
  producer or while another call is waiting for a frame or converting it
  raises `RuntimeError`.

### Recording During RTSP

Use `session.save_video(15)` for a clip starting now. To include video from
**before** a trigger, enable history when starting the preview and request
it when saving. The two durations are additive: the following example
requests up to 10 seconds before the trigger and 15 seconds after it.

```python
from quii_helper import Camera, CameraStreamCredentials, load_config

saved = CameraStreamCredentials.load("data/stream_credentials.json")
camera = Camera(config=saved.lan_config(load_config()), status=print)

with camera.serve_rtsp(buffer_seconds=10) as session:
    session.wait_ready()
    # Simulate an event ten seconds after startup.
    session.wait(timeout=10)
    path = session.save_video(15, prebuffer_seconds=10)
    print(path)
```

Here, `session.wait(timeout=10)` stands in for your own trigger. In an
application, let the preview run while you wait for the event. Calling
`save_video()` immediately after `wait_ready()` leaves little or no history.
For a manual trigger, run [`python -m examples.lan_rtsp_clip`](../examples/lan_rtsp_clip.py)
from a checkout and wait a few seconds before pressing Enter. No VLC client
is required.

- **One preview.** Works with LAN or cloud/P2P. The session does not log in
  again. The call blocks its caller through collection and FFmpeg rendering,
  not the RTSP producer. Use an application worker for nonblocking operation.
  Only one recording at a time; a second call or a call from the producer
  raises `RuntimeError`. To take a JPEG while recording, run `save_video()`
  in a worker and call `session.snapshot_bytes()` from another thread.
  Keep the session open until both calls finish.
- **Audio.** Session clips are video-only by default. Pass `audio=True` to
  `serve_rtsp()` for supported G.711 audio encoded as AAC. This does not start
  a microphone. The [RTSP audio requirements](#rtsp-streaming) still apply.
- **Timing.** History is off unless `buffer_seconds` is positive.
  `prebuffer_seconds` defaults to zero and cannot exceed `buffer_seconds`.
  Both windows use frame arrival times from the local monotonic clock.
  Recording starts at the first decodable keyframe
  **inside** the window. Startup, infrequent keyframes, eviction or sparse
  delivery can shorten playback. The camera FPS is used, not a stretched
  timeline. No fresh video after the trigger raises `CameraCaptureError`.
- **Limits.** History evicts older frames at 64 MiB or 16,384 frames. A clip
  including history stops with `CameraCaptureError` above 256 MiB or 65,536
  frames. Limits count compressed video and audio, not total process memory.
- **Interruption.** Closing or losing the source during collection cancels
  the request with `QuiiConnectionError` and clears history. After LAN recovery,
  wait for readiness and start a new clip. A finished collection can still render.
- **Files.** FFmpeg uses temporary files next to the destination. An explicit
  `.mp4` path (or suffixless base) is replaced only after successful rendering.
  Symlink destinations are rejected. Automatic names in `data_dir` require
  filesystem hard-link support. No raw capture is kept on render failure.

## Logging

Library logging is disabled by default. Imports do not remove or reconfigure
the host application's Loguru sinks. If your application already owns logging:

```python
from loguru import logger
from quii_helper import Camera, load_config

logger.enable("quii_helper")
camera = Camera(config=load_config())
```

For an optional library-only console sink, use
`quii_helper.support.log.configure_logging("INFO")`. Repeated calls replace
only this helper's sink and preserve application sinks. `"OFF"` disables library
messages without disabling application messages.

Standalone scripts can call `configure_logging(replace_existing=True)` to
own all sinks and read `LOG_LEVEL` from `.env`. This deliberately replaces
existing sinks; do not use it casually in an embedding application. INFO is
user-facing progress; DEBUG adds protocol counters and diagnostics.
Known credential fields are masked in XML/JSON exchanges. Sensitive fields
are omitted from model representations, not removed from the objects.
Do not log raw responses or `dataclasses.asdict()` output. Review logs
before sharing them; device metadata can still be private.

## Cloud Read-Only Methods

These operations require an explicitly selected `connection_mode="cloud"`;
the default LAN-only client rejects them without network access.

These methods use cloud/app services, not the camera's LAN CGI endpoint.
They do not open a preview or send opening commands.

| Method | Returns | Purpose |
| --- | --- | --- |
| `get_device_info()` | `CameraDeviceInfo` | Login, device-token metadata, and best-effort device-list enrichment. |
| `get_device_shadow_info()` | `CameraDeviceShadowInfo` | Cloud shadow/device state where supported. |
| `get_iot_command_support()` | `CameraIotCommandSupportInfo` | Command-support metadata, not command execution. |
| `get_call_events(...)` | `CameraCallEventPage` | Experimental: read incoming-call journal history. |
| `get_cloud_call_events(...)` | `CameraCallEventPage` | Experimental: explicit cloud name for the same operation as `get_call_events()`. |
| `fetch_stream_credentials()` | `CameraStreamCredentials` | Fresh cloud login + device-token query; return a minimal key/auth pair for explicit LAN playback. |

Sparse fields in `CameraDeviceInfo` do not necessarily mean parsing failed.
`supports_sha256_password` is `True`, `False`, or `None` when capability data
is missing/invalid. Do not log raw credentials or basedata publicly.

### Stream-Key Bootstrap And Persistence

`Camera.fetch_stream_credentials()` is a deliberate cloud operation, rejected
in default LAN mode before I/O. It always performs a fresh `login` and
`get-device-token`, not a cached metadata lookup. It honors configured TLS
verification; it does not silently disable TLS, discover P2P services, register
push notifications, open a preview or send device/door commands. The existing
cloud account/device/app settings and auth URL are required; with those values
already configured, this flow does not read APK assets. The shared config
validator still requires `CLOUD_SERVICE_URL`, even though no discovery query
is sent here. Both configured URLs must use HTTPS. Redirects are not followed.
Login and device-token replies must each report a single successful result.
Missing or ambiguous login sessions and mismatched device IDs raise
`QuiiConnectionError`; no credentials from that exchange are returned.

Before calling this method, complete the
[first-run cloud configuration](setup.md#first-run-fetch-and-save):
`CLOUD_ACCOUNT`, `CLOUD_PASSWORD`, `DEVICE_ID`, `CLOUD_CLIENT_UUID`,
`CLOUD_AUTH_URL`, `CLOUD_SERVICE_URL`, `CAMERA_OEM`, `CAMERA_APP_ID`,
`CAMERA_CLIENT_TYPE` and `IP_REGION_ID`. Local IP/channel/stream values alone
are not sufficient. The setup guide distinguishes these required values from
conditional auth-version/TLS options and the much smaller
[later LAN-only configuration](setup.md#later-runs-load-and-view-locally).

`CameraStreamCredentials` contains `device_id`, secret `stream_key` and secret
`auth_code`. The last two are hidden from `repr`, but can be accessed explicitly
for application use. The returned auth code comes from the same cloud response
as the key, **not** from an older `.env` value. Raw/encoded auth code handling
matches the existing LAN session. This API is distinct from the local CGI
`get_stream_key_info()` query, which depends on firmware support.

| Credential operation | Effect |
| --- | --- |
| `credentials.save(path, overwrite=True)` | Write minimal versioned JSON atomically; create parent directories and return its absolute `Path`. The default still replaces an existing file. With `overwrite=False`, atomically refuse an existing destination, including a racing writer. |
| `CameraStreamCredentials.load(path)` | Read and validate that file (up to 4 KiB); perform no network request or refresh. |
| `saved.lan_config(config, auth_only=False)` | Return a LAN copy with the saved pair, keeping host, panel and quality. A configured device ID must match; otherwise raise `ConfigurationError`. If absent, the ID comes from the file. |

Use `auth_only=True` for CGI-only operations such as archive listing.
The copy then has no stream key, even if the original settings had one.
The CLI applies the same ID check when you pass `--credentials FILE`.
Unlike this Python helper, LAN CLI commands require the configured mode
to be `lan` and reject an explicit `cloud` mode.

`overwrite=False` uses hard-link publication on the destination
filesystem; unsupported filesystems fail rather than silently replacing a file.
Both modes clean up their temporary file if publication fails. See the
[installed bootstrap command](setup.md#cloud-bootstrap-command) for explicit
cloud fetch/save without writing a Python script; it defaults to no overwrite.

Acquire and save credentials without starting a preview:

```python
from pathlib import Path

from quii_helper import Camera, load_config

config = load_config()
cloud_camera = Camera(config=config, connection_mode="cloud")
credentials = cloud_camera.fetch_stream_credentials()
saved_path = credentials.save(Path("data/stream_credentials.json"))
```

This step needs cloud access. The later LAN application can run separately,
without a cloud account or environment configuration:

```python
from quii_helper import AutonomousConfig, Camera, CameraStreamCredentials

saved = CameraStreamCredentials.load("data/stream_credentials.json")
settings = AutonomousConfig(device_host="192.0.2.10", channel=1, stream=2)
camera = Camera(config=saved.lan_config(settings), status=print)
with camera.serve_rtsp(port=8554) as session:
    session.wait()
```

Use the correct camera IP/channel/stream for the device identified by
`saved.device_id`; the file does not discover the camera's current address.
`AutonomousConfig` defaults to LAN and reads neither process values nor `.env`.
To use `.env` instead, import `load_config` and set `settings = load_config()`.
The helper checks the ID in those settings before using either secret.
The same LAN Camera can call `snapshot()` or `save_video(15)` instead of
`serve_rtsp()`. JPEG/MP4 needs FFmpeg; RTSP does not.

In a checkout, `python -m examples.cloud_key_rtsp` performs the mixed first-run
flow. For later starts, `python -m examples.lan_rtsp` loads the saved JSON and
forces LAN mode, honoring the configured camera IP/channel/stream. The usual
`examples.serve_rtsp` / `snapshot` / `save_video` scripts instead read the
key/auth pair from configuration, not this file. None implicitly searches for
a saved file or fetches a missing key.

Saved credentials are reusable, not guaranteed permanent. On Tantos/Pi, a
key obtained on 2026-10-23 still worked on October 27 but failed by October 29.
An explicit fetch returned a different key with the same encoded authCode;
new/old/new LAN tests restored media only with the new key. This establishes
neither a fixed TTL nor the reason for the change. Vimar's key lifetime, reboot
persistence and effects on existing sessions remain unknown. See
[saved-key observations](../COMPATIBILITY.md#saved-key-lifetime).
A load/playback failure must not cause an automatic cloud login. After
checking reachability, port and panel/profile, call the bootstrap API again
only explicitly if needed; reconnecting with an unusable pair does not renew it.
LAN-only applies to this client; the camera's own WAN access was not blocked
in these tests. See [Validation Scope](../COMPATIBILITY.md#validation-scope).

**Storage:** JSON is plaintext, not encryption or a credential vault. No cloud
password, session id, dynamic password or raw response is written. New files
have Unix owner-only permissions (`0600`); Windows uses the containing folder's
ACL, which the application owner must restrict. Keep files in an ignored private
directory, do not share them or serialize the fields into diagnostics. The
standard `stream_credentials.json` name is also ignored by this repository.
Missing/unreadable files raise `OSError`; invalid schema/values/size raise
`ConfigurationError`. A failed save does not replace the previous file.

### Incoming Call History (Experimental)

```python
from quii_helper import Camera, load_config

camera = Camera(config=load_config(), connection_mode="cloud")
page = camera.get_cloud_call_events(page_size=15)
for event in page.events:
    print(event.record_id, event.alarm_id, event.time, event.channel)

next_page = camera.get_cloud_call_events(
    page=1, max_id=page.max_id, page_size=15
)
```

`get_call_events()` remains a compatible alias of `get_cloud_call_events()`.
There is no difference in filters, authentication or results; neither method
reads a local event log. For LAN archive additions, use the separate
[archive observer](archive-api.md#local-archive-observations), with its different semantics.

| Argument | Default and meaning |
| --- | --- |
| `page` | `0`; zero-based page number. |
| `page_size` | `15`; positive requested page size. |
| `max_id` | `"0"`; native pagination anchor, **not** a since-id cursor. Keep the returned anchor, filters, and page size when reading later pages. |
| `start_time`, `end_time` | Empty; optional `YYYY-MM-DD HH:MM:SS` bounds in the vendor's time convention. No timezone conversion. |

The page exposes `events`, `max_id`, `total_count`, and `unread_count`. Each
event preserves `record_id`, `alarm_id`, device/channel, timestamp text,
alarm/message states, and optional source/resource fields. Only incoming-call
event `19` for this device is returned; event `20` means received/handled.
Resource URLs are not downloaded and are hidden from `repr` because they can
contain private tokens. Do not publish event metadata or URLs.

Each query discovers `alarmapp`, performs ordinary cloud login and a separate
tokenless alarm `client-login`, then reads `UserAlarm`. The stable reader identity
is account-scoped and uses a separate cookie jar. Login may create a reader
record/session, but never registers push, logs out existing clients, marks
records read, deletes them, or changes notification settings.

**This is history access, not a live ringing subscription.** Repeated queries
can return the same rows; the API itself starts no background polling and
provides no deduplication, delivery-time guarantee, face recognition or door
automation. For a fresh check, compare a baseline with `page=0, max_id="0"`
after a ring. Do not use history alone as an automatic door-opening trigger.

From a configured checkout, run `python -m examples.call_events` to read one
page, or `python -m examples.watch_call_events` to poll every five seconds for
up to three minutes. Both explicitly select cloud mode and require the
[cloud history setup](setup.md#cloud-call-history); neither requires a LAN host
or stream key. They honor `TLS_VERIFY` from `.env`.
The watcher uses its first successful page as a baseline, then prints each
unseen record id once per run. Failed queries do not clear that baseline.
Only the first 15 rows are checked: bursts can be missed, and previously
unseen rows may be delayed history rather than a call happening now. The time
limit stops new polls, not an in-flight query; press Ctrl+C to stop sooner.
Each poll performs the cloud login/reader login described above, without
push registration, marking records read, media downloads or door commands.

Discovery/authentication/response failures raise `QuiiConnectionError`, not
a successful empty page. Error `1012` is the native alarm-session error.
The package does not fall back to an Android push token or control an existing
Android client. See [Protocol Notes](protocol-notes.md#cloud-incoming-call-history)
for request parity and [Compatibility](../COMPATIBILITY.md#validation-scope)
for the observed validation scope.

## LAN Discovery

| Method | Returns | Purpose |
| --- | --- | --- |
| `discover_lan_devices(...)` | `list[LanDeviceCandidate]` | Read HTTP headers and probe native TCP port availability. |

Keyword arguments: `hosts=None`, `local_ips=None`, `subnet_prefix=24`,
`http_port=80`, `stream_port=34567`, `timeout=0.3`, `max_workers=64`, and
`require_qualvision=True`. Explicit `hosts` bypass subnet derivation; otherwise
local addresses determine scan ranges. `timeout` is per probe, not the whole
scan. Only scan networks you administer.

Candidates expose discovery hints such as `Server: Qualvision -HTTPServer`
and open TCP port `34567`. A candidate is not proof of protocol compatibility.
Choose the intended device and set `Camera(device_host=...)` explicitly;
discovery does not silently change the camera's configuration.

## Local Device Read-Only Methods

All methods below query LAN HTTP/CGI directly. Set **`CAMERA_DEVICE_HOST` and
`AUTH_CODE`**, or pass their constructor equivalents. There is no implicit
cloud login or cloud/P2P host discovery. Default `port=80` is the HTTP port,
**not** native TCP port `34567`.

Common keyword-only arguments on these methods are `port=80`, `scheme="http"`,
`auth_code=None`, `verify_tls=None`, and `debug=False`. A per-call auth code
overrides camera configuration; `verify_tls=None` follows the camera setting
for HTTPS. DEBUG exchange logging remains subject to the logging level.
Additional arguments are shown in the tables; arguments with defaults are optional.

Most responses expose `error` and `raw` (parsed response/raw XML or JSON).
Check `success` before using the data and [`error_info`](#error-codes) for
device errors. `-1` with empty content often indicates unsupported/rejected
firmware functionality. XML and JSON CGI replies must contain one body with a
single integer `error`. Decimal integer strings are accepted; JSON booleans
and floats are not. Missing, malformed or ambiguous status raises
`QuiiConnectionError`, including on archive pages. It is not an empty
successful result. Derived tuples do not carry a separate error code.
`get_device_profile()` aggregates multiple queries and command statuses; it
is not a single lightweight request.

[Device/Product](#device-and-product) | [Network/Storage](#network-and-storage) |
[Video](#video-and-encoding) | [Alarms](#alarm-and-detection) |
[Accessories](#accessories-and-device-features) | [Upgrade](#upgrade-information) |
[Archive](archive-api.md#archive-queries)

### Device And Product

| Method | Returns | Purpose |
| --- | --- | --- |
| `get_device_profile()` | `CameraDeviceProfile` | Aggregate common queries and supported/unsupported/failed command lists. |
| `get_device_all_info()` | `CameraDeviceAllInfo` | Broad status fields. |
| `get_product_info()` | `CameraDeviceProductInfo` | Firmware/product metadata. |
| `get_time_info()` | `CameraDeviceTimeInfo` | Timezone/time fields. |
| `get_system_general_info()` | `CameraDeviceGeneralInfo` | General system settings. |
| `get_system_capabilities()` | `CameraDeviceCapabilitiesInfo` | Reported capabilities. |
| `get_qr_code_info()` | `CameraDeviceQrCodeInfo` | QR/binding data; potentially sensitive. |
| `get_stream_key_info()` | `CameraDeviceStreamKeyInfo` | Firmware-dependent local `get.device.streamkey` response; not a guaranteed alternative to cloud bootstrap. Potentially sensitive. |

### Network And Storage

| Method | Returns | Purpose |
| --- | --- | --- |
| `get_storage_info()` | `CameraDeviceStorageInfo` | Disk capacity/state. |
| `get_tf_card_info()` | `CameraDeviceTfCardInfo` | TF/SD-card state. |
| `get_network_info()` | `CameraDeviceNetworkInfo` | Network configuration. |
| `get_network_base_info()` | `CameraDeviceNetworkBaseInfo` | Base network settings/abilities. |
| `get_network_interfaces()` | `tuple[CameraDeviceLanInfo, ...]` | Flattened interfaces from network information. |
| `get_wifi_list()` | `CameraDeviceWifiListInfo` | Visible Wi-Fi networks. |

### Video And Encoding

| Method | Returns | Purpose |
| --- | --- | --- |
| `get_video_config()` | `CameraDeviceVideoConfigInfo` | Encode/video configuration. |
| `get_video_channels()` | `tuple[CameraDeviceVideoChannelInfo, ...]` | Channels from video configuration. |
| `get_stream_profiles(channel_id=None)` | `tuple[CameraDeviceStreamProfile, ...]` | Flattened profiles, optionally filtered by channel id. |
| `get_fps_info(channel_id=-1, stream_id=-1)` | `CameraDeviceFpsInfo` | FPS settings; `-1` requests all channels/streams. |
| `get_json_fps_mode_info()` | `CameraDeviceJsonFpsModeInfo` | JSON FPS-mode information. |
| `get_screen_flip_info()` | `CameraDeviceScreenFlipInfo` | Mirror/rotation state. |
| `get_video_switch_info()` | `CameraDeviceVideoSwitchInfo` | Video on/off state. |
| `get_time_title_info()` | `CameraDeviceTimeTitleInfo` | Time/title overlays. |

### Alarm And Detection

| Method | Returns | Purpose |
| --- | --- | --- |
| `get_alarm_channel_info()` | `CameraDeviceAlarmChannelInfo` | Alarm channels. |
| `get_alarm_input_info(channel_id=-1)` | `CameraDeviceAlarmInputInfo` | Inputs; `-1` requests all channels. |
| `get_alarm_detail_info(alarm_type=...)` | `CameraDeviceAlarmDetailInfo` | Detail settings; requires the native integer alarm type. |
| `get_alarm_status_info()` | `CameraDeviceAlarmStatusInfo` | Current alarm state. |
| `get_alarm_motion_detection_info(channel_id=1)` | `CameraDeviceAlarmMotionDetectionInfo` | Motion alarm settings. |
| `get_alarm_video_lost_info(channel_id=1)` | `CameraDeviceAlarmVideoLostInfo` | Video-lost alarm settings. |
| `get_alarm_video_shelter_info(channel_id=1)` | `CameraDeviceAlarmVideoShelterInfo` | Video-shelter alarm settings. |
| `get_motion_detection_info()` | `CameraDeviceMotionDetectionInfo` | Device motion-detection settings. |
| `get_human_trace_info()` | `CameraDeviceHumanTraceInfo` | Human-trace settings. |
| `get_move_detection_info()` | `CameraDeviceMoveDetectionInfo` | Move-detection settings. |
| `get_alarm_motion_detection_schedule(channel_id=1)` | `CameraDeviceAlarmScheduleInfo` | Motion alarm schedule. |
| `get_alarm_video_lost_schedule(channel_id=1)` | `CameraDeviceAlarmScheduleInfo` | Video-lost schedule. |
| `get_alarm_video_shelter_schedule(channel_id=1)` | `CameraDeviceAlarmScheduleInfo` | Video-shelter schedule. |
| `get_alarm_input_schedule(channel_id=1)` | `CameraDeviceAlarmScheduleInfo` | Alarm-input schedule. |

### Accessories And Device Features

| Method | Returns | Purpose |
| --- | --- | --- |
| `get_device_attachment_info()` | `CameraDeviceAttachmentInfo` | Attached channels, locks, elevators, and switches. |
| `get_ptz_state()` | `CameraDevicePtzStateInfo` | PTZ state; does not move the camera. |
| `get_ptz_presets()` | `CameraDevicePtzPresetInfo` | Existing presets; does not select one. |
| `get_smart_light_info(room=1)` | `CameraDeviceSmartLightInfo` | Smart-light state for a room. |
| `get_sound_light_info(channel_id=1)` | `CameraDeviceSoundLightInfo` | Sound/light alarm settings. |
| `get_audio_volume_info()` | `CameraDeviceAudioVolumeInfo` | Volume settings/ranges. |
| `get_audio_session_info()` | `CameraDeviceAudioSessionInfo` | Audio session metadata; does not start talkback. |
| `get_hardware_info()` | `CameraDeviceHardwareInfo` | Hardware information. |
| `get_light_info()` | `CameraDeviceLightInfo` | Light settings. |
| `get_babysitter_state_info()` | `CameraDeviceBabysitterStateInfo` | Babysitter feature state. |
| `get_pir_config_info()` | `CameraDevicePirConfigInfo` | PIR configuration/schedule. |
| `get_third_party_push_info()` | `CameraDeviceThirdPartyPushInfo` | Existing push settings; does not register push. |
| `get_smart_switch_info()` | `CameraDeviceSmartSwitchInfo` | Switch state/settings. |
| `get_lock_status_info()` | `CameraDeviceLockStatusInfo` | Lock status/settings; does not unlock. |
| `get_floodlight_switch_info()` | `CameraDeviceFloodlightSwitchInfo` | Floodlight state. |
| `get_floodlight_schedule_info()` | `CameraDeviceFloodlightScheduleInfo` | Floodlight schedule. |
| `get_city_coordinate_info()` | `CameraDeviceCityCoordinateInfo` | City/coordinate settings; potentially sensitive. |
| `get_voice_message_info()` | `CameraDeviceVoiceMessageInfo` | Voice-message/file metadata. |

### Upgrade Information

| Method | Returns | Purpose |
| --- | --- | --- |
| `get_upgrade_version_info()` | `CameraDeviceUpgradeVersionInfo` | Available version information. |
| `get_upgrade_status_info()` | `CameraDeviceUpgradeStatusInfo` | Upgrade status. |
| `get_upgrade_process_info()` | `CameraDeviceUpgradeProcessInfo` | Progress information. |

These are queries, not firmware-update commands.

## Archive Queries

[List recordings](archive-api.md#archive-queries) with local CGI auth. For
terminal use, see the [archive CLI](archive-cli.md).

### Local Archive Observations

[Watch new entries](archive-api.md#local-archive-observations) with a fixed
device-clock window. Archive additions are not confirmed calls.

### Archive Downloads And Metadata

Use the experimental [Python download API](archive-api.md#archive-downloads-and-metadata)
to retrieve a recording from the local device with its saved key/auth pair.

## Door Control

| Method | Returns | Purpose |
| --- | --- | --- |
| `open_door(...)` | `CameraDoorOpenResult` | Send one local `set.device.opendoor` command. |

Configure `CAMERA_DEVICE_HOST`, `AUTH_CODE`, and the separate `UNLOCK_PASSWORD`.
Default `password_mode="auto"` uses capability 24 (`TYPE_ENCRYPY_SHA256`),
matching the original client. A set flag selects vendor password encoding;
a clear flag sends the opening password unchanged. CGI header authentication
continues to encode `AUTH_CODE` in both modes.

| Argument | Default and meaning |
| --- | --- |
| `channel` | `None`; use the camera channel, sent as native `door`. |
| `lock_number` | `1`; positive lock/relay number. |
| `unlock_password` | `None`; use the camera's opening password. Accepts plain text or a vendor-encoded value. |
| `password_mode` | `"auto"`; cached capability or, in explicit cloud mode only, a read-only cloud metadata lookup. Explicit `"plain"` / `"sha256"` skips that lookup. |
| `port`, `scheme` | `80`, `"http"`; local CGI address, not native port `34567`. |
| `auth_code` | `None`; use the camera's CGI authentication code. |
| `verify_tls` | `None`; follow camera configuration for HTTPS CGI. |
| `debug` | `False`; request redacted DEBUG exchange logging. |

**The following example sends a real opening command:**

```python
from quii_helper import Camera, load_config

camera = Camera(config=load_config(), connection_mode="cloud")
result = camera.open_door(lock_number=1, password_mode="auto")
print(result.accepted, result.error, result.message)
```

`accepted=True` requires an explicit numeric `<error>0</error>` response.
It means the device acknowledged the command, not that the door physically
moved. `accepted` and `success` agree. The existing `message` still describes
the acknowledgement; `error_info` is only set for a nonzero device code.

Unknown capability in `auto` mode raises `ConfigurationError` **before** an
opening command. The example permits the cloud capability query deliberately;
it does not start a preview. A default LAN-only Camera never performs that
lookup and needs known capability or a verified explicit password mode.
Choose an explicit mode only after verifying the device's
requirements. There is no automatic retry, redirect, alternate-format attempt,
or cloud IoT unlock fallback. After transport/response failure, the physical
outcome can be unknown: do not retry automatically.

On Tantos Marilyn Wi-Fi s, the user confirmed physical opening in `auto`
mode with capability 24 enabled. This does not validate the plain-password
path or all firmware; see [Compatibility](../COMPATIBILITY.md).

### Async Applications

Use a thread adapter when embedding synchronous calls in an async service:

```python
import asyncio

from quii_helper import Camera, CameraDoorOpenResult


async def open_configured_door(camera: Camera) -> CameraDoorOpenResult:
    return await asyncio.to_thread(camera.open_door, password_mode="sha256")
```

Calling this function sends a real command. Cancelling its await does not
stop an already running thread; a caller timeout must not trigger an unlock
retry. Authentication, operation deduplication, and access policy belong to
the embedding service, not this transport library.

## Error Codes

Exceptions and firmware rejection are different outcomes:

| Exception/result | Meaning |
| --- | --- |
| `ConfigurationError` | Missing/invalid configuration; also a `ValueError`. Some argument validators raise plain `ValueError`. |
| `AssetMissingError` | Missing/incompatible required asset; also a `FileNotFoundError`. |
| `QuiiConnectionError` | Cloud/device transport, malformed response, or terminal receive failure; also an `OSError`. |
| `CameraCaptureError` | Requested media artifact could not be produced. |
| `MediaRenderError` | Rendering failed; subclass of `CameraCaptureError`. |
| `AudioDeviceError` | Explicit computer conversation could not initialize or maintain microphone/speaker I/O; no automatic retry. |
| Nonzero response `error` | The device answered but rejected/does not support that command. Inspect the response instead of assuming an exception. |

`QuiiHelperError` is the common domain base class; not every low-level Python
or argument error is normalized into it. Do not hide programming errors with
unconditional retry loops. Unlock failures require the special caution above.

`result.error` keeps the original integer code, not an SDK equivalent.
For a nonzero code, `result.error_info` gives you a printable description.
For example, with a configured `camera`:

```python
result = camera.get_wifi_list()
error = result.error_info
if error is not None:
    print(error)
else:
    print(len(result.networks))
```

For `<error>-8</error>` this prints `[-8] Account is inactive.`
The immutable `DeviceErrorInfo` object (import it from `quii_helper`) also
exposes three fields:

| Field | Example | Meaning |
| --- | --- | --- |
| `error.code` | `-8` | Same integer as `result.error`. |
| `error.name` | `CGI_ERROR_ACCOUNT_INACTIVE` | Command-specific symbolic name. |
| `error.message` | `Account is inactive.` | English description without the raw response. |

The same code can mean different things for different commands: `-4` is
`CGI_ERROR_PASSWORD` in a regular CGI response but `FAIL_DEVICE_BUSY` for
`open_door()`. Unknown codes keep their number and return `UNKNOWN_DEVICE_ERROR`
and `Unknown device error.` instead of guessing a meaning.

`success` and `error_info` are read-only properties, not new fields in
`dataclasses.asdict(result)`. When `result.error == 0`, `error_info` is `None`.
Use `result.success` to check the whole operation, because two results have
additional requirements:

- [Archive lists](archive-api.md) must also be complete (`completed=True`).
- IoT command support requires both the outer cloud `result` and the inner
  `error` to be zero. `error_info` describes only the inner code;
  it has no verified mapping to CGI names.

Report the command, error code and name, not the raw response or credentials.
See [Troubleshooting](setup.md#troubleshooting) for common setup failures.

## Application Entry Point

Bundled examples require a checkout or extracted source distribution, run
from its root after installation/configuration.

**Already saved `data/stream_credentials.json` with `bootstrap`?** Use
`python -m examples.lan_rtsp` for playback. For a JPEG or MP4, [load the saved
pair](#stream-key-bootstrap-and-persistence) and call `camera.snapshot()` or
`camera.save_video(15)`. The three environment-based examples below do not
load that file.

| Command | Effect |
| --- | --- |
| `python -m examples.discover_env_values` | Service discovery; prints candidate cloud settings. |
| `python -m examples.call_events` | Experimental: read one cloud history page; may create an alarm reader session. |
| `python -m examples.watch_call_events` | Experimental: poll the first cloud history page every five seconds for up to three minutes; baseline and in-memory deduplication, no door commands. |
| `python -m examples.watch_archive_events` | Reuse the saved JSON for CGI auth, ask for the monitor's current time, then poll `CAMERA_CHANNEL` every five seconds for three minutes. Requires the LAN host and device-side saving; no cloud, downloads, preview or door commands. |
| `python -m examples.snapshot` | Capture one JPEG. LAN requires `STREAM_KEY` and `AUTH_CODE` in the environment or `.env`. |
| `python -m examples.save_video` | Record a 30-second window by default. LAN requires `STREAM_KEY` and `AUTH_CODE` in the environment or `.env`. |
| `python -m examples.serve_rtsp` | Serve RTSP on localhost port `8554`. LAN requires `STREAM_KEY` and `AUTH_CODE` in the environment or `.env`. |
| `python -m examples.cloud_key_rtsp` | Explicit cloud login/key fetch, save/reload `data/stream_credentials.json`, then serve LAN-only RTSP. Each run contacts cloud first. |
| `python -m examples.lan_rtsp` | Load `data/stream_credentials.json` and serve LAN-only RTSP; never fetch or renew a key, even if cloud settings are present. |
| `python -m examples.lan_rtsp_clip` | Offer LAN RTSP, buffer up to 10 seconds, then record a video-only clip on Enter using the same preview. Requires FFmpeg. |
| `python -m examples.listen_audio` | Experimental: inspect ten encoded LAN audio frames using the saved credentials; metadata only, no playback or talkback. |
| `python -m examples.talk` | Experimental active talk: start preview of `CAMERA_CHANNEL`, then send user-provided `data/talk.wav` through generic talk 65535. Not read-only; no microphone or door command. |
| `python -m examples.converse` | Experimental shared-preview RTSP plus explicit PC conversation. Enter starts/stops talk; video continues afterwards. Requires saved LAN credentials and the `audio` extra; `--list-devices` only enumerates names. |
| `python -m examples.open_door` | Print capability 24 and send a **real opening command** in auto mode. |

The installed entry point `python -m quii_helper.main` serves RTSP with
audio until `Ctrl+C`, without opening a door. It honors the configured mode,
`CAMERA_CHANNEL`, `CAMERA_STREAM` and `TLS_VERIFY` (default `true`).
In LAN mode it uses `STREAM_KEY` / `AUTH_CODE`, not a saved JSON file.
For saved-file starts use `quii-helper rtsp --credentials FILE` or
`examples.lan_rtsp`.
