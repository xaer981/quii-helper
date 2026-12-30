# API Stability And Upgrades

[Documentation](README.md) | [Camera API](api.md) | [Changelog](../CHANGELOG.md) | [Device compatibility](../COMPATIBILITY.md)

**The core API is stable throughout `1.x`.** This covers the library's
interface, not the capabilities of every device or firmware. Pin deployed
applications to a tested version and read the documentation at its Git tag.

## What Applications Can Rely On

The **core** is the documented application interface below, except for the
[experimental interfaces](#experimental-interfaces). In `1.x` the core follows
the [change policy](#change-policy). For device-specific evidence, see
[tested hardware](../COMPATIBILITY.md).

| Interface | Core contract for 1.x |
| --- | --- |
| Python | Import from `quii_helper` (root `__all__`). Rely on documented constructors, call signatures, defaults, return types, public model fields, properties, exception names and inheritance. Use named arguments for options. |
| [Configuration](api.md#library-configuration) | Documented settings, aliases and precedence. `Camera()` reads process defaults, not a file; `load_config()` can read `.env`. LAN is the default and never falls back to cloud. |
| [Credentials](api.md#stream-key-bootstrap-and-persistence) | Explicit cloud bootstrap via `fetch_stream_credentials()`. Save, load and apply a pair with `CameraStreamCredentials`. LAN playback never renews it. |
| [Live media](api.md#capture-methods) | `capture()`, `snapshot()`, `snapshot_bytes()`, `save_video()`, `record()` and `serve_rtsp()`, including supported MP4 audio, opt-in RTSP audio and opt-in LAN reconnect. The [RTSP handle](api.md#rtsp-streaming) supports `wait_ready()`, [statistics](api.md#live-session-statistics), [snapshots](api.md#snapshots-during-rtsp), [MP4 clips with optional history](api.md#recording-during-rtsp), waiting and cleanup. |
| [LAN stream probe](api.md#lan-stream-probe) | `Camera.probe()` and the fields of `CameraProbeResult`, `CameraProbeVideo` and `CameraProbeAudio`. A completed report uses the same schema as the CLI. |
| [Archive metadata](archive-api.md#archive-queries) | Local queries, `list_record_files()` and `watch_archive_events()` use device-local search times. A `CameraArchiveEvent` reports a newly observed entry, **not** proof of a call. |
| [Device operations](api.md#local-device-read-only-methods) | LAN discovery, local inspection, explicit cloud metadata queries and [door control](api.md#door-control). Check result errors. An accepted door command is **not** confirmation of physical access. |
| CLI and saved files | Documented options and exit codes of `doctor`, `bootstrap`, `probe`, `rtsp`, `archive list` and `archive download`, plus versioned credentials, [probe reports](setup.md#lan-stream-probe) and [archive JSON](archive-cli.md#private-json-and-file-safety). The transfer API below is separate from the CLI syntax. |

## Experimental Interfaces

These are public and tested, but may change in a minor release. Pin the
version and check the changelog before upgrading. An experimental class
includes its fields and methods.

| Operation | Python interface |
| --- | --- |
| [Receive encoded frames](audio.md#receive-only-audio-experimental) | `Camera.listen_audio()`, `CameraAudioStream`, `CameraAudioFrame` |
| [Talk and computer audio](audio.md#lan-talk-experimental) | `Camera.talk()`, `Camera.converse()`, `CameraTalkSession`, `CameraConversationSession` |
| [Talk on the running preview](audio.md#computer-conversation-experimental) | `CameraRtspStream.start_talk()`, `CameraRtspStream.stop_talk()`, `CameraRtspStream.talk_active`, `CameraRtspStream.talk_error` |
| [Application PCM on the running preview](audio.md#send-pcm-during-rtsp-experimental) | `CameraRtspStream.start_talk_sender()`, `CameraTalkSender` |
| [Cloud call history](api.md#incoming-call-history-experimental) | `Camera.get_cloud_call_events()`, `Camera.get_call_events()` (same operation), `CameraCallEventPage`, `CameraCallEvent` |
| [Archive transfer](archive-api.md#archive-downloads-and-metadata) | `Camera.download_record()` with either `protocol="default"` or `protocol="pipelined"` |

For example, receiving audio in VLC with `serve_rtsp(audio=True)` is core.
Calling `start_talk()` on the returned LAN stream is experimental and explicitly
activates computer audio. Starting the stream alone never opens a microphone.
Use that handle directly; `CameraRtspStream` is not a root import.

## Outside The Contract

- Use the handles returned by the library. Their documented operations are
  public, not their wiring, direct construction, connectors or assemblers.
  Imports from submodules, including helpers used by bundled examples, may move.
- Do not parse log messages, prompts, tables, exception text, undocumented counters
  or raw vendor payloads. Prefer normalized fields and versioned JSON.
- Key lifetime, cloud availability, codec support, device event labels and
  recording delays depend on the vendor or firmware. A readable saved file
  does not prove that a key works, an IP belongs to a device or a file exists.

## Change Policy

- Patch releases target compatible fixes. Minor releases can add compatible
  features and change experimental interfaces.
- Removing or renaming a stable API, requiring a new argument or changing a
  documented default incompatibly requires a major release. Deprecate the old
  path first, document the replacement and retain it for at least one minor
  release before removal. Use `DeprecationWarning` for deprecated Python calls.
- Document experimental changes and migration steps in the changelog. An
  experimental interface becomes core only through an explicit promotion;
  passing tests or working on another device does not change its status.
- New optional response fields and new firmware values are possible. Do not
  assume an exhaustive set of vendor codes or depend on positional model fields.
  A new incompatible saved-file format needs a new schema version and a
  documented migration path.
- Security and data-loss fixes may reject previously accepted unsafe input.
  Record these exceptions and any required action in the changelog.

## Upgrade Checklist

1. Read the [changelog](../CHANGELOG.md). Check the target Python version,
   optional extras and any changes to validation or experimental features.
2. Install the candidate in a separate environment. Run `python -m pip check`
   and your application's tests before changing the deployed environment.
3. Check the settings below for the operations you use. For LAN playback,
   run `quii-helper doctor --credentials data/stream_credentials.json`.
   This checks local inputs, not connectivity or key expiry.
4. Test only the operations your application uses. Confirm the selected panel,
   media output and shutdown. Test cloud operations separately when needed.
   Do not use door control as a connectivity check.

| If you use | Check before switching |
| --- | --- |
| A saved key/auth pair | Keep the JSON. If `DEVICE_ID` is set, it must match the file. Verify `CAMERA_DEVICE_HOST` separately: an ID match cannot verify the IP. Use [`saved.lan_config(config)`](api.md#stream-key-bootstrap-and-persistence) in Python. |
| Cloud login or discovery | Supply [final HTTPS URLs](setup.md#cloud-region-and-auth-url). A redirect, certificate error or rejected login is not a reason to clear your saved LAN credentials. |
| JPEG or MP4 capture | Check the working directory for relative [output paths](api.md#paths-and-output). Use a new filename if you need to keep an existing JPEG or MP4. |
| An active RTSP preview | Use the session for [statistics](api.md#live-session-statistics), [snapshots](api.md#snapshots-during-rtsp) and [clips](api.md#recording-during-rtsp) to avoid a second connection. History and audio are opt-in. |
| Stream diagnostics | [`camera.probe()`](api.md#lan-stream-probe) needs a free LAN preview. If you consume `session.stats`, allow for `source` being `None` during setup and retries. Use `lifetime` for totals across reconnects. |
| Device responses | Existing integer `error` checks still work. Check `result.success` for the overall outcome and [`result.error_info`](api.md#error-codes) for nonzero device codes. Neither property changes serialized dataclass fields. |
| Archive scripts | Keep [private JSON exports](archive-cli.md#from-a-script). Use the same device and list for row selection. For the [watcher example](setup.md#local-archive-observations), verify `CAMERA_CHANNEL`: firmware may label recordings differently. |

For maintainers, the [compatibility baseline](../RELEASE_CHECKLIST.md#compatibility-baseline)
checks published call signatures, CLI options and synthetic saved files offline.
It does not replace testing an application against its target firmware.
