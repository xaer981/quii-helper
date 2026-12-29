from quii_helper.diagnostics.wrapped.payload.probe_state import (
    leading_annexb_payload,
    payload_embedded_probe_context,
)
from quii_helper.diagnostics.wrapped.tail.probe import CONTAINER_PROBE_MARKER


class WrappedPayloadProbeStateTests:
    def test_payload_embedded_probe_context_returns_none_without_marker(
        self,
    ) -> None:
        assert (
            payload_embedded_probe_context(
                b"payload", marker=CONTAINER_PROBE_MARKER
            )
            is None
        )

    def test_payload_embedded_probe_context_preserves_offsets_and_leading(
        self,
    ) -> None:
        payload = (
            b"prefix"
            + b"\x00\x00\x00\x01"
            + b"g"
            + CONTAINER_PROBE_MARKER
            + b"tail"
        )

        context = payload_embedded_probe_context(
            payload, marker=CONTAINER_PROBE_MARKER
        )

        assert context is not None
        assert context is not None
        assert (
            payload.index(CONTAINER_PROBE_MARKER) == context["marker_offset"]
        )
        assert b"prefix" + b"\x00\x00\x00\x01" + b"g" == (context["leading"])
        assert 6 == context["leading_start_code4_at"]
        assert 7 == context["leading_start_code3_at"]
        assert b"\x00\x00\x00\x01g" == context["leading_annexb_payload"]

    def test_leading_annexb_payload_prefers_four_byte_start_code(
        self,
    ) -> None:
        leading = b"xx\x00\x00\x00\x01g\x00\x00\x01h"

        assert b"\x00\x00\x00\x01g\x00\x00\x01h" == (
            leading_annexb_payload(leading, start4=2, start3=3)
        )

    def test_leading_annexb_payload_keeps_earlier_three_byte_sps(self):
        stream = b"\x00\x00\x01gsps\x00\x00\x00\x01hpps"
        context = payload_embedded_probe_context(
            b"prefix" + stream + CONTAINER_PROBE_MARKER,
            marker=CONTAINER_PROBE_MARKER,
        )
        assert context["leading_annexb_payload"] == stream

    def test_leading_annexb_payload_restores_preceding_zero_for_3byte_code(
        self,
    ) -> None:
        leading = b"x\x00\x00\x01g"

        assert b"\x00\x00\x01g" == (
            leading_annexb_payload(leading, start4=-1, start3=2)
        )

    def test_leading_annexb_payload_handles_missing_start_code(self) -> None:
        assert b"" == (leading_annexb_payload(b"abc", start4=-1, start3=-1))
