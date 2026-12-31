import math

import opentimelineio as otio
import pytest

from filmtool.mixer import (
    AutomationLane, AutomationMode, AutomationPoint, ChannelStrip,
    MixerState, Send, constant_power_pan, db_to_linear, get_mixer, set_mixer,
)


def mixer():
    state = MixerState()
    state.add_channel(ChannelStrip("master", "Master", kind="master"))
    state.add_channel(ChannelStrip("dialogue", "Dialogue", output_id="master"))
    state.add_channel(ChannelStrip("music", "Music", kind="music", output_id="master"))
    return state


def test_db_conversion_and_constant_power_pan():
    assert db_to_linear(0) == pytest.approx(1.0)
    assert db_to_linear(-6.020599913) == pytest.approx(0.5)
    assert db_to_linear(-math.inf) == 0
    left, right = constant_power_pan(0)
    assert left == pytest.approx(math.sqrt(0.5))
    assert right == pytest.approx(math.sqrt(0.5))
    assert constant_power_pan(-1) == pytest.approx((1.0, 0.0))
    assert constant_power_pan(1) == pytest.approx((0.0, 1.0))


def test_routing_and_feedback_loop_rejection_is_transactional():
    state = mixer()
    state.add_channel(ChannelStrip("fx", "FX Return", kind="submix", output_id="master"))
    state.add_send("dialogue", Send("fx", -9, pre_fader=True))
    with pytest.raises(ValueError, match="feedback loop"):
        state.add_send("fx", Send("dialogue"))
    assert state.get_channel("fx").sends == []


def test_unknown_route_rejected():
    state = mixer()
    with pytest.raises(ValueError, match="unknown send target"):
        state.add_send("dialogue", Send("missing"))


def test_mute_solo_and_solo_safe():
    state = mixer()
    state.get_channel("dialogue").solo = True
    state.get_channel("music").solo_safe = True
    assert state.audible("dialogue")
    assert state.audible("music")
    assert state.audible("master")
    state.get_channel("music").muted = True
    assert not state.audible("music")


def test_automation_frame_interpolation_and_recording():
    lane = AutomationLane("gain_db", [
        AutomationPoint(0, -12.0), AutomationPoint(100, 0.0)
    ])
    assert lane.evaluate(50, -6.0) == pytest.approx(-6.0)
    lane.record(50, -3.0)
    assert lane.evaluate(50, 0.0) == pytest.approx(-3.0)
    lane.mode = AutomationMode.OFF
    assert lane.evaluate(50, -8.0) == -8.0


def test_automation_requires_strictly_increasing_frames():
    lane = AutomationLane("pan", [
        AutomationPoint(10, -0.5), AutomationPoint(10, 0.5)
    ])
    with pytest.raises(ValueError, match="strictly increasing"):
        lane.validate()


def test_mixer_state_round_trips_in_otio_metadata():
    timeline = otio.schema.Timeline(name="mix")
    state = mixer()
    state.get_channel("dialogue").sends.append(Send("master", -18, pre_fader=False))
    state.get_channel("dialogue").automation["gain_db"] = AutomationLane(
        "gain_db", [AutomationPoint(0, -6.0), AutomationPoint(24, 0.0)]
    )
    set_mixer(timeline, state)
    restored = get_mixer(timeline)
    assert restored is not None
    assert restored.get_channel("dialogue").sends[0].level_db == -18
    assert restored.get_channel("dialogue").automation["gain_db"].evaluate(12, 0) == -3


def test_insert_order_is_preserved():
    channel = ChannelStrip("master", "Master", kind="master",
                           inserts=[{"name": "equalizer"}, {"name": "acompressor"}])
    state = MixerState(channels={"master": channel})
    restored = MixerState.from_metadata(state.to_metadata())
    assert [node["name"] for node in restored.get_channel("master").inserts] == [
        "equalizer", "acompressor"
    ]



def test_failed_channel_addition_rolls_back_state():
    state = mixer()
    with pytest.raises(ValueError, match="unknown output route"):
        state.add_channel(ChannelStrip(
            "broken", "Broken", output_id="missing",
        ))
    assert "broken" not in state.channels
    state.validate()


def test_ffmpeg_automation_expression_interpolates_and_holds():
    from filmtool.mixer import (
        AutomationLane, AutomationMode, AutomationPoint,
        ffmpeg_automation_expression,
    )
    lane = AutomationLane(
        "gain_db",
        [AutomationPoint(0, -12.0), AutomationPoint(30, 0.0), AutomationPoint(60, -6.0)],
        AutomationMode.READ,
    )
    expression = ffmpeg_automation_expression(lane, -3.0, 30.0)
    assert "if(lt" in expression
    assert "/(1)" in expression
    assert "-12" in expression
    assert "-6" in expression


def test_ffmpeg_automation_expression_off_mode_uses_default():
    from filmtool.mixer import (
        AutomationLane, AutomationMode, AutomationPoint,
        ffmpeg_automation_expression,
    )
    lane = AutomationLane("gain_db", [AutomationPoint(0, -12.0)], AutomationMode.OFF)
    assert ffmpeg_automation_expression(lane, -3.0, 24.0) == "-3"


def test_ffmpeg_automation_expression_rejects_boolean_gain():
    from filmtool.mixer import (
        AutomationLane, AutomationPoint, ffmpeg_automation_expression,
    )
    lane = AutomationLane("gain_db", [AutomationPoint(0, True)])
    with pytest.raises(ValueError, match="numeric"):
        ffmpeg_automation_expression(lane, 0.0, 30.0)
