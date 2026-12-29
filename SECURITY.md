# Security Policy

[Project Overview](README.md) | [Setup](docs/setup.md) | [Contributing](CONTRIBUTING.md)

## Supported Versions

Security fixes are shipped in the latest release, without separate backports.
Security and data-loss fixes may reject previously accepted unsafe input,
including on the stable core API. See the [change policy](docs/stability.md#change-policy)
and the [Changelog](CHANGELOG.md) for exceptions and required actions.

## Sensitive Material

Users supply credentials and APK assets from software/devices they are
authorized to use. Never share real `.env` files, asset contents, extracted
certificates/private keys/native libraries, account tokens, raw traffic, or
camera media in issues, pull requests, fixtures, or release archives.
Saved stream-credential JSON is also sensitive: it holds a reusable key/auth
pair in plaintext, not an encrypted vault. Keep it in a private ignored
directory (`0600` on Unix; restrict the containing Windows folder ACL).

Git ignores `.env` variants, `assets/*`, `data/*`, and generated media/logs.
The empty `.env.example` and `.gitkeep` files are intentional exceptions.
Ignore rules do not remove material already committed; review history with
a scanner and rotate affected credentials after an exposure.

## Runtime Boundaries

- RTSP has no authentication or TLS. Its default listener is loopback-only;
  restrict any explicit LAN listener and never expose it publicly.
- LAN-only is the default: no cloud login, automatic
  key renewal or P2P fallback. Bootstrap is a separate explicit cloud operation.
  This policy does not block the camera's own WAN traffic or establish a key TTL.
- Cloud HTTP endpoints require HTTPS and do not follow redirects. Disabling
  certificate verification does not enable plain HTTP for cloud requests.
  Local CGI has its own scheme selection; prefer HTTPS when available.
- HTTPS certificate verification and cloud/P2P MQTT hostname verification
  are enabled by default, including in `quii_helper.main`. Opting out weakens
  authenticity. See [TLS guidance](docs/setup.md#cloud-region-and-auth-url).
- DEBUG logging masks known XML/JSON credential fields and suppresses
  unparseable bodies. Model representations omit sensitive fields, but
  raw attributes and serialized objects still contain the original values.
  Treat all diagnostics as private until reviewed.
- Door commands have physical effects. An acknowledged command is not proof
  of movement; a timeout may leave an unknown outcome. Do not retry blindly.
- Opening experimental LAN talk reserves audio resources and can interrupt
  an intercom call **before any sound is sent**. Require an explicit user
  action, including for [application audio](docs/audio.md#send-pcm-during-rtsp-experimental).
  `Camera.talk()` and `session.start_talk_sender()` send caller-supplied PCM
  without opening a microphone. `Camera.converse()` and `session.start_talk()`
  use audio devices on the Python host, not the RTSP viewer. Use headphones:
  no acoustic echo cancellation is provided. Talk sessions do not save or
  log the PCM they transmit.
- RTSP alone never starts talk. Only one talk mode can use a preview;
  `session.stop_talk()` releases it without stopping video. Do not retry
  interrupted speech automatically: the listener may have heard part of it.
- Cloud history is not a live subscription or a sufficient access-control
  signal by itself. Authentication, freshness/deduplication, and authorization
  policy belong to the embedding application.
- Local archive observations are not confirmed calls. Device recording
  settings and storage determine coverage; `manual` also occurs for manually
  started recordings. Never use archive additions alone to authorize unlocking.
- Validate caller-supplied output paths; explicit paths can leave `data_dir`.
- Native-asset fingerprints check a supported layout, not APK trustworthiness.

## Reporting Vulnerabilities

Do not publish exploit details, secrets, account data, or private camera
material in a public issue. Use the repository's
[Security tab](https://github.com/xaer981/quii-helper/security) to submit a
private report if a **Report a vulnerability** option is available.

If no private channel is available, open an issue **only to request a
private security contact**, without reproduction steps, affected credentials,
or technical vulnerability details. Wait for a private channel before sending
the report. This is a reporting limitation, not an invitation to disclose
sensitive details publicly.
