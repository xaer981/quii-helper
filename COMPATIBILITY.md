# Compatibility

[Project Overview](README.md) | [Setup](docs/setup.md) | [API Reference](docs/api.md)

QUII Helper targets the QUII / Qualvision protocol family used by cameras and
video intercoms with apps such as **vHome 2.2**, **vEye Pro**, and **Allo Plus**.
Support for one device does not establish support for every product sharing
the protocol or app name. Maintainer tests and community reports are
distinguished below.

## Known Working Devices

| Device | App | Validation | Confirmed features and evidence |
| --- | --- | --- | --- |
| Tantos Marilyn Wi-Fi s | vHome 2.2 | Maintainer tested | [LAN stream probe](#tantos-lan-stream-probe), [live statistics and RTSP recovery](#tantos-live-session-statistics), standalone snapshots and MP4 capture, [JPEG snapshots](#tantos-snapshots-during-rtsp) and [MP4 clips with pre-event audio and video](#tantos-recording-during-rtsp) during RTSP, receive-only audio, [PCM during video-only RTSP](#tantos-pcm-during-video-only-rtsp), [shared-preview speech/reply](#tantos-lan-talk-speech-and-reply), archived video with sound, explicit door opening in `auto` mode, and cloud call history. Archived JPEG downloads remain unverified on Tantos. |
| Vimar K40955, firmware `V401R001B002` | vEye Pro 1.9.4.0.2 | Community verified, partial | Saved-key LAN RTSP through `lan_rtsp`, [reported by luigi-pi](https://github.com/xaer981/quii-helper/issues/5#issuecomment-6397243080). Video was observed at 352x288 / about 20 FPS; audio remains unresolved. |
| Vimar K40960 (Elvox 40960) | VIEW Door | Community integration | [Live video in Home Assistant](#vimar-view-door). Firmware not reported. |
| Vimar K42955 | VIEW Door | Community integrations | [Live video on three firmware builds](#vimar-view-door). Snapshot and dual-input tests used different setups. |
| VIDOS M11W-X | VIDOS X | Community integration | [LAN RTSP video with G.711 audio](#vidos-m11w-x) on one monitor. |
| Intelbras Allo wT7, revision not specified | Allo Plus | Community tested on hardware | [Home Assistant with quii-helper 1.1.0](#wt7-live-view-and-snapshots) produced JPEGs while idle and during HLS playback. Live view resumed after idle release. Audio was not tested. |
| Intelbras Allo wT7, reported model `IDS9478AW` | Allo Plus | Community verified through an integration | LAN snapshots and RTSP via quii-helper in [homeassistant-allo-wt7](#ids9478aw-home-assistant-integration). See the integration-specific workarounds below. |
| Intelbras Allo wT7, reported model `IDS94B1W` | Allo Plus | Community verified | LAN live capture, HTTPS archive listing, and complete 1280x720 archive JPEG download with `protocol="pipelined"`, [confirmed by ricfwolff on 2026-11-02](https://github.com/xaer981/quii-helper/issues/20#issuecomment-6577888434) using `main` commit `1d6d81d`. |

Community verified means a device owner or integration author reported the
listed operation working; it is not an independent maintainer hardware test
or a claim that every Camera method works. Reported model identifiers are
kept separate: their equivalence and other firmware revisions are unverified.

Physical Pi checks with Tantos on 2026-10-23 also verified direct LAN capture,
saved-key RTSP, cloud bootstrap/save/load, and independent LAN reconnect without
client cloud requests. These tests did not send a door command.

A source-checkout check on 2026-10-26 verified corrected LAN TCP
selector headers on Tantos/Pi. Channel 1 showed an outdoor view and channel 2
an indoor corridor. Stream 1 produced 960x576 and 1888x1080 respectively;
streams 2 and 3 both produced 640x480 on each channel. Six 15-second MP4
samples with AAC audio decoded without FFmpeg errors. Matching dimensions do
not establish whether streams 2 and 3 are separate encoder profiles or aliases.
The same saved key was reused without cloud requests; services and device
settings were unchanged. These channel/profile results do not apply to Vimar
without a separate test, and do not verify simultaneous two-panel playback.

On Tantos, door opening was confirmed on 2026-10-16 with capability 24 enabled
and `error=0`. This verifies the encoded-password path, not the plain-password path
or all firmware. Cloud call-history reads and observation of a new call were
confirmed on 2026-10-19/20. Those checks establish neither a delivery-time
guarantee nor delivery with Android fully disconnected.
The new `examples.watch_call_events` baseline/deduplication/timeout behavior
has offline coverage only; no new live delivery or LAN-only call-event support
is claimed. See [cloud history examples and limits](docs/api.md#incoming-call-history-experimental).

### Vimar K40955: Community Report

The report confirms LAN video with a saved cloud key/auth pair, not every
Camera API. JPEG/MP4 capture, door control, cloud call history, two-way audio,
reboot persistence, and playback with the intercom's WAN blocked remain
unverified on this model. Local-only call detection is not implemented.
The experimental `Camera.talk()` has offline tests and native comparison for
both apps; successful Vimar talk has not been confirmed.

Later diagnostics received 352x288 video at about 20 FPS with no E3 audio
frames. The owner also supplied an original vEye Pro High-mode recording with
352x288 video at about 20 FPS, while reporting that sound works in the app.
See the [2026-10-31 report](https://github.com/xaer981/quii-helper/issues/5#issuecomment-6546031143).
This does not establish a hardware resolution limit; receive audio and talk
remain under investigation rather than confirmed working features.

Local `get.device.streamkey` has not succeeded in the reported K40955 tests or
our Tantos investigation; this does not establish a firmware-level ban.
Initial key acquisition still uses cloud. The reporter's cloud TLS workaround
disabled hostname checking, so strict-TLS cloud success is not established.
See [TLS troubleshooting](docs/setup.md#cloud-region-and-auth-url); do not
treat a CA file or disabled verification as proof of server identity.

### Vimar VIEW Door

These are Home Assistant results, not tests of the K40955 above. Match both
the monitor firmware and the integration before comparing features.

| Device and firmware | Project | Reported result |
| --- | --- | --- |
| K40960, firmware not reported | [vimar-viewdoor-ha](https://github.com/skibuddy67/vimar-viewdoor-ha/blob/cbad0ef8d2430f6b2e85451d37f04214535fda81/README.md#compatibility) | Live video. The owner needed [HTTPS for local CGI](https://github.com/skibuddy67/vimar-viewdoor-ha/issues/1). |
| K42955 / IDS9457AW, `V100.R001.A333.00.G0078.B002` | [vimar-viewdoor-ha](https://github.com/skibuddy67/vimar-viewdoor-ha/issues/2) | The owner confirmed live video in Home Assistant. |
| K42955 / IDS9457AW, `V100.R001.A344.00.G0078.B003` | [vimar-viewdoor](https://github.com/zepedropaixao/vimar-viewdoor/blob/c4c7822944a46578e0d905ccd9f8aaa71282e40e/README.md#tested-hardware) | Local H.264 reception and snapshots from the camera entity. Dashboard playback was not verified. |
| K42955, `V401R001B030` | [ha-vimar-viewdoor](https://github.com/italo1983/ha-vimar-viewdoor/blob/a82b87ff03813faccbf7e2e853a1656231b33b25/README.md) | HLS playback on both camera entities. The author also tested both physical inputs concurrently. |

Both `vimar-viewdoor` and `ha-vimar-viewdoor` pin `quii-helper==0.2.0`.
These reports do not establish that the unmodified library can obtain
credentials locally, receive audio or start two-way talk on these devices.
The K40960 integration's [ring automation](https://github.com/skibuddy67/vimar-viewdoor-ha/blob/cbad0ef8d2430f6b2e85451d37f04214535fda81/docs/ring.md)
polls the vendor cloud. It is not a local event subscription.

### VIDOS M11W-X

[ha-qvcloud](https://github.com/bartekc7/ha-qvcloud/blob/32dbffe3858e9911be6b9d3f44af3ec4b0510301/README.md)
uses QUII Helper to publish a local RTSP stream for Home Assistant. The author
[confirmed incoming G.711 audio](https://github.com/bartekc7/ha-qvcloud/blob/32dbffe3858e9911be6b9d3f44af3ec4b0510301/README.md#audio)
on one monitor. The [reviewed manifest](https://github.com/bartekc7/ha-qvcloud/blob/32dbffe3858e9911be6b9d3f44af3ec4b0510301/custom_components/qvcloud/manifest.json)
pins `quii-helper==0.9.0`. This does not verify talk-back, cloud bootstrap
with the stock CLI or other VIDOS models.

### Intelbras Allo wT7: Community Reports

These reports use credentials obtained by the owners' working cloud clients.
They do not establish Allo Plus support in `Camera.fetch_stream_credentials()`
or compatibility with crypto assets extracted from that app. The verified
cloud/P2P asset profile described below remains unchanged.

#### wT7 Live View And Snapshots

On 2026-12-29, the integration maintainer [reported three successful rounds
on a physical wT7](https://github.com/fdaneluzzi/homeassistant-allo-wt7/pull/35#issuecomment-8184948849)
using integration `0.7.3` **with [PR #35](https://github.com/fdaneluzzi/homeassistant-allo-wt7/pull/35)
applied** and `quii-helper==1.1.0`. The unmodified `0.7.3` release pins
`0.9.0`. The report did not specify the hardware revision or firmware.

- An idle snapshot returned a valid JPEG.
- Home Assistant received HLS video segments. Two concurrent snapshots
  returned valid JPEGs without interrupting playback.
- Live view restarted after the 90-second idle release. No errors appeared
  in the integration logs.

The [PR's video bridge](https://github.com/fdaneluzzi/homeassistant-allo-wt7/blob/bc50c1291f13f09cdb5a6ddf5ef5d539aac119a3/custom_components/allo_wt7/video.py)
uses `Camera.snapshot_bytes()` when idle and `session.snapshot_bytes()`
during live view. This test did not cover audio, talk-back, ringing or door
control. It does not validate the zero-channel audio fix on a physical wT7.

#### IDS9478AW: Home Assistant Integration

[homeassistant-allo-wt7](https://github.com/fdaneluzzi/homeassistant-allo-wt7)
reports working live video, snapshots, receive audio, talk-back, door control,
and ring detection on `IDS9478AW`. The [0.7.3 release](https://github.com/fdaneluzzi/homeassistant-allo-wt7/releases/tag/v0.7.3)
[pins `quii-helper==0.9.0`](https://github.com/fdaneluzzi/homeassistant-allo-wt7/blob/v0.7.3/custom_components/allo_wt7/manifest.json).
Dependency update [PR #25](https://github.com/fdaneluzzi/homeassistant-allo-wt7/pull/25)
passed [HACS and Hassfest CI checks](https://github.com/fdaneluzzi/homeassistant-allo-wt7/actions/runs/48805373688)
before merging. The [hardware test above](#wt7-live-view-and-snapshots)
used a different version pair.

The [integration's video bridge](https://github.com/fdaneluzzi/homeassistant-allo-wt7/blob/v0.7.3/custom_components/allo_wt7/video.py)
uses `Camera.snapshot()` and `Camera.serve_rtsp()` with explicit LAN credentials.
Cloud credentials are obtained by that integration's own client.

This is integration-level evidence, not proof that an unmodified current
quii-helper installation supports all those functions on the device:

- The tested bridge patches zero channel counts to mono and corrects
  anamorphic image geometry externally. The library now handles
  [zero channels for 8000 Hz G.711](docs/audio.md#incoming-channel-count)
  directly. This narrower rule has synthetic coverage, not a physical wT7
  test without the bridge patch. The bridge forces 1920x1080 JPEGs.
  The library's optional [square-pixel correction](docs/api.md#jpeg-proportions)
  uses the H.264 aspect ratio instead. Synthetic 960x1080 frames with SAR 2:1
  produced 1920x1080 JPEGs; this is not yet a physical wT7 test. Do not
  combine the two corrections.
- Door control and archive-polling ring detection use the integration's own
  CGI client. Its talk-back uses a separate implementation built on low-level
  helpers, not `Camera.talk()` / `session.start_talk()`.
- The bridge reports only one available device-side live session, shared with
  the official app. This is distinct from multiple viewers of one restream;
  concurrent independent device sessions and archive/live combinations are
  not established.

The integration's [unsupported-model notes](https://github.com/fdaneluzzi/homeassistant-allo-wt7#unsupported-models)
report CGI door-open and archive-query error `-1` on `IDS9478W`. This is not a
separate quii-helper test and does not establish whether its LAN video works.
Do not extend the `IDS9478AW` report to `IDS9478W`, wT7 Lite, or every wT7 firmware.

#### IDS94B1W: Archive JPEG Downloads

The [owner identified the model as IDS94B1W](https://github.com/xaer981/quii-helper/issues/20#issuecomment-6531103846).
On 2026-11-02, they [confirmed the public API end-to-end](https://github.com/xaer981/quii-helper/issues/20#issuecomment-6577888434)
against `main` commit `1d6d81d` (PR #25 and #27). HTTPS CGI listing populated
the native selectors from nested `address`.
`download_record(entry, protocol="pipelined")` returned a complete 53,755-byte
JPEG that opened and decoded without FFmpeg errors as 1280x720 baseline MJPEG.
Earlier reports in the same issue also confirmed decodable LAN live capture.

The tested archive variant requires the saved stream key/auth pair plus the
device's cloud `dynamic_password` and original-app OEM. The dynamic password
is not the auth code or account password and is not saved in the stream-key
JSON. See [archive setup](docs/api.md#archive-queries) for the explicit variant.
It makes no cloud requests during download and does not open live preview.

Archived-video download, default-protocol JPEG, current high-level
talk, and door control on `IDS94B1W` remain unverified. No maintainer hardware
test or camera-WAN-isolation test is implied by this report.

### Tantos LAN Stream Probe

#### Python API On Panel 2

On 2026-12-30, a Raspberry Pi ARM64 ran
[`camera.probe(seconds=10)`](docs/api.md#lan-stream-probe) from a development
wheel on Tantos Marilyn Wi-Fi s. Both profiles returned `ok`. The first
frame took over four seconds to arrive, so the rate over the full window
was lower than the rate between the first and last video frames.

| Profile | H.264 size | Video frames | First / last arrival | Measured FPS | Stream FPS | Audio frames |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| `high` (1) | 1888x1080 | 115 | 4.269 / 9.949 s | 11.50 | 20.07 | 143 |
| `low` (2) | 640x480 | 114 | 4.348 / 9.984 s | 11.40 | 20.05 | 140 |

Both reports showed unknown SAR and DAR and a stable G.711 A-law format
(8000 Hz, mono). Neither track had a gap of one second or more after its
first frame. This checks frame reception, not decoding or audible playback.

One separate cloud bootstrap required a temporary TLS verification exception.
Both probes reused the same credentials in memory. Each opened and closed
one LAN TCP connection without contacting the cloud.

#### CLI On Panel 2

On 2026-12-29, a Raspberry Pi ARM64 ran the development version of
[`quii-helper probe`](docs/setup.md#lan-stream-probe) twice on panel 2.
Each profile used one 10-second LAN preview. Both delivered about 20 FPS
once video started, despite different startup delays.

| Profile | H.264 size | Video frames | First / last arrival | Measured FPS | Stream FPS (derived) |
| --- | --- | ---: | --- | ---: | ---: |
| `high` (1) | 1888x1080 | 118 | 4.129 / 9.968 s | 11.80 | 20.04 |
| `low` (2) | 640x480 | 135 | 3.268 / 9.967 s | 13.50 | 20.00 |

Stream FPS was calculated offline from the frame counts
and reported arrival times, before the `stream_fps` field was available.
Both profiles delivered G.711 A-law at 8000 Hz with one raw and one effective
channel (145 audio frames on `high`, 168 on `low`). Neither track had a gap
of one second or more after its first frame. This measures frame reception,
not playback, audible sound or sustained performance.

One separate cloud bootstrap required a temporary TLS verification exception.
Both probes reused the same credentials without cloud access. Each closed
its TCP connection, and the temporary credentials were removed after the test.

#### JPEG Proportions On Both Panels

In a separate check on 2026-12-29, the Pi ran one 10-second LAN probe per
panel and profile. For each probe, the JPEG renderer decoded the same H.264
keyframe twice, first with the default settings and then with
[`square_pixels=True`](docs/api.md#jpeg-proportions).

| Panel | Profile | Video frames | H.264 size | Default JPEG | Square-pixel JPEG |
| --- | --- | ---: | --- | --- | --- |
| 1 | `high` | 130 | 960x576 | 960x576 | 960x576 |
| 1 | `low` | 160 | 640x480 | 640x480 | 640x480 |
| 2 | `high` | 117 | 1888x1080 | 1888x1080 | 1888x1080 |
| 2 | `low` | 138 | 640x480 | 640x480 | 640x480 |

None of the four streams signaled a pixel aspect ratio in the H.264 SPS
(`aspect_ratio_info_present_flag=0`). Both the probe and `ffprobe` reported
SAR and DAR as unknown. All eight JPEGs decoded successfully, and each
pair was byte-for-byte identical. This confirms that missing metadata
does not trigger resizing, not that the pixels are square.

On the same Pi, a synthetic 960x1080 frame with SAR 2:1 became 1920x1080
with SAR 1:1, preserving DAR 16:9. A 640x480 frame with SAR 1:1 was
unchanged. Resizing on a physical wT7 remains unverified.

### Tantos Live Session Statistics

On 2026-12-30, a Raspberry Pi ARM64 ran the development source on panel 2,
stream 1 (`high`), with `audio=True` and `reconnect=True`. The test read
[`session.stats`](docs/api.md#live-session-statistics) during two seven-second
RTSP viewing windows. Reading the counters did not open another preview.

| LAN source | First video | Declared FPS | Measured FPS | Stream FPS | Input video / audio frames |
| --- | ---: | ---: | ---: | ---: | ---: |
| Before disconnect | 4.037 s | 20 | 12.90 | 20.02 | 145 / 179 |
| After recovery | 3.074 s | 20 | 14.04 | 20.09 | 143 / 177 |

Both sources delivered 1888x1080 H.264 and 8000 Hz mono G.711 A-law.
Measured FPS includes the wait for the first frame; stream FPS does not.
Neither track had a gap of one second or more within either source after
its first frame.

After the test closed its camera TCP socket, `source` became `None` during
backoff. The first retry restored readiness in **4.17 seconds**. A new
viewer received video and audio over RTP/TCP at the same RTSP URL.
Source counters restarted; `lifetime` retained 288 video and 356 audio
frames across both connections. The totals froze on shutdown and the
listener port could be rebound.

One separate cloud bootstrap required a temporary TLS verification exception.
LAN recovery reused the in-memory credentials without cloud access. This
checks packet reception, not decoding, audible playback or automatic
reconnection by a player.

### Tantos Snapshots During RTSP

On 2026-12-21, a Raspberry Pi ARM64 ran the development source against
panel 2, stream 1 (`high`), with `audio=True` and `reconnect=False`. One
FFmpeg viewer kept decoding video while both [snapshot methods](docs/api.md#snapshots-during-rtsp)
used the same LAN preview. Both JPEGs decoded at 1888x1080.

| Method | Output | Elapsed | Video frames decoded during the call |
| --- | --- | --- | --- |
| `session.snapshot()` | File | 0.977 s | 19 |
| `session.snapshot_bytes()` | In memory | 2.930 s | 59 |

System-call tracing showed one TCP connection to the intercom and one
loopback viewer connection. The camera socket stayed the same throughout.
The viewer decoded 230 frames over 11.4 seconds without decoder errors;
the sender recorded no gaps in video RTP sequence numbers. These are sample
timings, not latency guarantees. Audio continuity was not measured.

The separate cloud bootstrap required a temporary TLS verification exception.
The LAN preview and snapshots made no cloud requests. This test did not cover
cloud/P2P preview, archive downloads or other devices.

### Tantos Recording During RTSP

On 2026-12-21, a separate Raspberry Pi ARM64 test used the development source
on panel 2, stream 1 (`high`). One LAN preview served an FFmpeg viewer,
[recorded an MP4](docs/api.md#recording-during-rtsp) and captured a JPEG
with `audio=True`, `buffer_seconds=10` and `reconnect=False`.

| Check | Observed result |
| --- | --- |
| `session.save_video(15, prebuffer_seconds=10)` | 23.95 s of H.264 at 1888x1080 / 20 FPS. All 479 video frames matched the preview: 179 before the request (8.95 s) and 300 after (15 s). |
| MP4 audio | Mono AAC at 8 kHz, also 23.95 s. Both tracks decoded without errors. Audio was non-silent before and after the request. |
| Concurrent `session.snapshot_bytes()` | The 1888x1080 JPEG took 0.70 s. The viewer decoded another 14 video frames during the call. |
| RTSP continuity | The same viewer decoded audio and video before, during and after recording without decoder errors or reconnecting. The preview used one TCP connection to the intercom and released the RTSP port on close. |

The requested history is an upper bound: a clip starts at the first available
keyframe in that window. This test did not assess speech quality or lip sync.
Only the separate cloud bootstrap needed a temporary TLS verification exception.

On 2026-12-29, a Raspberry Pi ARM64 recheck on panel 2 (`high`) covered
the [G.711 channel-count rule](docs/audio.md#incoming-channel-count):

- **Live Tantos (`channels=1`).** The RTSP client received 450 G.711 A-law
  packets in 18 seconds (8 kHz mono) with no RTP sequence or timestamp gaps.
  Two MP4 clips (12.2 s and 10.7 s) decoded without errors, with 1888x1080
  H.264 video and non-silent mono AAC at 8 kHz. Only the separate cloud
  bootstraps used a temporary TLS verification exception.
- **Local replay (`channels=0`).** We re-encoded the recorded audio as G.711
  A-law and set the input channel count to zero. FFmpeg decoded both RTSP
  tracks. All 48,000 audio bytes received over six seconds matched the
  replay input. This was not a live zero-channel report from Tantos or a
  physical wT7 test.

On replay, limiting FFmpeg's `-analyzeduration` to 1.5 s reproduced
`dimensions not set` on the video output. Keyframes were 2.5 s apart.
Leaving the analysis duration at its default worked.

### Tantos PCM During Video-Only RTSP

On 2026-12-29, the maintainer tested the development version of
[`session.start_talk_sender()`](docs/audio.md#send-pcm-during-rtsp-experimental)
on Raspberry Pi ARM64, panel 2, stream 1 (`high`). The owner heard the
entire speech sample clearly, without interruptions.

| Check | Observed result |
| --- | --- |
| Outgoing audio | 178 blocks of 40 ms (7.12 s), G.711 A-law at 8000 Hz mono. Application PCM only, no local microphone or playback device. |
| Connections | One LAN preview and one generic talk connection (`65535`). No second preview. |
| Video continuity | The preview produced 146 video access units during transmission. The same FFmpeg viewer decoded 1888x1080 H.264 before and after talk, with no RTSP audio track. |
| Shutdown | Closing the sender left video running. Closing the preview released the RTSP port. |

Only the separate cloud bootstrap needed a temporary TLS verification
exception. The sender used the in-memory credentials over LAN. No door
command was sent. This test verified `audio=False` on the **RTSP output**;
it did not establish that the camera sent no audio packets. A preview with
no incoming audio frames is covered offline. This was not a wT7 or Vimar test.

### Tantos LAN Talk: Speech And Reply

On 2026-10-29, the owner confirmed intelligible speech in both directions on
panel 2 using the `session.start_talk()` / `stop_talk()` API from
PR #19, commit `679ef71`. The physical Raspberry Pi ran the existing RTSP
preview; a clocked file-backed PCM adapter replaced the computer audio device.
It transmitted about 13 seconds of recorded speech, then recorded the owner's
reply for 20 seconds. This was not a physical PC microphone/headphones test.

The session used one panel-2/stream-1 preview for incoming video/audio and one
generic talk connection (`65535`) for outgoing G.711 A-law at 8000 Hz mono.
It received 874 audio frames with no talk-queue drops. After `stop_talk()`,
video access units increased from 662 to 701 and the RTSP listener still
answered requests. Parent shutdown released all test workers/connections.
The LAN test made no cloud requests, door commands or service changes;
recordings stayed private. The owner also reviewed the saved reply and
confirmed it was clear. An earlier 2026-10-27 probe had confirmed audible tones
with the same panel-preview/generic-talk connection profile.

The experimental `Camera.converse()` PC bridge is covered by fake-device,
G.711-vector and miniaudio NULL-backend tests, not physical PC microphone or
speaker testing. Its optional `audio` extra is independent of normal server,
capture and RTSP dependencies. miniaudio 1.71 publishes Windows/macOS/Linux
x86_64 wheels; Linux ARM64 may require a local build/system audio development
libraries. Installing/running this extra on ARM64 has not been verified.
Session-level `start_talk()` / `stop_talk()` reuse the existing RTSP preview
and are covered by fake-device and real loopback TCP tests for both G.711
laws and both talk packet formats. The physical test above confirms the
shared-preview path and stop lifecycle for Tantos/A-law. It does not establish
Vimar talk, physical PC audio-device support, simultaneous overlapping speech,
echo cancellation, long-run stability, or every codec/packet profile.

### Tantos Receive-Only Audio And Recording

The `Camera.listen_audio()` API and `serve_rtsp(audio=True)` were tested on
Tantos via a Raspberry Pi on 2026-10-26. A 15-second receive probe
collected 298 G.711 A-law frames, 8000 Hz mono, decoded in memory. FFprobe
identified H.264 960x576 and `pcm_alaw` audio in the combined RTSP stream;
FFmpeg decoded both tracks over TCP and UDP to a null output without errors
after startup/timing fixes. Both operations used saved credentials; the combined stream had one
preview connection, not separate audio/video connections. No cloud request,
door command, microphone transmission, recording, or service reconfiguration
was performed. Vimar audio, subjective sound quality, and precise lip-sync
remain unverified. These receive/RTSP probes did not exercise the new native
MP4 audio writer; earlier AAC samples were recorded externally through FFmpeg.
This is not two-way audio.

A separate candidate-wheel MP4 check on Tantos/Pi on 2026-10-26 used a new
private Python 3.11 ARM64 venv and the host's FFmpeg. Both panels with `high`
and `low` profiles produced H.264 + AAC 8000 Hz mono files, decoded without
errors. Audio/video track durations matched: 3.20, 2.25, 3.70 and 3.15 seconds
from four six-second collection windows. Keyframe/startup delay remains part
of that window; no video stretching was introduced. Legacy LAN live flags
warned without aborting the two low-profile captures. Each capture used one
saved-key TCP session with cloud/HTTP and door calls blocked; no service or
device settings changed. Temporary audio was removed after muxing. Subjective
sound quality, exact lip-sync and cloud/Vimar MP4 audio remain unverified.

### Tantos Archive Downloads

On 2026-10-29, two isolated source-checkout `Camera.download_record()` calls
on Raspberry Pi returned archived H.264 960x576 video with AAC 8000 Hz mono
audio: 749 decoded video frames and about 30 seconds per MP4. FFprobe verified
the tracks, and full FFmpeg decoding with `-xerror` completed without errors.
The owner then reviewed a downloaded MP4 locally and confirmed that both the
image and sound were correct. This confirms playback quality for that sample,
not a measured lip-sync or long-run guarantee.
The MP4 export kept equal native timestamps to within a container tick, without
stretching video to a requested duration. Both calls used the saved key/auth
pair over LAN, without cloud requests, door commands or service changes.

On 2026-11-27, the installed archive CLI also downloaded a panel-2 recording
on Raspberry Pi (ARM64) using a freshly obtained saved pair. FFprobe reported
H.264 at 1888x1080 and AAC in the 61.8-second MP4; FFmpeg decoded both tracks
without errors. The download itself used only LAN. An earlier attempt with
an older saved pair reset after archive Open; this does not establish a key
lifetime or the reason for the reset.

The device returned empty archived-picture lists for both channel queries, so
JPEG downloading remains unverified. These archive tests do not establish
other firmware support, exact A/V sync, or concurrent
archive/live availability.

### Tantos Archive Observations

Limited read-only LAN CGI probes on Tantos Marilyn Wi-Fi s (V401R001B007,
2026-11-09) found a new video after an owner-confirmed panel-2 ring. The owner
confirmed that the monitor screen and melody worked. A separate manual video
started on the monitor without a ring produced the same `occur_type="manual"`.
Both 30-second recordings became visible about 31 seconds after their device
start timestamps; this is a measured observation, not a delivery guarantee.

Archive mode was set to save video on calls. The queried JPEG history was
empty; photo-on-call mode and its latency have **not** been tested. These facts
must not be generalized to other firmware. `watch_archive_events()` reports
archive additions, not confirmed calls; see
[API limits](docs/api.md#local-archive-observations).

The time-serialization behavior was checked on physical Pi on
2026-11-10. For the same 16:20-16:50 device-local interval, space-separated
CGI bounds returned no entries; native lowercase t/z bounds returned the two
owner-identified videos at 16:28:21 and 16:43:35. Both original Java clients
serialize that native format without converting the clock to UTC.
The candidate watcher then read both videos in three fresh searches, emitted
neither as a new baseline event, and stopped on interruption during polling.
A video search with a future upper bound also returned the known entries.
These checks establish serialization and baseline/cancellation; the separate
new-record observation follows below.

A subsequent 180-second owner-controlled panel-2 ring trial observed one new
30-second `manual` video exactly once, with 36 successful polls, no query
errors, and normal shutdown. The owner confirmed normal monitor screen/melody
and exactly one matching entry on the monitor. The entry became visible about
four seconds after its recorded end; this is not measured button-press latency
or evidence that `manual` identifies calls universally. No cloud, downloads,
door commands or service changes were performed.

In the same narrow interval, a direct native `file_type="all"` search returned
zero entries while `"video"` returned both. Both original clients support
explicit video/picture selectors. The high-level list API, CLI and watcher
use two explicit searches for `"all"`. They do not retry after an empty
native `"all"` response; low-level session queries still send native selectors.

The combined watcher was then checked from a separately installed candidate
wheel on Pi: three polls over that fixed interval each returned two videos and
zero pictures, with both searches successful and complete. All historical
entries stayed in the baseline; no duplicate events were emitted. The check
used exactly 12 CGI commands, plus one rejected strict TLS handshake before
the explicitly permitted temporary local exception for verify_code=66.
The 11-second observation budget completed in 11.75 seconds because the last
in-flight batch is allowed to finish. No cloud, downloads, new ring, door
commands or service changes occurred. Mixed-type delivery and failed-partial
suppression have offline coverage; new photo-on-call delivery remains untested.

### Saved-Key Lifetime

The Tantos pair obtained on 2026-10-23 still worked on 2026-10-27, but stopped
producing media by 2026-10-29: setup succeeded, then play received no reply.
An explicitly authorized cloud fetch returned a different stream key with
the same encoded authCode. In a controlled new/old/new sequence, the new key
received video/audio, the old key still failed, and a fresh LAN-only RTSP
process with the new key worked. No protocol change was required.

This confirms that the saved key was no longer usable, not why it changed.
There is no established four-day, six-day or other fixed TTL. Expiry, rotation,
reboot persistence and effects on existing sessions remain unverified; do not
assume cached keys are permanent. Bootstrap is explicit, never an automatic
LAN fallback. The one cloud refresh used an expressly authorized temporary
TLS bypass after certificate verification failed; the later LAN tests used
only the saved file. The same lifetime has not been established on Vimar.

## Discovery Hints

Related devices may expose:

- HTTP header `Server: Qualvision -HTTPServer`.
- Native TCP port `34567`.
- Integration with mobile apps such as vHome 2.2, vEye Pro, or Allo Plus.

These are search/discovery hints, not compatibility or authentication checks.
Local CGI uses HTTP port `80` by default; do not substitute native port `34567`.

## Python Platforms

The package declares Python **3.10 or newer**. CI exercises Windows x86_64 and
Linux x86_64 on each CPython version from **3.10 through 3.15**, including the
full offline suite, lint/type checks and isolated wheel/sdist installation.
A separate Linux ARM64 job on Python **3.11** checks the built wheel, offline
`doctor` and synthetic RTSP over loopback. It does not run the full matrix.
These checks use standard GIL-enabled builds; free-threaded Python and PyPy
are not included. Python 3.10 compatibility is retained, but use a maintained
[Python version](https://devguide.python.org/versions/) for new installations.

`cryptography>=50.0.0` is a runtime dependency. Upstream version 49 removed
wheels for 32-bit Windows and Intel (`x86_64`) macOS; do not assume a binary
installation works there. See the
[upstream compatibility changes](https://cryptography.io/en/latest/changelog/#v49-0-0).

For cloud/P2P preview, the extracted asset must have the verified vHome 2.2 **arm64-v8a** layout
on every host. It is read as data, not executed. Other ABIs/builds require
explicit native verification. JPEG/MP4 additionally needs FFmpeg on `PATH`;
RTSP playback and local CGI do not. Rendering a JPEG or MP4 from an RTSP
session still requires FFmpeg. The Tantos session tests above did not exercise
the standalone `camera.snapshot_bytes()` method.

Direct LAN TCP playback uses supplied IP/auth code/stream key and
does not require that asset. Only the AES-256/SHA256 profile without separate
media encryption is implemented. Both isolated probes and the current Camera
integration have physical Pi validation, in addition to offline loopback tests.
See [saved-key observations](#saved-key-lifetime) for reuse and replacement
evidence. Playback with the camera's WAN blocked remains unverified.

## Validation Scope

| Check | Evidence | Does not establish |
| --- | --- | --- |
| Windows/Linux CI | Offline tests, static checks and isolated wheel/sdist installation on CPython 3.10-3.15. | Live camera/cloud compatibility, free-threaded Python, or PyPy. |
| Linux ARM64 CI smoke | Built wheel and binary dependencies, `pip check`, offline `doctor`, and synthetic loopback RTSP on Python 3.11. | ARM64 sdist installation, optional audio devices, or live camera/cloud behavior. |
| [RTSP checks](RELEASE_CHECKLIST.md#unified-release-gate) | Synthetic loopback tests cover server backpressure and LAN recovery from QUII to RTP/TCP, including live counters, worker cleanup, port reuse and retained Python allocations. The session test uses accelerated timers in ordinary CI and normal timers for two minutes in release checks. | Real UDP delivery, camera quality, codec correctness, ARM64 behavior, automatic player reconnection or process RSS bounds. |
| Linux ARM64 under QEMU, 2026-10-20 | Installation and `pip check` in two entrance-bot Python 3.11 images; 11 mocked integration tests per image. | Native-speed performance or live media. |
| Physical Raspberry Pi ARM64, 2026-10-21 | Earlier local wheel in entrance-bot; 140 isolated tests with fake door openers and networking disabled. | A fresh installation of every later PyPI release or live ARM64 preview/RTSP. |
| Release candidate consumer check, 2026-11-27 | The candidate wheel passed 141 entrance-bot tests on Windows with non-loopback I/O blocked. | A consumer upgrade or deployment, physical door behavior, or live tests for that integration. |
| LAN API on physical Raspberry Pi ARM64, 2026-10-23 | Isolated local wheel: saved-key capture/RTSP, cloud bootstrap/save/load, then independent LAN reconnect. Four samples decoded at 960x576 / 20 fps without errors; RTP checks found no sequence gaps and contexts closed. | Visual scene quality, long-run soak, maximum key lifetime, reboot/rotation persistence, camera-WAN isolation, LAN JPEG rendering on this device, or other hardware. |
| Tantos saved-key recheck on physical Pi, 2026-10-25 | The original saved key still worked after 55 h 13 m without renewal. A 10-second LAN TCP capture yielded 141 H.264 frames at 960x576 / 20 fps; FFmpeg decoded them without errors. The process guard allowed only camera TCP and blocked cloud/HTTP and external DNS. | An indefinite key lifetime, reboot/rotation persistence, camera-WAN isolation, or Vimar key lifetime. |
| Tantos key replacement, 2026-10-29 | A fresh key restored LAN video/audio while the original key still failed; encoded authCode was unchanged. Independent saved-key RTSP reconnect succeeded without client cloud requests. | A fixed TTL, reason for the key change, reboot persistence, or camera-WAN isolation. |
| Tantos shared-preview talk on physical Pi, 2026-10-29 | PR #19 `679ef71`: file-backed speech source and reply recorder; owner confirmed intelligibility both ways on panel 2. No incoming talk-queue drops; video continued after talk stop, then workers/sockets closed. | A physical PC microphone/headphones backend, overlapping-speech quality, echo cancellation, long-run soak, or Vimar talk. |
| Tantos application PCM on Raspberry Pi ARM64, 2026-12-29 | [Panel 2, high, video-only RTSP](#tantos-pcm-during-video-only-rtsp): the owner heard clear speech without interruptions. The same preview kept serving video. | Absence of incoming audio frames, other codecs, live microphone latency, wT7 or Vimar playback. |
| Vimar K40955 community report, 2026-10-25 | The owner confirmed `lan_rtsp` video in [issue #5](https://github.com/xaer981/quii-helper/issues/5#issuecomment-6397243080), after troubleshooting cloud bootstrap. | Independent maintainer testing, strict cloud TLS validation, JPEG/MP4, door control, call history, two-way audio, or other firmware. |
| Vimar K40960 and K42955 community integrations | [Firmware-specific video reports](#vimar-view-door) from three Home Assistant projects. | Stock CLI setup, two-way audio or a LAN ring subscription. |
| VIDOS M11W-X community integration | [ha-qvcloud](#vidos-m11w-x) received RTSP video and audio on one unit. | Talk-back or other VIDOS models. |
| Intelbras Allo wT7 `IDS9478AW` community integration, reviewed 2026-11-02 | [homeassistant-allo-wt7](https://github.com/fdaneluzzi/homeassistant-allo-wt7) uses quii-helper for LAN snapshots/RTSP, with additional audio/geometry workarounds. | The current unmodified package, high-level talk/door APIs, a generic local ring subscription, or all wT7 variants. |
| Physical Intelbras Allo wT7, community test, 2026-12-29 | [Integration 0.7.3 with PR #35 and quii-helper 1.1.0](#wt7-live-view-and-snapshots): idle and concurrent JPEGs, uninterrupted HLS and restart after idle release. | A specific hardware revision, unmodified integration releases, audio, talk-back, ringing or door control. |
| Intelbras Allo wT7 `IDS94B1W` community check, 2026-11-02 | [Owner confirmation](https://github.com/xaer981/quii-helper/issues/20#issuecomment-6577888434): `main` `1d6d81d`, nested archive selectors, explicit pipelined download, 53,755-byte JPEG decoded at 1280x720. | Independent hardware validation of the released artifact, default-protocol JPEG, archived video on Intelbras, high-level talk/door APIs, or other firmware. |
| Tantos LAN RTSP recovery on Raspberry Pi ARM64, 2026-11-12 | Development wheel, panel 2/low: FFmpeg decoded 12 frames directly and 12 frames each before and after closing the test TCP connection through an isolated loopback proxy. The first retry restored readiness in about 4 seconds on the same RTSP URL. LAN playback used the saved pair without cloud requests; both CLI runs exited 130 and released their ports. | The final release artifact, VLC recovery, audio recovery, a real-device video stall without TCP closure, or other hardware. |

The earlier entrance-bot checks cover dependency integration, not media.
The separate physical LAN tests cover that tested build/device only; they do not
certify every PyPI build on ARM64. The client-side network guard described
above applied to the October 25 saved-key check, not all LAN tests.
The camera's own WAN access remained unchanged.
Installing this package does not update or deploy entrance-bot. Older artifacts
are evidence, not replacement uploads for an already published version.

During the 2026-10-23 Tantos check, a fresh cloud fetch returned the same
key/encoded-auth pair as the 2 h 32 m cache. The later 55-hour recheck reused
the original saved file read-only, without fetching a key or loading cloud
settings. These observations are lower bounds, not an expiry guarantee.
Cloud TLS verification was temporarily disabled with explicit authorization
for the isolated bootstrap probes because the vendor chain failed; strict-TLS
cloud success is not claimed. No production service, device setting or door
state was changed by those probes.

## Reporting A Device

Use the [Device compatibility issue form](https://github.com/xaer981/quii-helper/issues/new?template=device_compatibility.yml).
Include the exact hardware/model identifier, firmware, app version, package
version or commit, platform, protocol variant, any workarounds, and which
operations you actually tested. Read-only failures can be firmware-specific;
include the command and error, not only whether preview works.

For live media issues, you can share the redacted output of
[`quii-helper probe --json`](docs/setup.md#lan-stream-probe). This opens a
short LAN preview. Share the report only, not the input credentials file.
Frame reception alone does not confirm playback or audible sound.

Do not open a door just to complete a compatibility checklist. Only report
physical control if it was explicitly authorized and observed. Redact logs,
device ids, network addresses, credentials, and private media before sharing.
See [Setup](docs/setup.md#troubleshooting) and [Security](SECURITY.md).
