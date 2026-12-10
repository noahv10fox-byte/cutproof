from __future__ import annotations

import pytest

import cutproof


def test_lazy_exports_are_available():
    for name in cutproof.__all__:
        assert getattr(cutproof, name) is not None


def test_unknown_export_raises_attribute_error():
    with pytest.raises(AttributeError, match="does_not_exist"):
        _ = cutproof.does_not_exist
