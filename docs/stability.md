# API Stability And Upgrades

[Documentation](README.md) | [Camera API](api.md) | [Changelog](../CHANGELOG.md) | [Device compatibility](../COMPATIBILITY.md)

**Current status: pre-1.0.** Pin the package version in deployed applications.
Use the documentation at the corresponding Git tag. A published API does not
guarantee that every firmware implements the underlying operation.

## What Applications Can Rely On

| Interface | Compatibility boundary |
| --- | --- |
| Python | Import from `quii_helper`. The public surface is the root `__all__` list, documented constructors, functions, methods, properties, model fields and exception classes. Use named arguments for options. |
| Configuration | Documented environment names, aliases, precedence and defaults. Loading a file remains explicit in Python. LAN playback with a saved key does not log in to the cloud or refresh credentials. |
| CLI | Documented commands, options, exit codes and versioned JSON formats. Do not parse human-readable tables, prompts, debug output or exception text. |
| Saved files | Keep the original credentials and archive exports private. Readers check their format version. A readable file does not prove that a key is still valid, an IP matches a device or a recording still exists. |

Internal module paths, private attributes, raw vendor payloads, wire formats
and diagnostic tools are not stable interfaces. For example, prefer
`from quii_helper import CameraAudioFrame` over importing a media submodule.

**Experimental:** [audio and conversation](audio.md), [cloud call history](api.md#incoming-call-history-experimental)
and [archive download](archive-api.md#archive-downloads-and-metadata) may
change independently of the stable surface. This also applies to an API
explicitly marked experimental in the reference. Do not infer a live call
from an archive entry, or physical access from a command acknowledgement.

## Change Policy

- Before 1.0, patch releases target compatible fixes. A minor release can
  change an interface; check the changelog for migration steps before upgrading.
- Starting with 1.0, compatible additions can arrive in minor releases.
  Removing or renaming a stable API, requiring a new argument or changing a
  documented default incompatibly requires a major release. Deprecate the old
  path first, document the replacement and retain it for at least one minor
  release before removal. Use `DeprecationWarning` for deprecated Python calls.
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
| Archive scripts | Keep [private JSON exports](archive-cli.md#from-a-script). Use the same device and list for row selection. For the [watcher example](setup.md#local-archive-observations), verify `CAMERA_CHANNEL`: firmware may label recordings differently. |

For maintainers, the [release checklist](../RELEASE_CHECKLIST.md) distinguishes
offline tests, installed artifacts and manual device validation.
