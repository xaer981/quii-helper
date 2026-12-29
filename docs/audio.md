# LAN Audio And Conversation

[Documentation](README.md) | [LAN setup](setup.md#later-runs-load-and-view-locally) | [Camera API](api.md) | [Compatibility](../COMPATIBILITY.md)

For sound in VLC, use the core RTSP option below. You do **not** need a
second preview, a microphone or the `audio` extra. The separate frame and
conversation APIs are [experimental](stability.md#experimental-interfaces).

| Goal | API | What starts |
| --- | --- | --- |
| Listen in VLC | [`serve_rtsp(audio=True)`](api.md#rtsp-streaming) | RTSP preview with incoming audio when available. |
| Read encoded frames | [`listen_audio()`](#receive-only-audio-experimental) | A separate receive-only preview. |
| Send PCM and receive frames without RTSP | [`talk()`](#lan-talk-experimental) | A new preview and a talk connection. Requires incoming audio. |
| Send PCM while RTSP is running | [`session.start_talk_sender()`](#send-pcm-during-rtsp-experimental) | Only a talk connection. No microphone or incoming audio required. |
| Talk from a computer | [`converse()` or `session.start_talk()`](#computer-conversation-experimental) | Microphone and speaker. Use the session method to reuse RTSP preview. |

## Incoming Channel Count

Some devices send G.711 audio but report `channels=0`. For **G.711 A-law or
mu-law at 8000 Hz only**, quii-helper treats that value as mono. This applies
to RTSP, live and archived MP4, receive-only audio and incoming talk audio.
No device profile or setting is required. The rule does not create sound
when no audio frames arrive, downmix stereo or change the outgoing talk format.

Use `frame.effective_channels` for playback and `frame.channels` to inspect
the original header. For example, `channels=0 effective_channels=1` means
the device did not specify the count and the library inferred mono.

## Receive-Only Audio (Experimental)

Tantos G.711 A-law reception
was tested on a physical Pi; Vimar audio remains unverified. It reads E3 frames from a LAN preview
using the same saved key/auth pair as video. It never fetches or renews keys,
contacts cloud, opens a talk connection or activates a microphone/speaker.
Cloud mode is rejected before connecting. Each call opens a separate preview
session and discards its video; avoid unnecessary simultaneous sessions on a
resource-constrained intercom.

| Method | Returns | Purpose |
| --- | --- | --- |
| `listen_audio()` | `CameraAudioStream` | Experimental: receive encoded audio over a separate LAN preview session. |

```python
from quii_helper import Camera, CameraStreamCredentials, load_config

saved = CameraStreamCredentials.load("data/stream_credentials.json")
camera = Camera(config=saved.lan_config(load_config()))
with camera.listen_audio() as audio:
    frame = audio.recv_frame(timeout=5.0)
    print(frame.codec_name, frame.sample_rate, frame.effective_channels)
```

| Handle / field | Meaning |
| --- | --- |
| `audio.recv_frame(timeout=5.0)` | Wait at most this many seconds for one complete `CameraAudioFrame`, including time spent receiving video/control messages. |
| `audio.close()` | Close the owned socket and discard queued/partial frames; repeat calls are safe. A closed handle cannot reopen. |
| `frame.data` | Encoded audio bytes without the CPacket header, **not necessarily PCM or a WAV file**. Hidden from the frame's representation. |
| `frame.codec`, `frame.codec_name` | Original codec id; verified names are `4=g711_alaw`, `5=g711_mulaw`, `9=pcm`. Other ids remain `codec_N`; no decoding is attempted. |
| `frame.sample_rate`, `frame.channels` | Values reported by each frame; a stream may change format. |
| `frame.effective_channels` | Channel count after the [mono compatibility rule](#incoming-channel-count). |
| `frame.is_g711_8khz_mono` | Whether the frame matches the G.711 format supported by RTSP, recording and talk. |
| `frame.frame_stamp`, `frame.milliseconds` | Raw packed device-local calendar and its millisecond component, **not a Unix timestamp**. No timezone conversion is guessed. |

`TimeoutError` means no complete audio arrived within the deadline. The
connection and partial frame remain available for another read. Successful
video does not guarantee audio; a silent/unsupported device may time out.
If audio starts and then drops out, stop the preview and run
[`quii-helper probe`](setup.md#lan-stream-probe). Check `audio.format_changed`
as well as `audio.status`: two supported codecs can still be incompatible
within one stream.

Invalid audio metadata, EOF and connection errors raise `QuiiConnectionError`
and close the stream. Invalid timeouts raise `ValueError` before reading.
Use one reader per handle; another thread may call `close()` to cancel I/O.
The stream has no background reader or retained history: drain it promptly.
It is not a lossless recording API or a local playback/PCM decoder.

Run `python -m examples.listen_audio` to print metadata for ten frames with
saved credentials. It writes no files and sends no audio or door commands.
For combined A/V, use `serve_rtsp(audio=True)` instead of opening a separate
`listen_audio()` connection. JPEG has no audio. Standalone `camera.save_video()`
automatically includes supported [MP4 audio](api.md#mp4-audio); a clip from
[`session.save_video()`](api.md#recording-during-rtsp) requires `audio=True`
on the RTSP preview to include sound.

## LAN Talk (Experimental)

The selected-panel preview / generic talk `65535` profile has
native/offline coverage. On 2026-10-29 the owner confirmed intelligible speech
and a recorded reply on Tantos panel 2 through the shared-preview
`session.start_talk()` API, using a file-backed audio adapter on a Pi. This
does not constitute a physical PC microphone test or a new hardware run of
standalone `Camera.talk()`. See [hardware coverage](../COMPATIBILITY.md#tantos-lan-talk-speech-and-reply).
Vimar talk remains unverified; acoustic echo cancellation is not implemented.
`talk()` is **not read-only**: opening the
session reserves audio resources and may interrupt an intercom call even
before samples are sent. It never opens the door or starts a local microphone
or speaker. Receive-only users should keep using `listen_audio()` or RTSP.

| Method | Returns | Purpose |
| --- | --- | --- |
| `talk(channel=None, full_duplex=False)` | `CameraTalkSession` | Experimental: own two LAN connections, selected-panel preview for receiving audio and generic talk for sending. Saved credentials only; no cloud fallback. |

| Parameter / field | Meaning |
| --- | --- |
| `channel` | Preview panel, `1-65535`, defaulting to the Camera's channel. The Camera configuration is not mutated. Talk always uses `65535`; `channel=0` is no longer a generic-talk override. `stream`/quality affects preview only, not the outgoing codec. |
| `full_duplex=False` | SDK-style talk-side receive disable/restore requests around each `send_pcm()` batch, with ACK checks. Preview audio continues to be drained and remains available to the caller. |
| `full_duplex=True` | Skip talk-side receive toggles. Incoming audio still comes from preview, not talk; this does not guarantee hardware duplex or echo cancellation. |
| `talk.send_pcm(pcm)` | Block while sending **640-16000 bytes**, a multiple of **640**, signed PCM16 little-endian, **8000 Hz mono**. The library encodes G.711 and paces 320-sample frames at 40 ms, without catch-up bursts. |
| `talk.recv_frame(timeout=5.0)` | Return encoded G.711 from the selected panel's preview, never mixed with talk-socket media. A finite positive read timeout preserves both connections. May run alongside the single sender. |
| `talk.codec` | Negotiated outgoing codec: `4` (A-law) or `5` (mu-law). Unsupported codec masks fail before audio transmission. |
| `talk.frames_sent`, `talk.dropped_frames` | Outgoing frame count and incoming queue losses. At most 64 received frames are retained; a slow reader loses the oldest. |
| `talk.close()` | Interrupt both sockets, wake waiting callers, discard buffers and join both workers. Idempotent; a closed session cannot reopen. |

Startup opens preview first and waits at most `connect_timeout` for its first
supported audio frame after preview transport startup. That frame is queued,
not consumed solely as a readiness signal; the normal 64-frame drop policy
still applies during talk startup. Only then does generic talk connect and negotiate. Video and
control traffic cannot extend the audio-readiness deadline. Missing audio,
invalid data or failure of either connection closes **both**; there is no
fallback to talk-side reception. Each handle owns its own preview; do not
open `listen_audio()` as well for the same conversation.

Use the Camera configured with the saved key/auth pair from the LAN example
above. Supply your own already converted PCM; the core API does not decode
WAV/MP3, resample, pad incomplete blocks or capture a microphone:

```python
# Active operation: this sound will be sent to the intercom speaker.
pcm = bytes(640)  # 40 ms of silence; replace with your converted PCM source.
with camera.talk(channel=2) as talk:
    talk.send_pcm(pcm)
    incoming = talk.recv_frame(timeout=5.0)
    print(incoming.codec_name, len(incoming.data))
```

Only one sending caller is allowed. One bounded batch is retained; callers
must buffer/chunk their source and avoid unbounded producer queues. A return
from `send_pcm()` confirms transport completion and the receive-restoration
ACK, **not audible playback**. In full-duplex mode there is no restoration
request. Connection/protocol errors raise `QuiiConnectionError`, close the
pair and wake both directions; no automatic reconnect or retransmission
occurs. `connect_timeout` bounds each transport startup, the initial preview
audio wait, and each talk control/send operation; it is not one aggregate
deadline for the entire two-connection startup.

The supported wire profile is AES-256/SHA256, G.711 A-law/mu-law at 8000 Hz
mono, CPacket incoming audio, and either compact or full CPacket outgoing
audio as negotiated by Open. Other codecs/profiles fail explicitly. The
native client's optional vEye Pro `client_id`/`uhid` metadata and legacy
HS/GLNK fallback are not implemented. See [native parity notes](protocol-notes.md#lan-talk).

`python -m examples.talk` sends **`data/talk.wav`** using saved credentials.
It validates an uncompressed PCM16 LE, 8000 Hz mono WAV before connecting,
reads at most one second per batch and explicitly pads the last block with
less than 40 ms of silence. `CAMERA_CHANNEL` selects its preview panel;
generic talk is selected automatically. It does not run from the default main. Test on
your own hardware only when talk activation is safe; do not assume a working
video or receive-only audio stream proves outgoing talk support.

## Send PCM During RTSP (Experimental)

Use this for a server, browser or TTS application that already has a
[LAN preview](api.md#rtsp-streaming). It sends your PCM to the intercom
through a separate talk connection, **not** through an RTSP backchannel.
It never starts a second preview, accesses local audio devices or contacts
the cloud. The optional `audio` extra is not needed.

**Active operation:** opening talk can interrupt a call even before you send
audio. Only start it when requested. This example accepts an already open
`session` and raw signed PCM16 little-endian, 8000 Hz, mono (no WAV header).

```python
def send_clip(session, pcm: bytes) -> None:
    if not pcm or len(pcm) % 2:
        raise ValueError("Provide complete PCM16 samples")
    session.wait_ready()
    with session.start_talk_sender() as sender:
        for offset in range(0, len(pcm), 16000):
            batch = pcm[offset : offset + 16000]
            sender.send_pcm(batch + bytes(-len(batch) % 640))
    # RTSP continues. No need to open a new preview for the next clip.
```

- Start with `camera.serve_rtsp()` for video only. The sender waits for
  G.711 negotiation and talk readiness, **not** a preview audio frame.
  If you choose `audio=True`, RTSP itself still requires supported audio.
  For incoming sound use the RTSP viewer, not the sender.
- `send_pcm()` accepts 1-25 blocks of 640 bytes (40 ms each). The example
  pads the final partial block with silence. For live audio, buffer partial
  blocks between calls. Use one producer and no extra pacing sleep. Startup
  and sending block: run them off the event loop and outside preview callbacks.
- `sender.codec` is 4 (A-law) or 5 (mu-law). Check `sender.active` and
  `sender.error` during pauses. A talk failure stops the sender, not RTSP;
  `session.talk_error` retains the failure until the next talk start.
- `sender.close()`, context exit or `session.stop_talk()` cancels pending
  transmission. Desktop talk and the sender are mutually exclusive. Preview
  loss closes the sender; even with `reconnect=True`, start a **new** sender
  explicitly after recovery. Do not retry an uncertain send automatically.

**Hardware check:** on [Tantos panel 2](../COMPATIBILITY.md#tantos-pcm-during-video-only-rtsp),
the owner heard clear, uninterrupted speech while video-only RTSP continued.
`audio=False` excludes audio from the RTSP output; it does not tell you
whether the intercom sends audio to the library. A source that sends no
audio frames was tested offline only. A successful `send_pcm()` confirms
transmission, not audible playback on another device.

## Computer Conversation (Experimental)

Start preview normally with `serve_rtsp()`,
then explicitly enable conversation through its returned session. Video and
incoming sound share **one preview, one reader and one CFrame packer**; only
generic talk `65535` is added for sending microphone audio. No WAV, FFmpeg,
cloud request or door command is needed. Starting preview alone neither
accesses audio devices nor reserves talk. The shared-preview speech/reply and
stop lifecycle were checked on Tantos/Pi with a file-backed audio adapter;
the owner confirmed intelligibility in both directions. Physical PC audio
devices, overlapping speech and Vimar talk remain unverified. See
[hardware coverage](../COMPATIBILITY.md#tantos-lan-talk-speech-and-reply).

For your own application, install the optional dependency with
`python -m pip install "quii-helper[audio]"`. To run the bundled interactive
example, use a [checkout](setup.md#using-a-checkout) and install the extra there:

```shell
python -m pip install -e ".[audio]"
python -m examples.converse --list-devices
python -m examples.converse --channel 2
```

The example uses `data/stream_credentials.json` and the same LAN `.env`
settings as `examples.lan_rtsp`. It serves video-only RTSP first. Open that URL
in VLC after media is ready, then press Enter to enable the microphone and
local incoming-audio playback. Press Enter again to stop conversation; video
continues until Ctrl+C. `--seconds N` limits conversation instead of the second
Enter; it still requires the first confirmation. `--port` defaults to 8554.
Default devices come from the OS. To choose a headset explicitly, copy exact
names from `--list-devices`:

```shell
python -m examples.converse --channel 2 --input-device "Headset microphone" --output-device "Headphones"
```

For library use, configure `camera` with a local IP and saved key/auth pair as
in [LAN setup](api.md#connection-modes). The preview's panel/stream are used for
conversation too; configure `Camera(channel=2, ...)` to select panel 2, not
`start_talk(channel=2)`. Your application decides when to activate talk:

```python
with camera.serve_rtsp(port=8554) as session:
    # The application can call start_talk() from its Talk button.
    conversation = session.start_talk()
    try:
        conversation.wait(timeout=10)
    finally:
        session.stop_talk()  # Microphone off; video is still running.
    session.wait()
```

| Preview session | Meaning |
| --- | --- |
| `session.start_talk(input_device=None, output_device=None)` | Wait for audio/talk readiness, then return a nonblocking `CameraConversationSession`. Explicitly activates the PC microphone/playback; adds only generic talk, no second preview. LAN only. |
| `session.stop_talk()` | Stop/cancel microphone, local playback and talk, leaving preview/RTSP alive. Idempotent. A later start creates a fresh talk session. |
| `session.talk_active` | Whether desktop talk or an application PCM sender is active. |
| `session.talk_error` | Last isolated talk failure, cleared on the next start attempt. Preview failure is separate and raised by `session.wait()`. |
| `conversation.wait(timeout=None)` | Wait interruptibly and raise asynchronous talk/audio errors. A finite nonnegative timeout leaves the handle active; it is not a recording duration. |
| `conversation.active`, `conversation.error` | Active state and first asynchronous error of this particular handle. |
| `conversation.close()` | Same ownership boundary as `stop_talk()`; also called by `with session.start_talk() as conversation:`. Never closes the parent preview. |

Duplicate/parallel starts are rejected rather than opening multiple
microphones or talk connections. Starting from a producer/status callback
is rejected because a blocking readiness wait would deadlock that reader;
call it from the application's control thread. Missing audio times out before
the talk handshake: the shared-preview first-audio gate allows at most
`2 * connect_timeout`, including an already-starting preview. The subsequent
talk handshake has its own `connect_timeout`. Stopping during startup cancels
talk without closing preview. Local device initialization follows OS/driver
timing; it has no separate hard cancellation guarantee.

Talk/device failures close only conversation and remain available through
`conversation.wait()` / `session.talk_error`; `session.wait()` still waits for
the preview, not talk. Parent preview failure or `session.close()` stops both.
No automatic restart occurs. If RTSP has `audio=True`, mute VLC while the
conversation plays incoming sound locally to avoid hearing it twice.
RTSP `audio=True` retains its own strict codec/timestamp checks; an invalid
RTSP audio profile can still stop the parent independently of talk.

For a standalone blocking conversation without RTSP, `Camera.converse()` is
still available. It creates its own preview; **do not start it alongside an
existing RTSP session** when you want shared media. The lower-level `talk()`
API remains for application-supplied PCM without local audio devices.

| Method | Returns | Purpose |
| --- | --- | --- |
| `converse(channel=None, input_device=None, output_device=None, duration_seconds=None, stop_event=None)` | `None` | Experimental: blocking computer conversation until Ctrl+C, cancellation, duration or error. Both local audio and the two LAN sessions are closed on exit. |

| Parameter | Meaning |
| --- | --- |
| `channel` | Selected preview panel, defaulting to the Camera's channel; same validation as `talk()`. |
| `input_device`, `output_device` | Exact OS device names, or `None` for defaults. Missing/ambiguous explicit names are errors, not silent fallback. |
| `duration_seconds` | Standalone `Camera.converse()` only: finite positive duration after audio starts. Session `start_talk()` has no duration; stop it explicitly. |
| `stop_event` | Optional `threading.Event`; set it from another thread to stop. A pre-set event starts neither audio nor a connection. Startup TCP stages still have their own `connect_timeout` bounds. |

**Use headphones.** This is simultaneous transmit/receive (`full_duplex=True`),
not push-to-talk, and does not implement acoustic echo cancellation, automatic
gain control or noise suppression. Speakers can produce feedback. Firmware
may impose its own half-duplex behavior; the physical PC path still needs
validation. OS microphone permission and working local audio drivers are
required. The optional `miniaudio` backend handles device-rate conversion to
8000 Hz mono signed PCM16. A missing physical backend is an error, not a
successful silent session.

Native audio callbacks never wait for network I/O. Each PCM queue is bounded
to 200ms and drops the oldest samples on overload; when capture falls behind,
only its newest complete 40ms block is sent, not a burst of stale speech.
Capture is clocked by the audio device, without adding the raw PCM sender's
playback wait a second time. This is real-time voice, not lossless recording.
Microphone capture starts only after talk is ready.
Ctrl+C propagates as `KeyboardInterrupt` after cleanup (the example catches
it for a quiet exit). Local failures raise `AudioDeviceError`; camera failures
retain `QuiiConnectionError`. Neither causes automatic reconnect/replay.
Captured audio is not saved or logged. Other Camera methods and imports do
not activate local audio and do not require the optional dependency.
Audio devices belong to the machine running Python, not the RTSP viewer.
Running this on a headless Pi does not give it access to a laptop microphone.
