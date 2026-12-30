import argparse
import importlib
from unittest.mock import patch

import pytest

import quii_helper
from quii_helper import cli

ROOT_PUBLIC_API = [
    "AssetMissingError",
    "AudioDeviceError",
    "AutonomousConfig",
    "Camera",
    "CameraArchiveEvent",
    "CameraAudioFrame",
    "CameraAudioStream",
    "CameraConversationSession",
    "CameraTalkSender",
    "CameraTalkSession",
    "CameraCallEvent",
    "CameraCallEventPage",
    "CameraCaptureError",
    "CameraCaptureResult",
    "CameraProbeAudio",
    "CameraProbeResult",
    "CameraProbeVideo",
    "CameraStreamCredentials",
    "CameraDoorOpenResult",
    "CameraDeviceAllInfo",
    "CameraDeviceAlarmChannel",
    "CameraDeviceAlarmChannelInfo",
    "CameraDeviceAlarmInputChannel",
    "CameraDeviceAlarmInputInfo",
    "CameraDeviceAlarmMotionDetectionInfo",
    "CameraDeviceAlarmScheduleDay",
    "CameraDeviceAlarmScheduleInfo",
    "CameraDeviceAlarmScheduleSlot",
    "CameraDeviceAlarmVideoLostInfo",
    "CameraDeviceAlarmVideoShelterInfo",
    "CameraDeviceAlarmDetailChannelInfo",
    "CameraDeviceAlarmDetailInfo",
    "CameraDeviceAlarmDetailIntervalInfo",
    "CameraDeviceAlarmDetailLevelInfo",
    "CameraDeviceAlarmDetailRegionInfo",
    "CameraDeviceAlarmDetailSmartFilterInfo",
    "CameraDeviceAlarmStatusInfo",
    "CameraDeviceAudioSessionInfo",
    "CameraDeviceAudioVolumeInfo",
    "CameraDeviceAudioVolumeRange",
    "CameraDeviceAttachmentAlarm",
    "CameraDeviceAttachmentChannel",
    "CameraDeviceAttachmentElevator",
    "CameraDeviceAttachmentInfo",
    "CameraDeviceAttachmentLock",
    "CameraDeviceAttachmentProfile",
    "CameraDeviceAttachmentSmartSwitch",
    "CameraDeviceCapabilitiesInfo",
    "CameraDeviceCityCoordinateInfo",
    "CameraDeviceCommandStatus",
    "CameraDeviceBabysitterStateInfo",
    "CameraDeviceFloodlightInfo",
    "CameraDeviceFloodlightScheduleDayInfo",
    "CameraDeviceFloodlightScheduleInfo",
    "CameraDeviceFloodlightSchedulePlanInfo",
    "CameraDeviceFloodlightScheduleTimeInfo",
    "CameraDeviceFloodlightSwitchInfo",
    "CameraDeviceFpsChannelInfo",
    "CameraDeviceFpsInfo",
    "CameraDeviceGeneralInfo",
    "CameraDeviceHardwareInfo",
    "CameraDeviceHumanTraceInfo",
    "CameraDeviceInfo",
    "CameraIotCommandSupportInfo",
    "CameraDeviceLanInfo",
    "CameraDeviceLightInfo",
    "CameraDeviceLightItemInfo",
    "CameraDeviceLightRoomInfo",
    "CameraDeviceMoveDetectionInfo",
    "CameraDeviceMotionDetectionInfo",
    "CameraDeviceNetworkBaseAbility",
    "CameraDeviceNetworkBaseInfo",
    "CameraDeviceNetworkInfo",
    "CameraDeviceNetworkTransferPolicy",
    "CameraDeviceJsonFpsModeInfo",
    "CameraDeviceLockInfo",
    "CameraDeviceLockStatusInfo",
    "CameraDeviceLockTimeInfo",
    "CameraDevicePirConfigInfo",
    "CameraDevicePirScheduleDayInfo",
    "CameraDevicePirScheduleSlotInfo",
    "CameraDeviceProductInfo",
    "CameraDeviceQrCodeInfo",
    "CameraDeviceRecordAlarmInfo",
    "CameraDeviceRecordConfigInfo",
    "CameraDeviceRecordFileInfo",
    "CameraDeviceRecordListInfo",
    "CameraDeviceRecordMessageInfo",
    "CameraDeviceRecordScheduleTime",
    "CameraDeviceRecordSessionInfo",
    "CameraDevicePtzPreset",
    "CameraDevicePtzPresetInfo",
    "CameraDevicePtzStateInfo",
    "CameraDeviceProfile",
    "CameraDeviceScreenFlipInfo",
    "CameraDeviceShadowInfo",
    "CameraDeviceShadowState",
    "CameraDeviceShadowSwitchState",
    "CameraDeviceSmartLightInfo",
    "CameraDeviceSmartLightItem",
    "CameraDeviceSmartSwitchChannelInfo",
    "CameraDeviceSmartSwitchInfo",
    "CameraDeviceSmartSwitchItemInfo",
    "CameraDeviceSmartSwitchRoomInfo",
    "CameraDeviceThirdPartyPushInfo",
    "CameraDeviceThirdPartyPushScheduleDayInfo",
    "CameraDeviceThirdPartyPushScheduleSlotInfo",
    "CameraDeviceSoundLightChannelInfo",
    "CameraDeviceSoundLightInfo",
    "CameraDeviceStorageInfo",
    "CameraDeviceStreamKeyInfo",
    "CameraDeviceTfCardDiskInfo",
    "CameraDeviceTfCardInfo",
    "CameraDeviceStreamProfile",
    "CameraDeviceTimeInfo",
    "CameraDeviceTimeTitleInfo",
    "CameraDeviceUpgradeProcessInfo",
    "CameraDeviceUpgradeStatusInfo",
    "CameraDeviceUpgradeVersionInfo",
    "CameraDeviceVideoChannelInfo",
    "CameraDeviceVideoConfigInfo",
    "CameraDeviceVideoSwitchInfo",
    "CameraDeviceVoiceFileInfo",
    "CameraDeviceVoiceMessageInfo",
    "CameraDeviceWifiListInfo",
    "ConfigurationError",
    "DeviceErrorInfo",
    "LanDeviceCandidate",
    "MediaRenderError",
    "PreviewCaptureSettings",
    "QuiiConnectionError",
    "QuiiHelperError",
    "RuntimeCredentials",
    "load_config",
]

ROOT_INTERNAL_NAMES = [
    "CameraConnector",
    "CameraPreviewApplication",
    "CameraPreviewSession",
    "DirectKcpQuiiTunnel",
    "MqttP2PBootstrap",
    "P2PConnectRequest",
    "P2PConnectResponse",
    "PreviewArtifactManager",
    "PreviewCapturePipeline",
    "PreviewOutputWriter",
    "PreviewPacketProcessor",
    "PreviewPipelineFactory",
    "QuiiClient",
    "RbUdpQuiiTunnel",
    "TcpLiveProbeCapture",
    "TcpProbeRunner",
    "TcpSocketTransport",
    "TunnelPacketStream",
    "aes_cbc_crypt",
    "assemble_h264_stream_from_messages",
    "build_live_keepalive_packet",
    "build_live_play_packet",
    "build_live_setup_packet",
    "create_request_session_id",
    "create_session_flag",
    "decode_quii_blob",
    "open_direct_preview",
    "write_h264_stream",
]

EXPORT_PACKAGES = (
    "quii_helper",
    "quii_helper.cloud.alarms",
    "quii_helper.cloud",
    "quii_helper.device",
    "quii_helper.device.json_cgi",
    "quii_helper.diagnostics",
    "quii_helper.diagnostics.wrapped",
    "quii_helper.devtools",
    "quii_helper.direct",
    "quii_helper.io",
    "quii_helper.media",
    "quii_helper.preview",
    "quii_helper.protocols",
    "quii_helper.protocols.mqtt",
    "quii_helper.protocols.p2p",
    "quii_helper.protocols.quii",
    "quii_helper.protocols.rbudp",
    "quii_helper.protocols.tcp",
    "quii_helper.protocols.ust",
    "quii_helper.streaming",
    "quii_helper.streaming.h264",
    "quii_helper.streaming.rtp",
    "quii_helper.streaming.rtsp",
    "quii_helper.camera.device_json_cgi",
)


class PublicApiTests:
    def test_root_exported_symbols_import(self) -> None:
        failures = []
        for name in quii_helper.__all__:
            try:
                getattr(quii_helper, name)
            except Exception as exc:  # pragma: no cover - failure details
                failures.append((name, type(exc).__name__, str(exc)))

        assert [] == failures

    def test_root_all_matches_static_public_api(self) -> None:
        assert ROOT_PUBLIC_API == quii_helper.__all__

    def test_export_packages_import_all_symbols(self) -> None:
        failures = []
        for package_name in EXPORT_PACKAGES:
            package = importlib.import_module(package_name)
            for name in package.__all__:
                try:
                    getattr(package, name)
                except Exception as exc:  # pragma: no cover - failure details
                    failures.append(
                        (package_name, name, type(exc).__name__, str(exc))
                    )

        assert [] == failures

    def test_root_package_uses_static_exports(self) -> None:
        assert not hasattr(quii_helper, "__getattr__")

    def test_root_package_does_not_export_internal_api(self) -> None:
        for name in ROOT_INTERNAL_NAMES:
            assert not hasattr(quii_helper, name)


ARCHIVE_OPTIONS = (
    "--credentials --output --date --from --to --channel --type --occur-type "
    "--stream --max-pages --scheme --cgi-port"
)


def _registered_options(command):
    """Capture the selected parser before dispatch, without parsing help text."""
    with (
        patch.object(
            argparse.ArgumentParser, "print_help", autospec=True
        ) as show,
        pytest.raises(SystemExit) as result,
    ):
        cli.main([*command.split(), "--help"])
    assert result.value.code == 0
    show.assert_called_once()
    parser = show.call_args.args[0]
    return set(parser._option_string_actions)


@pytest.mark.parametrize(
    "command,options",
    [
        ("bootstrap", "--output --overwrite"),
        ("doctor", "--credentials"),
        ("probe", "--credentials --seconds --json"),
        ("rtsp", "--credentials --port --reconnect"),
        ("archive list", ARCHIVE_OPTIONS + " --json"),
        (
            "archive download",
            ARCHIVE_OPTIONS + " --from-list --index --timeout --max-bytes",
        ),
    ],
)
def test_released_cli_options(command, options, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert set(options.split()) <= _registered_options(command)


def test_option_mentioned_in_help_is_not_registered(monkeypatch, tmp_path):
    from quii_helper.cli import archive_download

    def renamed(parser):
        parser.add_argument("--date", help="Instead of --from/--to")
        parser.add_argument("--until", dest="end")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        archive_download, "add_archive_search_options", renamed
    )
    options = _registered_options("archive download")
    assert "--until" in options
    assert "--to" not in options
    assert "--to" in _registered_options("archive list")
