# `microbin/` — RETIRED 2026-11-29

**Status:** dead. Replaced by text paste inside the [`share/`](../share) stack,
which now serves `share.mvr.ac/p/<token>` for public, unauthenticated paste
links (the old `clip.mvr.ac` / `paste.mvr.ac` / `p.mvr.ac`). The microbin
container is removed from the VPS; `share.mvr.ac` serves both paste and file
drop.

## Why

microbin's whole domain sat behind Authelia `two_factor`, so a paste link
handed to someone hit a login wall — defeating the point of a share link.
Rather than keep a second app whose links were gated by default, paste moved
into `share`, where download and paste links are public and only the owner's
drop/paste/inbox surfaces are gated. Shared links are public by default; auth
is opt-in, never the default.
