# App Settings And Discovery

[Documentation](README.md) | [First cloud setup](setup.md#first-run-fetch-and-save) | [LAN playback](setup.md#later-runs-load-and-view-locally)

Already have the saved key/auth pair? [Start locally](setup.md#later-runs-load-and-view-locally).
You do not need to extract any files or contact the cloud for LAN playback.

| What is missing? | Where to start |
| --- | --- |
| App identifiers or service URL | [Find app constants](#finding-apk-constants) in the app that works with your device. |
| Region ID or auth endpoint | Check your app or run [service discovery](#discovering-cloud-values). Requires TLS assets and contacts the vendor cloud. |
| Files for cloud history or P2P preview | See [required assets](#required-assets). |
| Nothing: all ten settings are known | Return to [bootstrap](setup.md#cloud-bootstrap-command). No APK files required. |

Only inspect software and devices you are authorized to use. Keep the APK,
extracted files and account information private.

## Required Assets

For **cloud/P2P** preview/RTSP, put these files in the application's `assets/`
directory. Direct LAN playback with supplied credentials does not read them:

```text
assets/
  ca.pem
  client.pem
  client.txt
  libqv-p2p-v2.so
```

| File | Source and purpose |
| --- | --- |
| `ca.pem` | Vendor CA material used for service discovery; look in APK assets/resources. |
| `client.pem` | Vendor client certificate for mutual TLS service discovery. |
| `client.txt` | Matching client private key; do not publish or paste its contents. |
| `libqv-p2p-v2.so` | `lib/arm64-v8a/libqv-p2p-v2.so` from the verified vHome 2.2 build; read for crypto tables. |

Cloud call history uses the three service-discovery certificate/key files above,
but does **not** read `libqv-p2p-v2.so`. A saved stream key alone cannot replace
the cloud settings or discovery credentials.

Use [JADX](https://github.com/skylot/jadx) for Java sources and
[Apktool](https://apktool.org/docs/cli-parameters/) for resources. For example,
with these tools already installed, decode an authorized `vendor.apk` into
ignored working directories:

```shell
jadx -d data/apk-java vendor.apk
apktool d vendor.apk -o data/apk-resources
```

In these outputs, inspect `data/apk-java/sources/` for Java classes and
`data/apk-resources/assets/`, `res/raw/`, and `lib/arm64-v8a/` for resources.
Some other decompilers name the source directory `java_src/`. Resource names
can vary; follow the application's certificate-loading code rather than
renaming an unrelated key or certificate.

The `.so` is read as data, **never loaded or executed**. Use the verified
`arm64-v8a` file on every host architecture. The loader validates its ELF/table
profile; another ABI, truncated file, or incompatible build raises
`AssetMissingError`. The fallback location
`assets/lib/arm64-v8a/libqv-p2p-v2.so` is also accepted.

Other APK builds are not automatically supported. The fingerprints validate
compatibility, not APK provenance. See
[Native Crypto Asset Validation](protocol-notes.md#native-crypto-asset-validation).
You can choose another application asset directory with `load_config(assets_dir=...)`
or `Camera(assets_dir=...)`; nothing belongs inside `site-packages`.

## Finding APK Constants

Begin with the app that successfully connects to your device. Do not copy
another user's account details, device id, or region-specific constants.

| Value | Where to look |
| --- | --- |
| `CLOUD_SERVICE_URL` | The base address passed to native service discovery (`/mst/query`), not the user-login URL. Trace P2P/service initialization. |
| `CAMERA_OEM`, `CAMERA_APP_ID`, `CAMERA_CLIENT_TYPE` | Application/SDK initialization and cloud request headers. Search for OEM, app-id, and client-type setters and trace their callers. |
| `CLOUD_AUTH_URL`, `IP_REGION_ID` | The app's selected cloud region or the [discovery helper](#discovering-cloud-values). |
| `CLOUD_AUTH_VERSION` | The XML header version selected by the app's auth implementation; leave empty only where that app uses the unversioned variant. |
| `DEVICE_ID` | Your device's account entry, label/QR data, or app device details. Do not confuse it with a client UUID. |
| `AUTH_CODE` | The device binding/CGI authentication value used by the app's local request header; not the cloud password or door password. |
| `UNLOCK_PASSWORD` | The separately configured door-opening password. Needed only for explicit door control. |

Useful classes in the inspected vHome source include `QvP2PClientV2`,
`UserApi`, and the userauth request `Header`. Class/package names and
obfuscation vary between builds. An IDE's find-references view helps trace
an initializer value back to the app configuration.

The discovery helper does **not** decompile the APK or recover every setting.
Extract its prerequisite values and TLS assets first. If the app keeps a value
only in native code, inspect that build in Ghidra rather than guessing a default.
Do not paste extracted passwords, private keys, or account traffic into an issue.

## Discovering Cloud Values

Run this only from a [checkout](setup.md#using-a-checkout) or extracted source
distribution. Before running, fill **`CLOUD_SERVICE_URL`, `CAMERA_OEM`, and
`CLOUD_CLIENT_UUID`** in `.env`, and install the TLS files in `assets/`.
This discovery step does not need the cloud account password.

```shell
python -m examples.discover_env_values
```

Copy the returned `IP_REGION_ID` and recommended `CLOUD_AUTH_URL` into `.env`.
If no usable HTTPS auth address is returned, check the endpoint in your app.
The helper does not print raw service parameters or discover your app id,
client type, device credentials, or door password.

For a pip-only application, use a separate checkout to run this helper, then
transfer only the needed settings/assets into your application directory.
Do not edit the installed library to add personal constants.

Return to [first-run configuration](setup.md#first-run-fetch-and-save)
before requesting a key.
