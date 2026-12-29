# LAN Archive API

[Documentation](README.md) | [Camera API](api.md) | [Archive CLI](archive-cli.md) | [Compatibility](../COMPATIBILITY.md)

| Goal | Method | Required credentials |
| --- | --- | --- |
| Find files in a time window | [`list_record_files()`](#archive-queries) | Local CGI auth. |
| Observe new recordings | [`watch_archive_events()`](#local-archive-observations) | Local CGI auth. |
| Save a JPEG or MP4 | [`download_record()`](#archive-downloads-and-metadata) | LAN key/auth pair. Firmware-specific variants are described below. |

Use the [local settings](setup.md#local-archive-observations) or
[load a saved pair](api.md#stream-key-bootstrap-and-persistence).
These operations do not log in to the cloud.

## Archive Queries

The archive queries are local CGI methods with the same common arguments and
credentials as [local inspection](api.md#local-device-read-only-methods). They list
archive metadata. Use the separate experimental LAN TCP method
`download_record()` to retrieve an archived picture or video as bytes.
Archived H.264 + G.711 video downloads were verified on Tantos/Pi; the owner
also confirmed correct image and sound in a downloaded MP4. Archived JPEG
downloads are community verified on Intelbras Allo wT7 `IDS94B1W` using
`main` commit `1d6d81d` and the explicit `pipelined` variant described below.
See [Tantos archive tests](../COMPATIBILITY.md#tantos-archive-downloads) and
[Intelbras reports](../COMPATIBILITY.md#intelbras-allo-wt7-community-reports)
for the distinct validation scopes; other model/firmware combinations are
unverified.
For terminal selection and scripted downloads with the default protocol, see
the [archive CLI](archive-cli.md). Interactive archive playback/seek is not exposed.

| Method | Returns | Purpose |
| --- | --- | --- |
| `get_record_config_info(channel_id=1)` | `CameraDeviceRecordConfigInfo` | Recording mode, stream, and schedule. |
| `get_record_session_info(start_time=..., end_time=...)` | `CameraDeviceRecordSessionInfo` | Open a read-only archive search session. |
| `get_record_message_info(session_id=...)` | `CameraDeviceRecordMessageInfo` | Read one page for the returned search-session id. |
| `list_record_files(start_time=..., end_time=..., max_pages=32)` | `CameraDeviceRecordListInfo` | Collect archive entries overlapping an inclusive device-local interval, up to a page cap. |
| `watch_archive_events(start_time=..., end_time=...)` | `Iterator[CameraArchiveEvent]` | Poll local archive metadata, suppressing the baseline and duplicates. Not confirmed calls. |
| `get_record_alarm_info(timestamp=...)` | `CameraDeviceRecordAlarmInfo` | Read archive entries associated with an alarm timestamp. |
| `download_record(entry, timeout=30.0, max_bytes=16777216, protocol="default")` | `bytes` | Experimental: download an archived JPEG or H.264 MP4 over LAN TCP, without live preview. |

Time/session arguments shown as `...` are **required strings**. The search
methods and `get_record_alarm_info()` also accept `channel_id=1`,
`file_type="all"` (or `"picture"` / `"video"`), `occur_type="all"`, and
`stream="all"` (or `"main"` / `"sub"`).
The alarm query additionally accepts `alarm_type=None` and `alarm_id=None`.
Archive search sessions and pages (including `list_record_files()` and
`watch_archive_events()`) connect directly to the CGI address without using
system HTTP(S) proxies or following redirects. HTTPS still uses the configured
certificate verification. Other CGI commands keep their existing behavior.
Preserve the device's timestamp convention; archive strings and cloud-history
time bounds are different interfaces and must not be assumed interchangeable.

`list_record_files()` accepts `YYYY-MM-DD HH:MM:SS`, native
`YYYY-MM-DDtHH:MM:SSz`, and legacy `YYYY-MM-DDTHH:MM:SS` (also with a trailing
literal `Z`). These are **device-local wall times**, not UTC timestamps;
offsets/fractions are not accepted, and start must be strictly before end.
Both bounds are inclusive, including an end exactly at midnight.

Internally it searches from `00:00:00` on the first date to `23:59:59` on the
last date in **one native search per selected type**, not one per day, then
filters the returned records back to the requested interval.
This avoids observed Tantos CGI time-of-day filtering;
callers must not replace their own end time with the end of the day. Pictures
are points at their start time; returned videos are retained when their time
span overlaps the interval, even when they start before its lower bound.
Firmware may omit recordings that began before the searched calendar days.
An absent video end is acceptable when the known start proves inclusion or
exclusion; an earlier video with no end cannot be classified reliably.
Unusable or ambiguous timestamps raise `QuiiConnectionError`, not a false
successful empty list.

The default `file_type="all"` is a **logical union of explicit `video` then
`picture` searches**, not a native `all` filter or a retry after an empty reply.
Both must succeed and complete. Either failure stops the sequence and returns
no aggregate `records`; transport/metadata exceptions propagate. An empty
successful subquery is valid. Duplicates are removed by type, channel, filename,
picture index and start time, retaining video-then-picture server order, not a
global timestamp sort. These are two sequential snapshots, not an atomic view.
Use an explicit type to reduce traffic or if the other type is unsupported;
custom native selectors still perform one search unchanged.

The list result exposes filtered `records`, fetched native **unfiltered**
`pages`, and completion information. For logical `all`, `searches["video"]`
and `searches["picture"]` preserve each attempted search's result, including its
real session id and pages. If the first search fails, the second is not attempted
and its key is absent. The aggregate has `session_id=""` and `session=None`:
there is no single native session. Its `pages` concatenate the attempted native
pages. Explicit types retain their native session fields and empty `searches`.
These diagnostics contain private metadata; do not post them unredacted.

Check `result.success` before using records. It requires both `error == 0` and
`completed=True`. A nonzero code has [`result.error_info`](api.md#error-codes);
an incomplete search with code zero has `error_info=None`. `max_pages` must be a
positive integer (not a boolean) and caps each
type's expanded whole-day search, so a narrow requested interval can still
require multiple pages. A page cap is not proof of a complete archive search.
For unchanged native bounds and record metadata, use
`get_record_session_info()` / `get_record_message_info()` directly.
Calendar/day/month queries are not exposed by this API.

## Local Archive Observations

`watch_archive_events()` is a synchronous, LAN-only iterator over **new archive
entries**, not a live ringing subscription. It uses the local CGI
`list_record_files()` path, opening a **fresh search session per selected type
each poll**; an old search session may be a fixed snapshot. It never starts
preview, downloads, cloud authentication, device-setting changes or door commands.

Choose **one** way to create `camera`, then run the polling loop below.

**Local auth code only:** set `CAMERA_DEVICE_HOST` and `AUTH_CODE` in
[`.env`](setup.md#local-archive-observations). No saved file is needed.

```python
from quii_helper import Camera, load_config

config = load_config()
camera = Camera(config=config, connection_mode="lan")
```

**Saved JSON:** set `CAMERA_DEVICE_HOST` and use the file's CGI auth code.
The stream key is not passed to the camera.

```python
from quii_helper import Camera, CameraStreamCredentials, load_config

config = load_config()
saved = CameraStreamCredentials.load("data/stream_credentials.json")
camera = Camera(config=saved.lan_config(config, auth_only=True))
```

**Poll for new entries:** set `CAMERA_CHANNEL` before loading the settings
to select a channel other than 1.

```python
# Replace these bounds with a narrow interval in the device's local clock.
# Include the whole upcoming observation window, not only past timestamps.
for event in camera.watch_archive_events(
    start_time="2026-11-10 12:00:00",
    end_time="2026-11-10 12:10:00",
    channel_id=camera.config.channel,
    file_type="all",  # Two searches per poll: video, then pictures.
    interval_seconds=5,
    duration_seconds=180,
):
    print(event.kind, event.observed_at, event.record.start_time)
```

| Argument | Default and meaning |
| --- | --- |
| `start_time`, `end_time` | Required fixed `YYYY-MM-DD HH:MM:SS` bounds in the **device-local** clock, start before end. No host-timezone assumption or conversion. |
| `interval_seconds` | `5.0`; finite and positive. Reads never overlap. If a read or consumer exceeds the interval, wait another interval instead of catching up in a burst. |
| `duration_seconds` | `180.0`; finite and positive, starting when iteration begins. Stops new polls, not an in-flight poll batch or delivery of its fetched entries. Consumer processing counts toward the budget. |
| `max_seen_records` | `10000`; positive integer cap on unique identities, including the baseline. Stops with an error on overflow, never silently evicts and re-emits old entries. |
| `max_pages` | `32`; positive integer page limit for **each type's search**. A capped/incomplete search is an error, not an empty result. |
| `file_type` | `"all"` combines two explicit searches, `"video"` then `"picture"`, rather than sending native `"all"`. An explicit selector uses one search. |
| Other archive/CGI selectors | Same as `list_record_files()`: `channel_id=1`, `occur_type="all"`, `stream="all"`, `port=80`, `scheme="http"`, `auth_code=None`, `verify_tls=None`, `debug=False`. |

The watcher serializes these human-readable bounds as
`YYYY-MM-DDtHH:MM:SSz` for CGI, matching both original clients. The lowercase
`t` and `z` are literal separators, not a request to convert local time to UTC.
`list_record_files()` then searches whole days and filters to the original
inclusive interval, including when it crosses midnight. Its
`file_type="all"` uses the same two-search policy for direct Python calls,
the watcher and CLI. The watcher delegates once per poll to this common method.

With the watcher's `"all"`, both searches must succeed and complete before the
baseline or any later batch is accepted. There is no partial delivery, native
`"all"` attempt or automatic retry. The shared identity limit covers both types;
duplicates are suppressed even if firmware returns overlapping results. Results
retain video-then-picture query order, not a global timestamp sort. These are
two sequential snapshots, not an atomic view of the device. Use explicit
`"video"` or `"picture"` to reduce traffic or if the other type is unsupported;
the watcher never silently ignores an unsupported type. If the device rejects
a search, the watcher stops with `QuiiConnectionError` including the device
code, name and description.

Configure `CAMERA_DEVICE_HOST` and local `AUTH_CODE`, or pass `device_host` and
`auth_code` to `Camera`. A saved credential file's `auth_code` can be supplied
explicitly; this method does not load or refresh it. No stream key, native
crypto asset or cloud settings are needed for these metadata queries. Prefer
a narrow recent time range: searching the entire archive can take longer than
the polling interval. Server order and channel selectors are firmware-specific.

The first **complete successful** poll batch is the baseline, even if empty; it
emits no entries. With library logging enabled, **Archive baseline ready**
indicates when this finishes. Later unseen identities are emitted once per
iterator run. Deduplication uses type, channel, filename, picture index and
start time, not mutable end time, size, URLs or session-relative record ids.
It is not persisted across runs. Previously unseen old entries may be delayed
history; overwritten or short-lived entries can be missed between polls.

`CameraArchiveEvent.record` contains the original `CameraDeviceRecordFileInfo`;
`observed_at` is aware UTC **observation time**, not ring time. Device timestamps
remain untouched. `kind` is always `"archive_record_added"`. The record is
hidden from the event's repr, but accessing/serializing its metadata can expose
private filenames or URLs. Do not post raw records or enable raw debug logs
in a public report.

`ConfigurationError` reports invalid bounds/settings. `QuiiConnectionError`
stops iteration on a failed/incomplete query, missing usable identity or memory
limit. Errors are never treated as empty history; there is no automatic retry.
Stopping iteration starts no further work, and Ctrl+C interrupts normal polling.

**Recording settings determine coverage.** Enable automatic saving on a call
on the device itself if using this as an observation aid. Both picture and
video metadata are supported, but native file selectors depend on firmware.
On tested Tantos, a native `"all"` query returned no entries where `"video"`
returned two. `list_record_files()` now avoids that filter for all callers by
querying both types explicitly. Low-level session/message methods retain native
selector behavior. An empty result is still not proof that
no call occurred. Disabled saving, missing/full storage or recording failure
may also produce no entry. A video can appear
only after it finishes; pictures might appear earlier, but photo-mode latency
has not been verified. Phone-only recordings are not the monitor archive.
On Tantos, ring-triggered and manually started monitor videos both had
`occur_type="manual"`; it is **not a reliable call classification**. Do not
automatically open a door based on this iterator.

From a configured checkout, run `python -m examples.watch_archive_events` for
an interactive device-clock prompt and a three-minute watch. Like
`examples.lan_rtsp`, it loads `data/stream_credentials.json`; it passes the
file's device id/auth code to a LAN camera, without using the stream key or
fetching credentials. It passes `CAMERA_CHANNEL` as `channel_id`. The library
default is still `channel_id=1` when omitted. Firmware may return a different
channel label; the example prints that label unchanged.
Invalid clock input is retried and Ctrl+C cancels the
prompt or polling. The library method itself still needs only a local host
and auth code, not a JSON file. See
[setup](setup.md#local-archive-observations) and the dated
[Tantos observations](../COMPATIBILITY.md#tantos-archive-observations).

## Archive Downloads And Metadata

Listing and observing archive entries are core operations. The
[experimental](stability.md#experimental-interfaces) Python transfer API
covers both `protocol="default"` and `protocol="pipelined"`.

Entries preserve `picture_index` (`idx`, including zero/leading zeros),
`frame_rate` (`idf`), and `stream` (`ids=1/2` maps to `main/sub` if no explicit
stream is provided), alongside the complete `raw` metadata. `file_size` keeps
the original CGI value (KiB in the inspected apps), not an exact JPEG byte
count. Native `record/datalist/data` entries and `record/page` status are
recognized; an empty `datalist` does not create a phantom file.

`download_record()` requires `connection_mode="lan"`, the device IP/native
`stream_port` (normally `34567`, not the CGI port), and a saved `stream_key` /
`auth_code` pair. Pass an entry from the same device with
`file_type="picture"` or `"video"` and a native `file_name`; pictures also
require `picture_index` (native `idx`).
`entry.url` is ignored. It never opens a preview, contacts the cloud, refreshes
credentials, or saves a permanent result file. JPEG does not need FFmpeg or
temporary files. Video requires FFmpeg on PATH and uses private temporary
files under `Camera(data_dir=...)`, removed on success, failure, and interrupt.

The native `file_name` selects the file and channel; `entry.start_time` selects
the initial Seek when supplied, otherwise the filename start time is used.
Accepted `start_time` syntax is `YYYY-MM-DD[tT ]HH:MM:SS[zZ]?`: device-local
calendar fields, with no timezone conversion even when a `z`/`Z` suffix is
present. UTC offsets are not accepted.

The default sequence is Setup `A9` (byte 9 = 1), Open `02`, Seek `05`, playback
mode `15` (1/1), CPacket payloads, then authenticated EOF `08`.
Only LAN-live AES-256/SHA256 is supported, without separately encrypted media.
Integrity checks cover complete CPacket framing and JPEG SOI/EOI markers,
**not full JPEG decoding**. The transport is closed on success and failure.

`protocol="pipelined"` is an
explicit alternative for firmware such as the Intelbras Allo wT7; it is not
selected automatically. It requires the same LAN
key/auth pair, plus the device's cloud `dynamic_password` and original-app
`oem` in `AutonomousConfig`. The dynamic password is distinct from `auth_code`
and the cloud account password. Pass it explicitly; `load_config()` does not
read a new environment variable for it, and `CameraStreamCredentials.save()`
does not persist it. Use `AutonomousConfig(..., dynamic_password=...)` or
`load_config(dynamic_password=...)` with credentials obtained by your cloud
integration, retaining the configured LAN key/auth pair and OEM. Then call
`camera.download_record(entry, protocol="pipelined")`.

This variant sends Open/Seek/Playback/`07` before reading replies and uses the
`adminapp` dynamic-password/OEM authentication form. JPEG transfers may end at
a structural EOI without EOF `08`; metadata segments, escaped bytes and restart
markers are accounted for, not merely searched for `FF D9`. Complete CPackets
are still required, trailing bytes are rejected, and disconnect alone is not
success. Video still requires EOF `08`. The existing default protocol is the
verified Tantos path; the Intelbras alternative is not a universal replacement.

The Intelbras owner confirmed that this public-API path returned a complete
53,755-byte JPEG that opened and decoded at 1280x720 without FFmpeg errors.
This is an archived picture, not a live snapshot resolution test or evidence
that archived-video download or high-level talk works on Intelbras.

Video is remuxed to MP4 without re-encoding H.264. Native per-frame timestamps
are retained, including variable frame intervals; the search interval or
filename duration is never used to stretch frames. Only the final frame's
duration is inferred from its reported FPS, or previous positive frame intervals
when FPS is absent. Equal timestamps are accepted without dropping frames;
the MP4 muxer may separate them by one container tick. If all timestamps are
equal and FPS is unknown, export fails rather than inventing a duration.
G.711 A-law/mu-law, 8000 Hz mono audio is converted to AAC, including
[frames that report zero channels](audio.md#incoming-channel-count).
Clips without audio remain video-only. Unsupported codecs (including
H.265/AAC input), backwards timestamps or gaps over 30 seconds, or parameter-set and
resolution changes fail explicitly instead of returning a misleading clip.
The retained video-frame count is capped at 65,536 and each access unit at
4,096 NAL units. Native non-media metadata frames E7/E8 are ignored, but their
payload still counts toward the transfer limit.

`timeout` is a positive finite total deadline, including setup, transfer and
MP4 export, not a per-read timeout. `max_bytes` limits received media payload
and the final JPEG/MP4 size, defaulting to 16 MiB. Increase both limits for
longer/larger clips. It is not a limit on peak RAM or temporary disk usage.
An incomplete or oversized clip is rejected, never silently size-truncated.
`ConfigurationError` reports invalid/unsupported metadata, configuration,
or limits before transport; `QuiiConnectionError` reports transport failure or
device rejection; `CameraCaptureError` reports missing, truncated, oversized,
or invalid media, or expiry of the total deadline. `MediaRenderError` reports
missing FFmpeg or failed MP4 export.

Use a LAN `camera` with the [full saved pair](api.md#stream-key-bootstrap-and-persistence),
not the watcher's `auth_only=True` configuration. This example searches the
camera's configured channel (`CAMERA_CHANNEL` with `load_config()`) and downloads
matching pictures into memory. If your device numbers archive channels
differently, pass the archive channel explicitly instead.

```python
from quii_helper import QuiiConnectionError

pictures = camera.list_record_files(
    start_time="2026-10-29t00:00:00z",
    end_time="2026-10-29t23:59:59z",
    channel_id=camera.config.channel,
    file_type="picture",
)
error = pictures.error_info
if error is not None:
    raise QuiiConnectionError(f"Device error {error}")
if not pictures.completed:
    raise QuiiConnectionError("Archive search incomplete")
for entry in pictures.records:
    jpeg_bytes = camera.download_record(entry)
```

Replace the bounds with a narrow interval in the device's local clock. The
literal lowercase `t`/`z` match both vHome and vEye Pro; they do not convert
the clock to UTC. The list method uses the whole-day CGI search and exact
interval filtering described above. The example checks the two conditions
behind `success` separately because failed or incomplete searches can still
contain partial entries.
A successful complete empty search simply downloads nothing.
For videos, query with `file_type="video"`, then pass a returned entry to the
same method, for example `camera.download_record(entry, timeout=120, max_bytes=67108864)`.
The returned bytes are MP4, not a copy of an on-device MP4 file.
