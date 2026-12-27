# `docker-read/` — read-only Docker API for two readers

One haproxy, two sockets, each with the few `GET` calls its reader makes
([`haproxy.cfg`](haproxy.cfg)). Everything else answers 403.

| Volume | Reader | Why it asks |
|---|---|---|
| `docker-read-caddy` | `seafile-caddy` | builds its site list from container labels |
| `docker-read-promtail` | `loki-promtail` | finds containers and follows their logs |

This stack has to run before the other two: they mount its volumes as
`external`. While it is down, `seafile-caddy` sees no containers and drops every
site; it rebuilds the list within 5 s of the socket coming back.

A reader that starts needing another call shows up as a 403 in its own log; add
the path to its `reads` line.
