# Setup

<a id="setup-and-apk-extraction"></a>

[Documentation](README.md) | [Archive CLI](archive-cli.md) | [API Reference](api.md) |
[Compatibility](../COMPATIBILITY.md)

LAN playback needs the camera IP and a saved stream key/auth pair. To acquire
that pair through cloud, you also need account/app settings from your device
and the original Android app. Use only software and devices you are authorized
to inspect.

| Starting point | Next step |
| --- | --- |
| No saved credentials | [Collect the ten settings](#first-run-fetch-and-save), then [run bootstrap](#cloud-bootstrap-command) once. |
| Saved JSON for this camera | [Set your LAN address](#later-runs-load-and-view-locally), run [doctor](#offline-lan-check), then [watch in VLC](#lan-rtsp-from-the-command-line). |
| Only a local auth code | [List recordings](archive-cli.md) or [watch archive entries](#local-archive-observations). No cloud account needed. |
| Missing app or region values | [Find app settings and assets](app-settings.md). Skip this for saved-key LAN use. |

## Contents

- [Install from PyPI](#using-an-installed-package) or [use a checkout](#using-a-checkout).
- [Check LAN settings offline](#offline-lan-check).
- [Measure a short LAN preview](#lan-stream-probe).
- [Watch LAN RTSP from the command line](#lan-rtsp-from-the-command-line).
- [Choose the inputs for your operation](#what-your-operation-needs).
- [Get a stream key and reuse it locally](#stream-key-bootstrap-and-local-reuse).
- [Fetch/save a key from the CLI](#cloud-bootstrap-command), as an explicit cloud operation.
- [Extract assets](app-settings.md#required-assets) and [find APK constants](app-settings.md#finding-apk-constants).
- [Fill environment settings](#environment-settings) and [discover cloud values](app-settings.md#discovering-cloud-values).
- [Run a first check](#first-read-only-check) and [install FFmpeg](#media-prerequisites).
- [Read or poll cloud call history](#cloud-call-history), without a stream key.
- [Observe local archive pictures/videos](#local-archive-observations), without cloud queries.
- [Handle TLS failures](#cloud-region-and-auth-url), [ARM64](#installing-on-linux-arm64), and [other errors](#troubleshooting).

## Using An Installed Package

Use Python **3.10 or newer**. Install the latest final release from
[PyPI](https://pypi.org/project/quii-helper/).

Create an application directory and a virtual environment. On Windows:

```powershell
mkdir my-camera-app
cd my-camera-app
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install quii-helper
```

On Linux/macOS, activate the environment with `source .venv/bin/activate`
instead. Check platform restrictions in [Compatibility](../COMPATIBILITY.md).
Use `python -m pip install --upgrade quii-helper` to upgrade an existing
installation; no `--pre` is needed for final releases.
If you already have a saved key, follow the
[upgrade checklist](stability.md#upgrade-checklist) instead of running
bootstrap again. Check the installed version with `python -m pip show quii-helper`.

For explicit computer microphone/headphones conversation, install the optional
audio dependency:

```shell
python -m pip install "quii-helper[audio]"
```

Normal snapshot, recording, RTSP and caller-supplied PCM talk do not need this
extra. See [computer conversation](audio.md#computer-conversation-experimental).

The wheel installs `quii_helper`, not `examples/`, `docs/`, or `.env.example`.
Choose [what your operation needs](#what-your-operation-needs) before creating
`.env`. For video, use the [first-run cloud block](#first-run-fetch-and-save)
or, with a saved key, the [later LAN-only block](#later-runs-load-and-view-locally).
For [cloud history](#cloud-call-history) or [local archive metadata](#local-archive-observations),
follow that feature's separate setup instead; neither needs a stream key.
The full [environment template](https://github.com/xaer981/quii-helper/blob/main/.env.example)
also covers other operations; not every setting is needed for playback.
For a pinned version, use the template at its matching Git tag.
Do not edit `site-packages`.

## Offline LAN Check

The package installs the `quii-helper` command. From your
application directory, run `doctor` to validate the LAN preview configuration
without starting a preview:

```shell
quii-helper doctor
```

It reads the current directory's `.env` and process environment using the
same [per-name precedence](#environment-settings) as `load_config()`. The
`doctor`, `probe` and `rtsp` commands parse the full configuration, including
unused `.env` settings. Leave unused cloud settings blank rather than putting
placeholders in numeric or boolean fields. None needs cloud credentials.

Use `STREAM_KEY` and `AUTH_CODE` from those settings, or explicitly select a
saved key/auth JSON file:

```shell
quii-helper doctor --credentials data/stream_credentials.json
```

An explicit JSON file overrides the configured key/auth pair. For `doctor`,
`probe`, `rtsp` and both archive commands, a configured `DEVICE_ID` must match the
file. Otherwise the file supplies the ID. A missing, invalid or mismatched
file stops the command before network access; there is no fallback.
`doctor` requires LAN mode and an explicit numeric IP, but cannot verify
which device is at that address. On failure
it shows the first blocking setting, its source and how to fix it. For example:

```text
LAN configuration: FAIL. CAMERA_DEVICE_HOST (.env): Set CAMERA_DEVICE_HOST to the camera's numeric IP address.
```

If the source is the process environment, fix or unset that variable before
retrying; editing `.env` alone won't override it. For errors in saved JSON,
check that you selected a valid file written by `CameraStreamCredentials.save()`.
No configuration values or credential paths are displayed.

Exit code `0` means the effective LAN settings passed offline validation;
`1` means they could not be loaded or validated. FFmpeg on `PATH` and the
presence of `miniaudio` are informational; neither is required for LAN RTSP.
The command does not execute FFmpeg, open audio devices, create files, or
contact the camera/cloud. It cannot confirm reachability or credential
acceptance by the device.

## LAN Stream Probe

Use `probe` when `doctor` passes but you need to know what the camera actually
sends. **This opens one live LAN preview**, not an offline check. Stop other
viewers first and avoid active calls: a preview can occupy the panel.
Use the [same LAN settings](#later-runs-load-and-view-locally) as for RTSP.
Closing VLC alone does not stop the RTSP server or its camera connection.
If you started the server in a terminal, stop it with Ctrl+C before probing.

In Python, [`camera.probe()`](api.md#lan-stream-probe) returns the same
measurements as a typed result. If your application is already serving RTSP,
keep it running and read [`session.stats`](api.md#live-session-statistics)
on the existing handle instead.

```shell
quii-helper probe --credentials data/stream_credentials.json
```

By default the command observes 10 seconds after sending play. Change this
with `--seconds N` (1 to 60 whole seconds). Connection and setup time is extra,
with a timeout of at most 8 seconds per startup I/O operation. Omit `--credentials` if
`STREAM_KEY` and `AUTH_CODE` are already configured. There is no retry,
cloud login, key renewal, RTSP listener, FFmpeg, microphone, talk or door
command. No media files are created. Ctrl+C closes the connection.

**Why two FPS values?** Both measure complete video frames arriving at the
client, not the nominal rate in the header. For example, a camera can take
four seconds to start and then deliver 20 FPS. In a ten-second probe that
gives about 12 measured FPS but 20 stream FPS.

| Output | JSON field | How to read it |
| --- | --- | --- |
| Measured FPS | `video.measured_fps` | Frames divided by the full window in seconds. Includes the wait for the first frame and any stall at the end. |
| Stream FPS | `video.stream_fps` | Frame intervals (`frames - 1`) divided by seconds between the first and last frames. Includes pauses between them. Use this to compare running streams. |

Stream FPS is `N/A` (`null` in JSON) if fewer than two frames arrive or
all arrive at the same instant. Rates use unrounded arrival times. For
short or bursty samples, try a longer window and check the gap counts.
See the [Tantos comparison](../COMPATIBILITY.md#tantos-lan-stream-probe).

**Is the picture too narrow?** The camera's reported frame size
(`video.width`, `video.height`) is not necessarily its display size.
For example, a 960x1080 H.264 frame can have pixels twice as wide as they
are tall. The report then shows:

```text
  SAR: 2:1 | DAR: 16:9 | Display: 1920x1080
```

| Output | JSON field under `video` | Meaning |
| --- | --- | --- |
| SAR | `sample_aspect_ratio` | Width to height of one pixel. `1:1` means square pixels. |
| DAR | `display_aspect_ratio` | Aspect ratio of the whole picture, accounting for SAR. |
| Display | `display_width`, `display_height` | Estimated square-pixel size at the original height, not extra camera detail. |

These four fields are `N/A` (`null` in JSON) if there is no usable H.264
aspect information, including H.265, missing or conflicting frame sizes
and [out-of-bounds dimensions](api.md#jpeg-proportions). The probe never
assumes a 16:9 display. If a viewer ignores SAR, try
[`square_pixels=True` for JPEGs](api.md#jpeg-proportions).

**Other measurements:**

- **Video:** the last reported codec and last nonzero frame dimensions.
  Receiving frames does not prove that a player can decode them.
- **Audio:** `not_observed` means no complete audio frames arrived during this
  window, not that the camera lacks a microphone. `supported` means the frames
  match the [G.711 playback profile](audio.md#incoming-channel-count), not
  that sound was audible. `unsupported` means another format arrived;
  `invalid` means unusable metadata and `mixed` means more than one of these
  outcomes. Format fields describe the last audio frame. At 8000 Hz, G.711
  with a raw channel count of zero is treated as mono (effective count 1).
- **Audio format changed** (`audio.format_changed` in JSON) warns when the
  codec, sample rate or effective channel count changed between valid frames.
  For example, switching from G.711 A-law to mu-law can interrupt RTSP or
  leave an MP4 without sound even if both formats are `supported`. Going from
  0 to 1 raw channels in the same 8 kHz G.711 stream is still mono. Invalid
  frames are skipped for this comparison. With fewer than two valid frames
  the flag is `false`: no change was observed.
- **Timing:** first and last arrivals are relative to play, not the camera
  clock. Each track counts gaps of at least one second between complete frames
  or from its final frame to the end. `max_gap_seconds` includes shorter
  intervals too. The initial wait is separate. A gap does not prove packet loss.

**For a support request**, run this instead of the first command:

```shell
quii-helper probe --credentials data/stream_credentials.json --seconds 15 --json
```

Review and share only the JSON printed to stdout, **never the input JSON**.
The report excludes addresses, device IDs, credentials, paths, raw errors,
camera timestamps and media. It includes `schema_version: 1` and `status`.
Completed windows also include the selected `channel`, `stream`, `seconds`
and the `video` and `audio` measurements.

| Exit | Status | Meaning |
| --- | --- | --- |
| 0 | `ok` | At least one complete video frame arrived. Check audio separately. |
| 1 | `no_video` | Window finished without video. Check channel, stream and saved pair. |
| 1 | `configuration_error` | No connection attempted. Run `doctor` with the same credentials. |
| 1 | `connect_failed` | TCP connection failed. Check the LAN address and port. |
| 1 | `rejected` | The device explicitly refused setup or play. Check the saved pair and stream selection. |
| 1 | `transport_error` | Setup or a keepalive send timed out, or the connection broke. No partial report is returned. |
| 1 | `preview_failed` | Preview processing failed. Check credentials and protocol compatibility. |
| 2 | No report | Invalid arguments. See `quii-helper probe --help`. |
| 130 | `interrupted` | Interrupted during preview. |

## LAN RTSP From The Command Line

Run from your application directory after [saving a key/auth pair](#stream-key-bootstrap-and-local-reuse).
Set `CAMERA_DEVICE_HOST` to the camera's local IP, then run:

```shell
quii-helper rtsp --credentials data/stream_credentials.json
```

If `STREAM_KEY` and `AUTH_CODE` are already configured, run `quii-helper rtsp`
without `--credentials`. The command checks settings before connecting, so a
separate `doctor` run is not required. It only connects directly to the camera:
no cloud login, key refresh, FFmpeg, or microphone access.

On the same machine, open the printed `rtsp://127.0.0.1:8554/live` URL in VLC
after the command reports that the stream is ready. Use `--port 8555` if the
local RTSP port is occupied; this does not change the camera's
`CAMERA_STREAM_PORT`. Ctrl+C
closes the session. The CLI serves video only and listens on loopback only.
For optional audio or a trusted LAN bind, use the [Python API](api.md#rtsp-streaming).
RTSP has no authentication or TLS; never expose it publicly.

The command gives the preview up to 45 seconds to publish an H.264 keyframe
with its decoder parameters available.
It reports a local listener error, a failed camera TCP connection, an explicit
setup/play rejection, or missing video separately. No video before the deadline
does not prove an expired key; also check the channel and stream selection.
Exit code `1` means a startup/stream failure, `2` means invalid CLI arguments,
and `130` means interrupted with Ctrl+C.

### Optional LAN RTSP Recovery

Add `--reconnect` to the command above to retry a lost or
stalled LAN preview after initial playback. It is off by default and never
renews the saved key.
Wait for `LAN RTSP reconnected`, then reopen the same URL if your player did
not reconnect. See [recovery limits](api.md#rtsp-streaming).

### Watch From Another Computer

If the command runs on a Raspberry Pi, `127.0.0.1` in its output refers to
the Pi, not your computer. Leave `quii-helper rtsp` running on the Pi. From
your computer, open an SSH tunnel (replace `user@raspberrypi` with your SSH
login and the Pi's hostname or IP):

```shell
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8554:127.0.0.1:8554 user@raspberrypi
```

Keep that terminal open. On your computer, open the stream in VLC using RTSP
over TCP, so video travels through the SSH tunnel:

```shell
vlc --rtsp-tcp rtsp://127.0.0.1:8554/live
```

If VLC is not on `PATH`, use its executable path. If you change the port on
the Pi, change the last `8554` in `-L` to match. If the port is busy on your
computer, change the first `8554` and the VLC URL. No RTSP port needs to be
exposed on the Pi or forwarded on the router.

## Using A Checkout

A checkout is needed for bundled examples and the discovery helper. This is
separate from installing the library into your own application:

```powershell
git clone https://github.com/xaer981/quii-helper.git
cd quii-helper
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
Copy-Item .env.example .env
```

On Linux/macOS, use `source .venv/bin/activate` and `cp .env.example .env`.
Run `python -m examples.<name>` from this checkout's root. The extracted source
distribution also contains examples; a wheel installation does not.
Contributor tooling is covered in [Contributing](../CONTRIBUTING.md).

## What Your Operation Needs

LAN-only is the default for capture and RTSP. It needs an explicit IP and a
saved key/auth pair, not APK assets or cloud account settings. Cloud queries,
key acquisition and cloud/P2P preview require `connection_mode="cloud"`.

| Operation | Inputs and prerequisites |
| --- | --- |
| LAN probe, snapshot, MP4, RTSP | Reachable `CAMERA_DEVICE_HOST`, TCP port `CAMERA_STREAM_PORT` (default `34567`), saved key/auth pair from JSON or `STREAM_KEY` / `AUTH_CODE`, and channel/stream. JPEG/MP4 also needs FFmpeg. |
| Experimental LAN `listen_audio()` | Same LAN IP/port/key/auth pair. Opens a separate receive-only preview; no local audio devices or FFmpeg. For sound in VLC, use `serve_rtsp(audio=True)` instead. |
| Experimental LAN `talk()` | Same local IP/port/key/auth pair and preview panel/stream. Opens preview first, waits for audio, then opens generic talk 65535. Both require supported G.711; no assets, cloud or FFmpeg. Outgoing PCM must be 8000 Hz mono signed PCM16 LE. This is an active operation. |
| Experimental LAN `session.start_talk_sender()` | [Send PCM during RTSP](audio.md#send-pcm-during-rtsp-experimental). Requires a ready LAN preview and outgoing G.711 support, not incoming audio, a local microphone or the `audio` extra. |
| Experimental computer conversation | LAN preview settings plus the optional `audio` extra, a microphone, headphones and OS audio permissions. Use `session.start_talk()` / `stop_talk()` on the handle from `serve_rtsp()` to share preview and keep video running after talk stops. No cloud or FFmpeg. See [computer conversation](audio.md#computer-conversation-experimental). |
| Archive downloads (experimental Python API) | Same LAN IP/port/key/auth pair plus an entry from local archive queries. JPEG needs no FFmpeg; H.264 MP4 export requires FFmpeg and a writable private `data_dir`. No live preview or cloud access. |
| Explicit cloud stream-key bootstrap | Cloud account, device id, app/region settings and auth URL. Shared validation also requires the service URL, but no discovery, P2P assets, FFmpeg or device connection is used. |
| Cloud/P2P snapshot, MP4, RTSP | Explicit cloud mode, cloud/app settings, device id, native assets, and a working preview connection. JPEG/MP4 also needs FFmpeg. |
| `get_device_info()` | Explicit cloud mode, cloud account/device and app settings. It does not start a media session or discover the LAN host. |
| `get_cloud_call_events()` / `get_call_events()` | Same experimental cloud history method; explicit cloud mode, cloud/app settings and service-discovery TLS assets; no LAN host or FFmpeg. |
| `watch_archive_events()` | LAN CGI host and local auth code; no cloud, stream key, native crypto asset or FFmpeg. Archive coverage depends on device saving settings and storage. |
| Local CGI inspection | Reachable `CAMERA_DEVICE_HOST` and `AUTH_CODE`; no implicit cloud login, APK assets, or FFmpeg. |
| `open_door()` with an explicit password mode | Local CGI settings and `UNLOCK_PASSWORD`; no cloud lookup, APK assets, or FFmpeg. |
| `open_door(password_mode="auto")` | Local door settings plus known capability 24. An uncached cloud lookup requires explicit cloud mode; LAN mode rejects unknown capability before sending. |
| LAN discovery | Access to the local network; no account login or opening command. |

Do not enter every credential just to perform a local-only query. Conversely,
cloud/P2P preview does not need `CAMERA_DEVICE_HOST`: it selects peers from
the cloud/P2P response. Local CGI methods require that host explicitly.

LAN supports AES-256/SHA256 with no separate media encryption. The key must
contain exactly 32 UTF-8 bytes; it is not hex/base64-decoded or padded. Use its
matching auth code, not the cloud account or door password.
Leave `live_play_payload="path"`, `live_inner=False`, and `live_newcn=False`
for LAN playback. Other values are cloud-path compatibility controls: LAN
warns through Python `UserWarning` and ignores them, so older examples keep
working. Panel/quality selection uses `channel` and `stream` instead.

## Stream-Key Bootstrap And Local Reuse

**Fetch explicitly, then reuse locally while the pair remains valid.** These
are separate steps; loading a file or connecting in LAN mode never fetches or
renews a key automatically.
Saved keys can stop working; no fixed lifetime is known. If a previously
working session receives no media, check reachability and the selected
port/panel/profile before explicitly repeating bootstrap. See
[saved-key observations](../COMPATIBILITY.md#saved-key-lifetime); a successful
TCP setup alone does not confirm that the device accepts the saved key.

If you already have `stream_credentials.json` for this camera, skip the cloud
setup and go directly to [later LAN-only runs](#later-runs-load-and-view-locally).
Run the snippets below from the application directory containing `.env`;
`data/stream_credentials.json` is relative to that directory.

### First Run: Fetch And Save

**All 10 variables below are required for cloud key acquisition.**

| Source | Variables |
| --- | --- |
| Mobile app login and device details | `CLOUD_ACCOUNT`, `CLOUD_PASSWORD`, `DEVICE_ID` |
| Generate once using the command below | `CLOUD_CLIENT_UUID` |
| [App-specific constants](app-settings.md#finding-apk-constants) | `CLOUD_SERVICE_URL`, `CAMERA_OEM`, `CAMERA_APP_ID`, `CAMERA_CLIENT_TYPE` |
| Original app region or [service discovery](app-settings.md#discovering-cloud-values) | `CLOUD_AUTH_URL`, `IP_REGION_ID` |

Put these in `.env`, replacing every placeholder before requesting the key:

```dotenv
CLOUD_ACCOUNT="<mobile-app-login>"
CLOUD_PASSWORD="<mobile-app-password>"
DEVICE_ID="<your-camera-device-id>"
CLOUD_CLIENT_UUID="<generate-once-with-command-below>"
CLOUD_AUTH_URL="https://auth.example.invalid/auth/user"
CLOUD_SERVICE_URL="https://discovery.example.invalid"
CAMERA_OEM="<oem-from-your-app>"
CAMERA_APP_ID=<numeric-app-id>
CAMERA_CLIENT_TYPE=<numeric-client-type>
IP_REGION_ID=<numeric-region-id>
```

Replace both `.invalid` example URLs with the final HTTPS endpoints for your
app and region. Do not include credentials, query strings or fragments.
`CAMERA_APP_ID`, `CAMERA_CLIENT_TYPE` and `IP_REGION_ID` must be positive
integers from your app/region, not the placeholder text or guessed defaults.
Generate `CLOUD_CLIENT_UUID` once, put the result in `.env`, and keep it:

```shell
python -c "import uuid; print(uuid.uuid4().hex)"
```

`CLOUD_AUTH_VERSION` is additionally needed for an app using a versioned auth
header; leave it empty only for the unversioned variant. `TLS_VERIFY` defaults
to `true`; use the [TLS guidance](#cloud-region-and-auth-url) for certificate
failures rather than disabling verification by default.

The bootstrap uses ordinary cloud login and `get-device-token`. With a known
auth URL and the complete settings above, it does not read APK assets or contact
the camera. `CLOUD_SERVICE_URL` is still required by shared validation, although
this operation does not send a discovery query. Discovery itself needs the
[TLS assets](app-settings.md#required-assets).

**Not needed for key acquisition:** `CAMERA_DEVICE_HOST`, channel/stream,
`AUTH_CODE`, `STREAM_KEY`, `UNLOCK_PASSWORD`, or FFmpeg. The cloud response
supplies the matching key/auth pair; no door command is involved.

#### Cloud Bootstrap Command

The installed `bootstrap` command needs no checkout or Python script.
From the application directory containing the complete
`.env`, run:

```shell
quii-helper bootstrap --output data/stream_credentials.json
```

Use `quii-helper --help` to list the installed commands. The
[Python API alternative](#python-bootstrap-alternative) works independently of the CLI.

`--output FILE` defaults to `data/stream_credentials.json`, relative to the
current working directory. The command explicitly selects cloud mode without
editing `CAMERA_CONNECTION_MODE`. It uses the existing login/device-token API,
does not discover services or contact the camera, and never starts preview,
talk or door control. It parses the full `.env`, including unused LAN fields;
keep unused numeric/boolean settings blank rather than using placeholders.

An existing destination stops the command **before cloud login**. To deliberately
fetch again and replace it, use:

```shell
quii-helper bootstrap --output data/stream_credentials.json --overwrite
```

Without `--overwrite`, publication also atomically refuses a file created by
another process during the cloud request. There is no automatic retry or
overwrite fallback. Symlink/directory targets and `.env` output filenames are
rejected before cloud login, including Windows aliases with trailing dots/spaces
or NTFS stream suffixes. `.env` and process settings are never rewritten. Missing
parent directories are created after configuration validation.

The command honors `TLS_VERIFY` (true by default), warns when it is explicitly
disabled, and never retries a failed certificate with verification disabled.
It reports setting names/sources or a safe cloud/save error, not secret values,
raw exceptions or the output path. Use the file selected by `--output` in later
`doctor --credentials FILE`, `probe --credentials FILE` or `rtsp --credentials FILE` commands.

Exit codes are `0` for saved credentials, `1` for configuration/cloud/save
failure, `2` for invalid command arguments and `130` for Ctrl+C. A successful
fetch is not a live-camera test. A save failure can happen after cloud login;
inspect the destination before fetching again. See
[TLS troubleshooting](#cloud-region-and-auth-url) for certificate failures.

The plaintext JSON has owner-only file permissions on Unix; on Windows,
protect the destination directory's ACL. Atomic no-overwrite publication
requires hard-link support on the destination filesystem. Unsupported
filesystems fail without falling back to unsafe replacement; choose another
private destination. Do not commit, share or attach the JSON to an issue.

#### Python Bootstrap Alternative

The existing library API works independently of CLI command availability.
Put this code in `app.py` in your application directory and run `python app.py`:

```python
from quii_helper import Camera, load_config

cloud_camera = Camera(config=load_config(), connection_mode="cloud")
credentials = cloud_camera.fetch_stream_credentials()
saved_path = credentials.save("data/stream_credentials.json")
print(saved_path)
```

This honors `TLS_VERIFY`, saves the matching pair without starting a preview,
and does not edit `.env` or open a door. Its `save()` default still replaces
the file when re-run; `save(path, overwrite=False)` opts into atomic refusal
instead. Reuse the saved file for normal playback. If fetching or saving fails,
resolve that error before proceeding to the LAN-only step.

### Later Runs: Load And View Locally

Keep the saved JSON for the intended camera. For playback, `.env` needs only
these local settings, with your camera's actual IP/channel/stream:

```dotenv
CAMERA_CONNECTION_MODE=lan
CAMERA_DEVICE_HOST=192.0.2.10
CAMERA_STREAM_PORT=34567
CAMERA_CHANNEL=1
CAMERA_STREAM=low
```

The TCP port defaults to `34567`, channel to `1`, and stream to `low` (`2`).
Choose the panel with `CAMERA_CHANNEL`, independently of quality:
`CAMERA_STREAM=high` selects the main stream (`1`), while `low` selects the
lower-bandwidth stream (`2`). Numeric ids, including other device-specific
profiles, remain supported. Actual resolution and profile availability depend
on firmware. You can remove cloud account/app settings
from this application's `.env`; valid values left there do not cause cloud
requests in LAN mode. `assets/` can also be absent. The JSON supplies device id,
stream key and auth code, so this example needs none of those values in `.env`.
If you also set `DEVICE_ID`, the CLI and `saved.lan_config(...)` require it
to match the file. Neither can tell whether the IP belongs to that device;
check it before connecting.

To watch video without writing Python, use the [LAN RTSP command](#lan-rtsp-from-the-command-line).
For Python integration, replace the cloud-fetch code in `app.py` with the
following and run `python app.py`. Do not keep the bootstrap call in this
script:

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

Open the printed URL in VLC on the same machine after `RTSP stream ready`.
Use `Ctrl+C` to stop. This phase never contacts cloud, even if cloud settings
remain in `.env`. Missing files, invalid keys and connection errors fail without
renewal or fallback.

**To capture from the same preview**, call `session.wait_ready()` inside the
`with` block, then choose an operation below **before** `session.wait()`.
Readiness means the stream is playable, not that any history has accumulated.

| Goal | What to call |
| --- | --- |
| [JPEG](api.md#snapshots-during-rtsp) | `session.snapshot()` for a file or `session.snapshot_bytes()` for bytes. |
| [MP4 from now](api.md#recording-during-rtsp) | `session.save_video(15)`. For sound, enable `audio=True` on `serve_rtsp()`. |
| MP4 including earlier footage | Start with `serve_rtsp(buffer_seconds=10)`. Let the preview run, then call `session.save_video(15, prebuffer_seconds=10)` when the event occurs. |

These calls need [FFmpeg](#media-prerequisites), not a connected viewer.
The [standalone methods](api.md#capture-methods) on `camera` open a separate
preview. Use them instead when you do not need an RTSP server.

If you already have the raw pair, you can set `AUTH_CODE` / `STREAM_KEY` in
`.env` and use `Camera(config=load_config())` without a JSON file. Keep
`CAMERA_CONNECTION_MODE=lan`; set `cloud` only to use cloud/P2P preview instead.

In a [checkout](#using-a-checkout), `python -m examples.cloud_key_rtsp` combines
bootstrap/save with RTSP. For later saved-file starts use
`python -m examples.lan_rtsp`. For a clip triggered by pressing Enter, use
`python -m examples.lan_rtsp_clip`. The `listen_audio`, `talk` and `converse`
examples also load the saved file. For LAN playback, `snapshot`, `save_video`
and `serve_rtsp` use `STREAM_KEY` / `AUTH_CODE` instead.
See [All Examples](api.md#application-entry-point).

The credential file is plaintext, not an encrypted vault. Keep it outside
version control in a private directory; Unix files use `0600`, while Windows
requires a restricted folder ACL. The file stores no cloud account password,
session or opening password. It also does not store/discover the current IP.
Do not use a file belonging to another device.

Saved-key LAN RTSP has maintainer validation on Tantos and community reports
for Vimar K40955 and Intelbras Allo wT7. [Community integrations](../README.md#used-by)
also report video on [Vimar K40960 and K42955](../COMPATIBILITY.md#vimar-view-door)
and video with incoming audio on [VIDOS M11W-X](../COMPATIBILITY.md#vidos-m11w-x).
The [wT7 integration](../COMPATIBILITY.md#ids9478aw-home-assistant-integration)
obtains credentials itself and applies audio and image workarounds. Check
[Compatibility](../COMPATIBILITY.md) before assuming the same setup works
with the standalone CLI. Audio on the K40955 remains unresolved.

The Tantos investigation also confirmed that an old key can stop working and
an explicitly fetched replacement can restore media. Maximum key lifetime,
reboot persistence and operation with the camera's own Internet access blocked
remain unknown; see [saved-key observations](../COMPATIBILITY.md#saved-key-lifetime).

## Required Assets

Saved-key LAN playback and bootstrap with known settings require no APK
files. For discovery, cloud history or cloud/P2P preview, check the
[asset list](app-settings.md#required-assets).

## Finding APK Constants

[Find the values in your app](app-settings.md#finding-apk-constants).
The installed CLI cannot infer them from the camera IP or account alone.

## Environment Settings

For a pip-installed application, create `.env` from the per-operation blocks
above. In a checkout, you can copy `.env.example` and fill only the settings
your operation needs. Keep one `.env` per application, outside `site-packages`
and out of version control.

**Precedence is per variable name.** A process value overrides the same
name in `.env`. The loader tries the primary name first, then its aliases.
For example, `CAMERA_CHANNEL=2` in `.env` wins over `VIDEO_PANEL=1` in the
process environment. Set `CAMERA_CHANNEL` in the process to override it.

### Cloud And Preview

The first **10** variables in this table are mandatory for stream-key bootstrap
and the shared cloud configuration. `CLOUD_AUTH_VERSION` is conditional on the
app's auth format. These are not prerequisites for saved-key LAN playback.
See [first-run setup](#first-run-fetch-and-save) for the complete `.env` block.

| Variable | Meaning |
| --- | --- |
| `CLOUD_ACCOUNT` | Your mobile-app account login. `CLOUD_USERNAME` is a legacy alias. |
| `CLOUD_PASSWORD` | Your mobile-app account password. |
| `DEVICE_ID` | The camera/intercom identifier for that account. |
| `CLOUD_CLIENT_UUID` | Stable per-install client identity; generate once as shown in [first-run setup](#first-run-fetch-and-save). |
| `CLOUD_SERVICE_URL` | Service-discovery base URL extracted from the app. |
| `CLOUD_AUTH_URL` | Region-specific auth endpoint; the helper can discover it. |
| `CAMERA_OEM` | App/OEM family identifier from the APK. |
| `CAMERA_APP_ID` | Numeric app identifier from the APK. |
| `CAMERA_CLIENT_TYPE` | Numeric client type from the APK. |
| `IP_REGION_ID` | Numeric cloud region id, returned by discovery. |
| `CLOUD_AUTH_VERSION` | Auth XML version required by that app build; default empty. |

### Local Access And Preferences

| Variable | Meaning and default |
| --- | --- |
| `CAMERA_CONNECTION_MODE` | `lan` by default; set `cloud` explicitly for cloud/P2P operations. |
| `CAMERA_STREAM_PORT` | Native direct LAN TCP port; default `34567`, separate from CGI HTTP/HTTPS. |
| `STREAM_KEY` | Saved 32-byte UTF-8 stream key for LAN TCP; treated as a secret. Never fetched or refreshed automatically. |
| `CAMERA_DEVICE_HOST` | Explicit IP for LAN TCP; LAN host/IP for local CGI queries and door control. No automatic cloud/P2P fallback. |
| `AUTH_CODE` | Authentication code for LAN TCP and local CGI; separate from cloud and door passwords. LAN TCP also accepts its already encoded value. |
| `UNLOCK_PASSWORD` | Separate opening password. Used only by explicit `open_door()` calls. |
| `DEVICE_PASSWORD` | Password for low-level development/probe helpers; not a `Camera` unlock setting. |
| `CAMERA_CHANNEL` | Video panel, archive CLI default and watcher example selector; `1`. Archive numbering can differ by firmware. |
| `CAMERA_STREAM` | Quality profile: `high` / `main` / `1` selects stream 1; `low` / `sub` / `2` selects stream 2 (default). Other positive numeric ids are device-specific. |
| `TLS_VERIFY` | Verify HTTPS certificates and the cloud/P2P MQTT broker hostname; `true`. |
| `LOG_LEVEL` | Standalone/example console level; `info`, or `debug` for diagnostics. |

For an explicit high/low selector in code, use
`Camera(config=load_config(), stream_quality="high")` or `"low"`.
Device support can differ. `stream` and `stream_quality` are
mutually exclusive overrides. Explicit Camera arguments override the loaded
configuration; the built-in `main.py` and media examples do not force a quality
profile. Keep a single `CAMERA_STREAM` variable, not a separate quality setting.

`load_config()` reads `.env` explicitly through python-dotenv's non-mutating
`dotenv_values()` reader.
`Camera()` alone uses process environment values, not `.env` files; a plain
`AutonomousConfig` reads neither. See [Library Configuration](api.md#library-configuration)
for precedence, paths, and embedding.

## Discovering Cloud Values

The optional [discovery helper](app-settings.md#discovering-cloud-values)
contacts the vendor service for the region and auth URL. Skip it if you
already know those values.

## First Read-Only Check

For a first **local** check, use the
[saved-key playback example](#later-runs-load-and-view-locally) above.

If you separately want to check **cloud metadata**, select
`connection_mode="cloud"` explicitly. This is not a prerequisite for a LAN
session with saved credentials. The default stays LAN-only even when cloud
account settings are present. See [Connection Modes](api.md#connection-modes).

Save this as `app.py` next to your configured `.env` and `assets/`:

```python
from pathlib import Path

from quii_helper import Camera, load_config

application_dir = Path(__file__).resolve().parent
camera = Camera(
    config=load_config(project_root=application_dir),
    connection_mode="cloud",
    data_dir=application_dir / "data",
)
info = camera.get_device_info()
print(info)
```

Run `python app.py`. This logs into the cloud and reads device metadata; it
does not start a preview or open the door. Sparse metadata may be normal for
the firmware. Local `get_product_info()` and similar methods need the separate
LAN host and `AUTH_CODE`; see [Local Methods](api.md#local-device-read-only-methods).

For cloud/P2P media, retain `connection_mode="cloud"`; for local playback,
construct a separate LAN Camera with the saved pair. These are real camera
operations, not offline installation checks. The dedicated `examples.open_door` script sends
a **real opening command** and must never be used as a read-only smoke test.

## Cloud Call History

`get_cloud_call_events()` reads the vendor cloud journal through an
[experimental API](stability.md#experimental-interfaces).
`get_call_events()` remains the same method for backward compatibility.
Neither reads local events.

This optional cloud feature is independent of LAN playback. It does not need
`CAMERA_DEVICE_HOST`, `STREAM_KEY`, `AUTH_CODE`, `UNLOCK_PASSWORD` or FFmpeg.

1. Fill the **10 cloud variables** in the
   [first-run configuration block](#first-run-fetch-and-save), using the
   account/app/region that works with your camera. Reuse that configuration,
   but skip the stream-key fetch/save commands if you only need history.
   Preserve `CLOUD_AUTH_VERSION` when required by your app.
2. Put `ca.pem`, `client.pem` and `client.txt` in `assets/`, following
   [Required Assets](app-settings.md#required-assets). The native `.so` is not needed here.
3. From a configured [checkout](#using-a-checkout), run one example:

```shell
python -m examples.call_events
```

This prints the first history page. For repeated checks:

```shell
python -m examples.watch_call_events
```

Both examples explicitly select `connection_mode="cloud"`; leave the default
LAN mode unchanged for other examples. They honor `TLS_VERIFY` from `.env`
(`true` by default); see [TLS troubleshooting](#cloud-region-and-auth-url)
if certificate verification fails.

The watcher checks the first 15 rows every five seconds for up to three minutes.
Its first successful read becomes the baseline; later unseen record ids print
once per run. Errors preserve that baseline, and Ctrl+C stops the watcher.
An in-flight query may finish after the three-minute observation window.
This is history polling, not a live subscription or a confirmed LAN-only ring
detector. Delayed records and bursts can be missed or observed late. No door
commands, media downloads, push registration or read-state changes are sent.
See [API details and limits](api.md#incoming-call-history-experimental).

## Local Archive Observations

This separate, read-only path watches new archive pictures/videos, not a
confirmed list of calls. It reads local `/tdkcgi` metadata with a LAN host and
auth code. No preview, stream key or cloud login is needed for the API itself.

**Already using `examples.lan_rtsp`?** Keep the same private
`data/stream_credentials.json` and `CAMERA_DEVICE_HOST` setting. The archive
example loads the file's `device_id` and `auth_code` explicitly; it does not
use the stream key, copy secrets into `.env`, or fetch/refresh anything.
It forces LAN mode even if cloud settings are also configured. Set
`CAMERA_CHANNEL=2` to request CGI channel 2 (default: 1). The monitor may
report a different channel in the records; the example prints it unchanged.
Run from the configured checkout root:

```shell
python -m examples.watch_archive_events
```

If the JSON is missing or invalid, the example stops without cloud fallback.
Only run the [explicit bootstrap](#first-run-fetch-and-save) if you choose to
obtain a new pair; it is not part of archive polling.

Enter the current monitor time as `YYYY-MM-DD HH:MM:SS`. This avoids assuming
that the computer/container and monitor share a timezone. The example watches
a narrow window from five minutes before that value to four minutes after it;
enter it promptly. The first complete poll batch becomes the baseline. Wait for
**Archive baseline ready**, then test; Ctrl+C stops. Polling is every five
seconds for three minutes, with no downloads, preview or door commands.
The library searches whole calendar days internally and filters back to this
fixed inclusive window, also across midnight. Do not round your requested end
to the end of the day. The page cap applies to each type's expanded day window.
The watcher delegates `file_type="all"` to `Camera.list_record_files()`, which
reads video then pictures and requires both searches to succeed and complete.
Invalid input prints a format hint and asks again; Ctrl+C also cancels the prompt.
The readiness message is an INFO log; use `LOG_LEVEL=info` (or `debug`) to
see it. The example uses local HTTP port 80, like `list_record_files()`.
For a device requiring HTTPS, call the API with `scheme="https", port=443`
and its appropriate trusted TLS configuration; the watcher never disables
certificate verification automatically.

**Have a local auth code but no saved JSON?** Use the library API directly
with these `.env` inputs and the [API example](archive-api.md#local-archive-observations):

```dotenv
CAMERA_DEVICE_HOST=192.0.2.10
AUTH_CODE=your-local-auth-code
```

Replace both placeholders. `AUTH_CODE` is the device CGI authentication value,
not `CLOUD_PASSWORD` or `UNLOCK_PASSWORD`. This path requires no JSON or stream
key. The bundled example above deliberately uses the saved JSON instead, so
its credential source matches the LAN RTSP example and is never chosen silently.

The device's **save picture/video on call** setting must already be enabled
for a call-related entry to appear. This code never changes it. The example's
`file_type="all"` performs two fresh searches per poll: `video`, then `picture`.
Both must succeed and complete; otherwise polling stops without a partial
batch. To use only one supported type, call the API with `file_type="video"`
or `"picture"`. The per-search page cap applies separately to each type.
Unavailable storage or disabled saving can make a call
invisible. On Tantos, a call video appeared after its 30-second recording ended,
and `manual` was also returned for a manual monitor recording. Photo-mode
timing is not yet tested. Errors stop observation rather than indicating no
event; see [API bounds and limitations](archive-api.md#local-archive-observations).

For a one-time local listing or a single-record download, use the
[archive CLI](archive-cli.md). It supports interactive selection
and JSON for scripts. Listing exports metadata without a stream key;
downloading requires a saved key/auth pair. Neither starts preview or contacts
cloud.

## Media Prerequisites

JPEG/MP4 rendering invokes the external **FFmpeg executable**. Install a build
from [FFmpeg](https://ffmpeg.org/download.html) or your Linux package manager,
put its executable directory on `PATH`, and restart the terminal/service if
needed. On Windows, that directory must contain `ffmpeg.exe`.

Check from the same environment that runs your application:

```shell
ffmpeg -version
```

Neither pip nor QUII Helper installs FFmpeg. RTSP playback, raw H.264, metadata
queries and door control do not need it. Standalone capture can retain raw
H.264 after a rendering failure. RTSP snapshots, `camera.snapshot_bytes()`
and `camera.snapshot(square_pixels=True)` use pipes. RTSP clip rendering
removes temporary files even on failure.

## Cloud Region And Auth URL

Use the auth endpoint selected by your app build/region. Decompiled traffic
may include `;jus_duplex=up`; the helper omits this suffix from its recommended
`.env` value. It is not required for the tested flow. Do not append it to every
service address or replace a discovery base URL with an auth endpoint.

Cloud HTTP clients require HTTPS and do not follow redirects, even with
`TLS_VERIFY=false`. Set `CLOUD_AUTH_URL` and `CLOUD_SERVICE_URL` to the
final URLs without embedded credentials, query strings or fragments.
This does not change the separate HTTP/HTTPS choice for local CGI.

For `CERTIFICATE_VERIFY_FAILED`, first check the system clock, vendor hostname,
and certificate files. If your vendor endpoint still needs an explicit bypass:

```python
from quii_helper import Camera, load_config

camera = Camera(
    config=load_config(), connection_mode="cloud", tls_verify=False
)
```

The configuration class is **`AutonomousConfig`**, not `AnonymousConfig`;
its equivalent option is `AutonomousConfig(tls_verify=False, ...)`.
For installed CLI commands, examples and the discovery helper, opt in with
`TLS_VERIFY=false` in `.env`. The standalone `python -m quii_helper.main`
also honors this setting. In cloud/P2P preview, disabling verification skips
the MQTT broker hostname check but still requires a chain trusted by the
configured CA. There is no automatic insecure retry. Native LAN video
does not use HTTPS or MQTT.

**Disabling verification permits interception or spoofing of server responses.**
Keep verification enabled where possible, especially if cloud history informs
an access-control application. A per-camera override does not update `.env`.

## Installing On Linux ARM64

Use an ARM64-compatible Python environment and current pip. Prefer compatible
binary dependency wheels rather than copying Windows/x86 packages or building
native dependencies on a small device:

```shell
python -m pip install --only-binary=:all: quii-helper
python -m pip check
```

This fails explicitly if compatible wheels are unavailable for that platform.
For cloud/P2P, the separately extracted `.so` must still be the verified
**arm64-v8a** asset; supplied-key LAN playback does not read it.
The external PyPI `kcp` package is not needed. FFmpeg is separate.

Earlier ARM64 checks cover installation and mocked entrance-bot integration.
The LAN API was also tested on a physical Pi for capture,
RTSP, cloud bootstrap and saved-key reconnect. See the
[validation matrix](../COMPATIBILITY.md#validation-scope) for scope and limits;
these checks do not certify every PyPI build on ARM64.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `ModuleNotFoundError: quii_helper` | Activate the environment where the package was installed; use that interpreter's `python -m pip`. |
| `No module named examples` | Examples are checkout/source-distribution tools. Run `python -m examples.<name>` from that root, not a wheel-only application. |
| Missing app-specific configuration | Complete the cloud/app values, and pass `config=load_config()` if using `.env`. |
| `connection_mode='cloud'` required | LAN is the default. Select cloud explicitly only for bootstrap, cloud queries or the existing P2P preview. |
| Missing/invalid `STREAM_KEY` | Load a saved key/auth pair explicitly, or bootstrap it deliberately in cloud mode. LAN playback never fetches one for you. |
| Missing `data/stream_credentials.json` | Complete the [cloud setup](#first-run-fetch-and-save), then explicitly run `quii-helper bootstrap --output data/stream_credentials.json`, or select your existing saved file with `--credentials FILE`. No checkout or Python script is needed; LAN startup never creates or renews the pair. |
| `AssetMissingError` | Check `assets_dir`, required files, and the verified vHome ABI/table profile. Do not substitute an arbitrary `.so`. |
| `CERTIFICATE_VERIFY_FAILED` | Follow [TLS guidance](#cloud-region-and-auth-url); do not disable verification silently. |
| Missing `CAMERA_DEVICE_HOST` / `AUTH_CODE` | Supply local settings or the loaded key/auth pair. LAN TCP requires an IP, not a hostname; CGI has separate HTTP settings. |
| LAN crypto/SHA/media profile rejected | Only the verified AES-256/SHA256 profile without separate media encryption is supported; do not guess a different key or fall back silently. |
| Previously working LAN preview/talk times out without media | Check reachability, port and panel/profile. A successful setup does not validate the saved key; it may no longer be accepted. Explicitly bootstrap a fresh pair if needed, then load it into a new LAN Camera. No automatic cloud fallback. |
| Device `error=-1` with empty content | Often an unsupported/rejected firmware command. Inspect the raw response or profile status; do not assume every device implements every query. |
| Missing JPEG/MP4 | Check FFmpeg in the application's environment and inspect the capture error/summary and retained H.264. |
| VLC cannot connect | Wait for media readiness; check the bind host, server LAN IP, firewall, and producer error from `session.wait()`. |
| VLC stopped after a working LAN stream | With [recovery enabled](#optional-lan-rtsp-recovery), wait for `LAN RTSP reconnected` and reopen the same URL if playback does not resume. If recovery fails, check the LAN connection and the saved pair before explicitly refreshing it. |
| No console progress in library code | Logging is disabled by default. Enable it explicitly as described in [Logging](api.md#logging). |
| `AudioDeviceError` / no computer sound | Install the optional `audio` extra, check OS microphone permission and default devices; use `python -m examples.converse --list-devices`. Use headphones to avoid feedback. No audio device is required for normal capture/RTSP. |
| Empty or repeated call history | Use the [cloud history setup/examples](#cloud-call-history). History is not a live subscription; compare fresh pages against a baseline and do not infer a new ring from old rows. |

Collect `LOG_LEVEL=debug` diagnostics only when needed. Redact credentials,
tokens, device ids, IPs, and private media before sharing. Do not upload `.env`,
APK resources, or `assets/`; keep originals local rather than deleting them
as a troubleshooting step. See [Security](../SECURITY.md).
