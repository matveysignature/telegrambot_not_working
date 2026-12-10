from src.auth import Authorizer


def test_authorized_user_is_allowed():
    authorizer = Authorizer(frozenset({111, 222}))
    assert authorizer.is_authorized(111) is True


def test_unauthorized_user_is_denied():
    authorizer = Authorizer(frozenset({111, 222}))
    assert authorizer.is_authorized(333) is False


def test_empty_allowlist_denies_everyone():
    authorizer = Authorizer(frozenset())
    assert authorizer.is_authorized(111) is False
