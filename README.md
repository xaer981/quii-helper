<p align="center"><img src="https://raw.githubusercontent.com/xaer981/quii-helper/main/docs/images/readme-signal.svg" width="1080" alt="QUII Helper: make your intercom part of your code. Local media, explicit cloud access, one Python API."></p>

<h1 align="center">QUII Helper</h1>
<p align="center"><strong>Live video. Two-way audio. Your own integrations.</strong></p>
<p align="center">
  <a href="https://pypi.org/project/quii-helper/"><img src="https://img.shields.io/pypi/v/quii-helper?style=flat-square&amp;color=28785a" alt="PyPI version"></a>
  <a href="https://pypi.org/project/quii-helper/"><img src="https://img.shields.io/badge/Python-3.10%2B-35638c?style=flat-square" alt="Python 3.10 or newer"></a>
  <a href="https://github.com/xaer981/quii-helper/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-61746c?style=flat-square" alt="MIT license"></a>
  <a href="https://boosty.to/xaer981"><img src="https://img.shields.io/badge/Boosty-support-c97932?style=flat-square" alt="Support on Boosty"></a>
</p>
<p align="center"><a href="https://github.com/xaer981/quii-helper#get-started">Get started</a> &nbsp; / &nbsp; <a href="https://github.com/xaer981/quii-helper/blob/main/docs/archive-cli.md">Archive CLI</a> &nbsp; / &nbsp; <a href="https://github.com/xaer981/quii-helper/blob/main/COMPATIBILITY.md">Compatibility</a> &nbsp; / &nbsp; <a href="https://github.com/xaer981/quii-helper/blob/main/docs/README.md">Documentation</a></p>

A Python library and command-line tool for QUII / Qualvision cameras and
video intercoms. View and save media on your LAN without running the original
mobile app. Contact the vendor cloud explicitly to obtain a key or read call history.

<a id="features-"></a>

## One Camera, Several Possibilities

- **Watch and capture:** stream to VLC, take JPEG snapshots and record MP4
  clips from one preview. Optionally include a few seconds before an event.
  RTSP audio and recording history are off by default.
- **Listen and talk:** use a [computer headset](https://github.com/xaer981/quii-helper/blob/main/docs/audio.md#computer-conversation-experimental)
  or [send audio from your application](https://github.com/xaer981/quii-helper/blob/main/docs/audio.md#send-pcm-during-rtsp-experimental)
  without opening a second preview.
- **Browse and integrate:** list or download archived JPEG/MP4 in the terminal
  or from a script. The API also provides archive observation, device inspection,
  LAN discovery, cloud call history and explicit door control.

**Building an integration?** The [stable core](https://github.com/xaer981/quii-helper/blob/main/docs/stability.md#what-applications-can-rely-on)
includes RTSP and MP4 audio, local archive listing, documented CLI options and
versioned JSON files. Separate audio sessions, talk, cloud call history and the
Python archive download API are [experimental](https://github.com/xaer981/quii-helper/blob/main/docs/stability.md#experimental-interfaces).
See [who uses QUII Helper](https://github.com/xaer981/quii-helper#used-by) for Home Assistant and Windows examples.

<a id="quick-start-"></a>

## Get Started

### 1 / Install

Use Python **3.10 or newer**, preferably in a virtual environment:

```shell
python -m pip install --upgrade quii-helper
```

Run `quii-helper --help` to see the installed commands. RTSP does not need
FFmpeg; JPEG snapshots and MP4 rendering do. See
[installation and optional dependencies](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#using-an-installed-package).

**Upgrading?** Keep your saved credentials and archive lists. You can
[check your LAN settings offline](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#offline-lan-check)
without requesting a new key. For cloud or capture settings, see the
[upgrade checklist](https://github.com/xaer981/quii-helper/blob/main/docs/stability.md#upgrade-checklist).

### 2 / Choose Your Scenario

| Goal | Start here |
| --- | --- |
| First time, no key yet | [Get a key through cloud](https://github.com/xaer981/quii-helper#get-your-first-key). You need your app account, device ID and app-specific settings. |
| Already have a saved key/auth pair | [Start a local stream](https://github.com/xaer981/quii-helper#3--start-a-local-stream). No cloud login or APK assets. |
| Check resolution, FPS or audio before streaming | Run [`quii-helper probe`](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#lan-stream-probe) or [`camera.probe()`](https://github.com/xaer981/quii-helper/blob/main/docs/api.md#lan-stream-probe). Both open a short LAN preview. |
| Diagnose a running RTSP stream in Python | Read [`session.stats`](https://github.com/xaer981/quii-helper/blob/main/docs/api.md#live-session-statistics) to check frame gaps and reconnects without starting another preview. |
| Take a snapshot or record a clip | [Live capture in Python](https://github.com/xaer981/quii-helper#live-capture-in-python). Reuse an active preview or capture once. |
| Browse or download saved files | [Archive CLI](https://github.com/xaer981/quii-helper/blob/main/docs/archive-cli.md). Listing needs local CGI auth; downloads also need the stream key. |
| Read incoming-call history | [Cloud history setup](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#cloud-call-history). No camera IP or stream key is needed. |
| Observe new archive entries | [Local archive setup](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#local-archive-observations). This is not a live call notification. |

<a id="3-first-run-cloud-setup-and-key-save"></a>

### Get Your First Key

**Cloud only.** Skip this section if you already have the pair for this camera.
Create a private `.env` in your application directory. Run all commands from
that directory, not from inside the installed package.

| Where to look | Required settings |
| --- | --- |
| Mobile app account and device details | `CLOUD_ACCOUNT`, `CLOUD_PASSWORD`, `DEVICE_ID` |
| Generate once on this computer | `CLOUD_CLIENT_UUID` |
| [App configuration](https://github.com/xaer981/quii-helper/blob/main/docs/app-settings.md#finding-apk-constants) | `CLOUD_SERVICE_URL`, `CAMERA_OEM`, `CAMERA_APP_ID`, `CAMERA_CLIENT_TYPE` |
| App region or [service discovery](https://github.com/xaer981/quii-helper/blob/main/docs/app-settings.md#discovering-cloud-values) | `CLOUD_AUTH_URL`, `IP_REGION_ID` |

Fill all **10 required variables** before requesting a key:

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

Replace every placeholder, including both example URLs. Use the final **HTTPS**
endpoints for your app and region, not redirect links. The last three values
must be positive integers. Generate `CLOUD_CLIENT_UUID` once, then keep it:

```shell
python -c "import uuid; print(uuid.uuid4().hex)"
```

If your app uses a versioned auth header, also set `CLOUD_AUTH_VERSION`.
With the settings known, bootstrap needs **no camera IP, APK assets, FFmpeg,
`AUTH_CODE` or `STREAM_KEY`**. It validates both URLs but contacts only the
auth endpoint. [TLS verification](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#cloud-region-and-auth-url)
is enabled by default.

```shell
quii-helper bootstrap --output data/stream_credentials.json
```

The command contacts cloud only when explicitly invoked. It refuses an
existing file **before cloud login**; deliberate replacement requires
`--overwrite`. It never starts preview or changes `.env`. See
[bootstrap options and errors](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#cloud-bootstrap-command).

<details>
<summary><strong>Get the key from Python instead</strong></summary>

```python
from quii_helper import Camera, load_config

cloud_camera = Camera(config=load_config(), connection_mode="cloud")
credentials = cloud_camera.fetch_stream_credentials()
credentials.save("data/stream_credentials.json")
```

Resolve any failure before proceeding. Re-running this Python code contacts cloud
again and replaces the file; it does not edit `.env`, start preview or open a
door. Keep this code out of normal LAN startup. The saved file is private.

</details>

<a id="4-later-runs-lan-only-playback"></a>
<a id="rtsp-streaming-"></a>

### 3 / Start A Local Stream

**LAN only.** Keep `data/stream_credentials.json` private. In the same
directory, create or update `.env` with the local settings below. Replace
the IP with the address of the matching camera. Cloud settings can be removed;
if `DEVICE_ID` is set, it must match the JSON.

```dotenv
CAMERA_CONNECTION_MODE=lan
CAMERA_DEVICE_HOST=192.0.2.10
CAMERA_STREAM_PORT=34567
CAMERA_CHANNEL=1
CAMERA_STREAM=low
```

Choose the panel with `CAMERA_CHANNEL` and quality with `CAMERA_STREAM`:
`high` selects the main stream (`1`), and `low` uses less bandwidth (`2`).
Actual resolution depends on firmware. From the same directory as `.env`:

```shell
quii-helper doctor --credentials data/stream_credentials.json
quii-helper rtsp --credentials data/stream_credentials.json
```

`doctor` checks configuration offline. Open the URL printed after
`RTSP stream ready` in VLC, then press Ctrl+C to stop. For another computer,
use an [SSH tunnel](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#watch-from-another-computer).
Add `--reconnect` to opt into
[recovery on the same RTSP URL](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#optional-lan-rtsp-recovery).

**Already streaming in Python?** Keep the stream running. Read
[`session.stats`](https://github.com/xaer981/quii-helper/blob/main/docs/api.md#live-session-statistics)
on the handle returned by `camera.serve_rtsp()`. If the picture freezes but
audio continues, check how long ago the last video frame arrived.

**Want a separate measurement?** Stop the RTSP server and other previews
first. Avoid active calls: a preview can occupy the panel. Unlike
`doctor`, [`probe`](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#lan-stream-probe)
opens one LAN preview for 10 seconds, then closes it. Compare **measured FPS**
over the full window with **stream FPS** between the first and last video
frames. If sound cuts out, check for an **Audio format changed** warning.
Add `--json` for a redacted report. Never share the credentials file.

```shell
quii-helper probe --credentials data/stream_credentials.json
```

<details>
<summary><strong>Use the Python API instead</strong></summary>

Run this from the same application directory. Keep the cloud bootstrap code
out of this script: this example forces LAN mode and reuses the saved pair.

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

Open the printed URL in VLC after `RTSP stream ready`. The context manager
closes the session on Ctrl+C, and `wait()` propagates background failures.
For a trusted LAN, the Python API can explicitly bind
`host="0.0.0.0"` and connect to the server's LAN IP, not `0.0.0.0`.

</details>

RTSP has **no authentication or TLS**: never expose the port publicly.
LAN playback never logs in to cloud or renews the saved key. If the key stops
working, check connectivity and settings before repeating bootstrap.

## Live Capture In Python

**Already streaming in Python?** Use the `session` from `camera.serve_rtsp()`
inside the `with` block, before `session.wait()`. Call `session.wait_ready()`
to wait for playable media. You can take a JPEG during a recording without
opening a second camera connection. For a one-off capture, use `camera` instead.

| Output | Active preview | Standalone (opens a preview) |
| --- | --- | --- |
| JPEG file | `session.snapshot()` | `camera.snapshot()` |
| JPEG bytes | `session.snapshot_bytes()` | `camera.snapshot_bytes()` |
| MP4 file | `session.save_video(15)` | `camera.save_video(15)` |

**JPEG looks squeezed?** If the H.264 stream declares non-square pixels,
try [`square_pixels=True`](https://github.com/xaer981/quii-helper/blob/main/docs/api.md#jpeg-proportions)
on either snapshot method. It affects just that JPEG, not RTSP or MP4.

**Want the seconds before an event?** Start the preview with `buffer_seconds=10`.
Once it has been running, call `session.save_video(15, prebuffer_seconds=10)`
at the trigger. This requests up to 10 seconds before the trigger and 15 after.
The [clip starts on a keyframe](https://github.com/xaer981/quii-helper/blob/main/docs/api.md#recording-during-rtsp),
so playback can be shorter.

JPEG and MP4 require FFmpeg. Files default to `./data/`. To include supported
audio in a session clip, enable `audio=True` on `serve_rtsp()`. Standalone
`camera.save_video()` includes supported audio automatically.

## Choose The Source

- **LAN:** live media, talk and archive downloads reuse a saved key/auth pair.
  Archive listing and observation use local CGI auth and do not need the key.
- **Vendor cloud:** explicitly use bootstrap to obtain a pair or the cloud
  API to read call history. Nothing switches to cloud automatically.
- **Door control:** the open command goes to the local device. To select
  the password format in auto mode, see the [capability requirements](https://github.com/xaer981/quii-helper/blob/main/docs/api.md#door-control).

`connection_mode="cloud"` selects cloud/P2P preview; it does not reroute
local CGI through cloud. LAN-only describes this client's traffic, not the
device's Internet access.

### Cloud Call History

`get_cloud_call_events()` reads incoming-call history from the vendor cloud.
It does not subscribe to live calls, register push notifications or mark
records read. See [setup, polling example and limits](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#cloud-call-history).

### Local Archive Observations

`watch_archive_events()` polls local metadata and emits new entries after its
first complete scan. Archival time bounds use the device's clock. See
[setup and limits](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#local-archive-observations)
or the [archive CLI](https://github.com/xaer981/quii-helper/blob/main/docs/archive-cli.md)
for one-time searches and downloads.

> Archive entries are **not confirmed calls**. Coverage depends on the device's
> picture/video-on-call setting and usable storage. `manual` can describe
> a ring recording or a manual monitor recording. Tested Tantos video appeared
> after recording ended; photo-on-call latency has not been tested.
> Do not open a door automatically based on archive entries alone.

## Start With An Example

The quick-start commands above work from the installed wheel. To run these
Python examples, use a configured checkout or extracted source distribution:

- **LAN playback:** `python -m examples.lan_rtsp` reuses a saved pair.
- **Cloud bootstrap + playback:** `python -m examples.cloud_key_rtsp` contacts
  cloud first on every run.
- **Call history:** `python -m examples.call_events` reads one cloud page;
  `python -m examples.watch_call_events` polls for updates.
- **Local archive additions:** `python -m examples.watch_archive_events`
  uses the saved file's CGI auth and requests `CAMERA_CHANNEL` (default `1`).

See [all examples](https://github.com/xaer981/quii-helper/blob/main/docs/api.md#application-entry-point),
including [shared-preview conversation](https://github.com/xaer981/quii-helper/blob/main/docs/audio.md#computer-conversation-experimental)
and [archive downloads from Python](https://github.com/xaer981/quii-helper/blob/main/docs/archive-api.md#archive-downloads-and-metadata).

<a id="compatibility-"></a>

## Tested In The Real World

- **Tantos Marilyn Wi-Fi s / vHome 2.2:** verified [simultaneous RTSP, JPEG and MP4 with sound](https://github.com/xaer981/quii-helper/blob/main/COMPATIBILITY.md#tantos-recording-during-rtsp)
  and [sending speech during video-only RTSP](https://github.com/xaer981/quii-helper/blob/main/COMPATIBILITY.md#tantos-pcm-during-video-only-rtsp)
  on Raspberry Pi ARM64. Also tested archived video, cloud history and explicit
  door opening.
- **Vimar K40955 / vEye Pro 1.9.4.0.2:** community-confirmed LAN RTSP;
  observed 352x288 / about 20 FPS, with unresolved audio. No blanket
  high-resolution/talk claim.
- **Vimar K40960 and K42955 / VIEW Door:** community integrations report
  live video. [K42955 results](https://github.com/xaer981/quii-helper/blob/main/COMPATIBILITY.md#vimar-view-door) vary by firmware and integration.
- **VIDOS M11W-X / VIDOS X:** one owner confirmed local RTSP video with
  G.711 audio through Home Assistant.
- **Intelbras Allo wT7 / Allo Plus:** community reports for IDS9478AW and
  IDS94B1W, with different operation coverage. Archive JPEG downloads on
  IDS94B1W use explicit `protocol="pipelined"` and additional credentials.

[Read exact models, firmware, workarounds and validation scope](https://github.com/xaer981/quii-helper/blob/main/COMPATIBILITY.md).
The header `Server: Qualvision -HTTPServer` and TCP port `34567` can help
identify related devices, but do not prove support. A working video stream
does not establish support for door control, talk or call history.
Physical computer duplex quality and Vimar audio/talk remain unverified.

## Used By

These community integrations use QUII Helper. Follow each project's setup
guide: some handle login themselves or require a specific package version.

| Device | Home Assistant integrations |
| --- | --- |
| Intelbras Allo wT7 | [homeassistant-allo-wt7](https://github.com/fdaneluzzi/homeassistant-allo-wt7) |
| VIDOS M11W-X | [ha-qvcloud](https://github.com/bartekc7/ha-qvcloud) |
| Vimar K40960 | [vimar-viewdoor-ha](https://github.com/skibuddy67/vimar-viewdoor-ha) |
| Vimar K42955 | [vimar-viewdoor-ha](https://github.com/skibuddy67/vimar-viewdoor-ha), [vimar-viewdoor](https://github.com/zepedropaixao/vimar-viewdoor), [ha-vimar-viewdoor](https://github.com/italo1983/ha-vimar-viewdoor) |

**Windows:** [Allo wT7 Viewer](https://github.com/LeonardodeSouzaFonseca/monitoramento-da-camera-do-Videoporteiro-Allo-wT7)
uses the package for live video without Home Assistant.

**Related project:** [ha-intelbras-allo](https://github.com/FidelisClayton/ha-intelbras-allo/blob/main/THIRD_PARTY_NOTICES.md)
adapted parts of the protocol in Go rather than using the Python package.

<a id="documentation-"></a>

## Make It Yours

[Setup](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md) / [API reference](https://github.com/xaer981/quii-helper/blob/main/docs/api.md) / [Changelog](https://github.com/xaer981/quii-helper/blob/main/CHANGELOG.md) / [Security](https://github.com/xaer981/quii-helper/blob/main/SECURITY.md) / [Contributing](https://github.com/xaer981/quii-helper/blob/main/CONTRIBUTING.md)

Built an integration or tried another device? [Share a report](https://github.com/xaer981/quii-helper/issues).
If the device rejects a command, share the code and name from
[`result.error_info`](https://github.com/xaer981/quii-helper/blob/main/docs/api.md#error-codes),
not the raw response or credentials.

See [API stability and upgrades](https://github.com/xaer981/quii-helper/blob/main/docs/stability.md)
before updating an integration. Device support depends on firmware.

<a id="safety-and-limitations-"></a>

### Safety And Limits

Keep credentials and private media out of reports and version control.
TLS verification stays enabled by default; follow [TLS troubleshooting](https://github.com/xaer981/quii-helper/blob/main/docs/setup.md#cloud-region-and-auth-url)
for vendor certificate issues. Do not run opening/talk commands as installation
tests: they have physical effects, and acceptance does not prove the outcome.
An uncertain opening command must not be retried automatically.
Review the [security policy](https://github.com/xaer981/quii-helper/blob/main/SECURITY.md)
before exposing an integration.

### Support The Project

**Free, open source, MIT.** [Support development on Boosty](https://boosty.to/xaer981)
if the project helps you. Donations are optional and do not purchase priority
or delivery dates. Bug reports and device testing are equally welcome.

<p align="center"><a href="https://github.com/xaer981"><img src="https://raw.githubusercontent.com/xaer981/xaer981/0aa64a3f8982d7dd0f90d5eaf2254ccc3d614994/main_cat.gif" alt="Animated cat" width="128" height="40"></a></p>
