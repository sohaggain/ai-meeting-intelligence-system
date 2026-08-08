from src.services.transcription import vtt_to_plain_text


def test_vtt_to_plain_text_strips_metadata():
    vtt = """WEBVTT

1
00:00:00.000 --> 00:00:02.000
Alice: Let's start the meeting.

2
00:00:02.500 --> 00:00:05.000
Bob: Sounds good.
"""
    result = vtt_to_plain_text(vtt)
    assert "WEBVTT" not in result
    assert "-->" not in result
    assert "Alice: Let's start the meeting." in result
    assert "Bob: Sounds good." in result


def test_vtt_to_plain_text_handles_empty_input():
    assert vtt_to_plain_text("") == ""


def test_vtt_to_plain_text_ignores_blank_lines():
    vtt = "WEBVTT\n\n\n1\n00:00:00.000 --> 00:00:01.000\nHello\n"
    result = vtt_to_plain_text(vtt)
    assert result.strip() == "Hello"
