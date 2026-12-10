from src import email_composer


def test_compose_text_message():
    composed = email_composer.compose_text_message("Hello deal")
    assert composed.subject == "[Telegram Deal Intake] New Message"
    assert "Hello deal" in composed.body
    assert composed.body.startswith("Received from Telegram:")


def test_compose_forwarded_message_with_sender():
    composed = email_composer.compose_forwarded_message("Deal info", "Jane Founder")
    assert composed.subject == "[Telegram Deal Intake] Forwarded Message"
    assert "Jane Founder" in composed.body
    assert "Deal info" in composed.body


def test_compose_forwarded_message_without_sender():
    composed = email_composer.compose_forwarded_message("Deal info", None)
    assert "Originally forwarded from" not in composed.body
    assert "Deal info" in composed.body


def test_compose_document_message_with_caption():
    composed = email_composer.compose_document_message("Pitch deck for Acme")
    assert composed.subject == "[Telegram Deal Intake] Document Received"
    assert "Pitch deck for Acme" in composed.body


def test_compose_document_message_without_caption():
    composed = email_composer.compose_document_message(None)
    assert "(none)" in composed.body


def test_compose_image_message_with_caption():
    composed = email_composer.compose_image_message("Founder headshot")
    assert composed.subject == "[Telegram Deal Intake] Image Received"
    assert "Founder headshot" in composed.body


def test_compose_image_message_without_caption():
    composed = email_composer.compose_image_message(None)
    assert "(none)" in composed.body
