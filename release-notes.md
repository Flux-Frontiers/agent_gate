# Release Notes: v0.1.1

> Released: 2026-12-29

A maintenance release. The hook, the rules and the mandate format are the same
as in 0.1.0.

## What changed

**The citation has a DOI.** The README, the documentation site and
`CITATION.cff` now carry the Zenodo concept DOI, 10.5281/zenodo.24731110,
which always resolves to the newest archived release.

**The development lock closes 30 security alerts.** All are low or medium and
all are in filelock, which moves to 4.7.0. It comes in through virtualenv, a
development tool. An installed agent-gate never used it, and has no required
dependencies.

## Upgrading

Nothing to do. `pip install -U agent-gate-hook` brings the new version number.
An existing mandate and hook configuration work as they are.

---

_Full changelog: [CHANGELOG.md](CHANGELOG.md)_
