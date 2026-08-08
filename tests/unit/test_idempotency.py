from src.core.idempotency import action_item_hash, content_hash


def test_content_hash_deterministic():
    h1 = content_hash("ext-123", "hello world transcript")
    h2 = content_hash("ext-123", "hello world transcript")
    assert h1 == h2


def test_content_hash_differs_on_transcript_change():
    h1 = content_hash("ext-123", "transcript A")
    h2 = content_hash("ext-123", "transcript B")
    assert h1 != h2


def test_content_hash_differs_on_external_id():
    h1 = content_hash("ext-123", "same text")
    h2 = content_hash("ext-456", "same text")
    assert h1 != h2


def test_content_hash_handles_missing_external_id():
    h = content_hash(None, "some transcript")
    assert isinstance(h, str) and len(h) == 64


def test_action_item_hash_case_insensitive():
    h1 = action_item_hash("Send the proposal", "Alice")
    h2 = action_item_hash("send the proposal", "alice")
    assert h1 == h2


def test_action_item_hash_differs_on_owner():
    h1 = action_item_hash("Send the proposal", "Alice")
    h2 = action_item_hash("Send the proposal", "Bob")
    assert h1 != h2
