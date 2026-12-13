"""Storage and namespace tests need small documentation-only snapshots."""
from lib.snapshots import _store, load


def stage(candidate, store, baseline=None):
    return _store(load(candidate), store, baseline)
