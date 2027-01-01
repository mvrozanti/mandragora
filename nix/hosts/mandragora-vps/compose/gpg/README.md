# gpg.mvr.ac

The public PGP key, a form that encrypts a message to it in the sender's
browser, and the owner's inbox.

## Surfaces

| Path | Auth | Purpose |
|---|---|---|
| `GET /` (`Accept: */*`) | none | armored public key, so `curl -s https://gpg.mvr.ac \| gpg --import` works |
| `GET /` (`Accept: text/html`) | none | the page: key and fingerprint, a form to write to the owner, a signature check that answers on paste (`/#check`), terminal commands; all visible at once |
| `GET /pubkey.asc` | none | always the key |
| `POST /inbox` | none, rate-limited | accept one armored `PGP MESSAGE`, as the body or as JSON `{"ciphertext": …}` |
| `GET /api/theme` | none | desktop palette, `?colors=1`, routed by Caddy |
| `GET /messages` | Authelia | the inbox page |
| `/api/messages…` | Authelia | list, fetch, mark read, delete |

The owner paths need `gpg.mvr.ac` in Authelia's rules
(`compose/authelia/config/configuration.yml`). Without a rule Authelia
answers 403 to everyone, the owner included; audit check `29-login-rules`
compares the two. Caddy drops `Remote-User` on every public path and the app
asks for it on every owner path.

## Reading messages

`gpg-inbox` on the desktop opens every unread message with the key in the
local keyring and marks it read. `gpg-inbox list`, `show <id>` and `rm <id>`
do the rest. It talks to `admin.py` over ssh, so the private key never leaves
the desktop and no extra HTTP route exists for it. On the phone, `/messages`
copies a message for an OpenPGP app that holds the key.

A new message posts one notice to the desktop phone-bridge inbox
(`GPG_NOTIFY_URL`), as `share` does. Messages that arrive close together share
a notice, and a sleeping desktop is retried with a growing delay, up to an
hour apart. The notice carries no content.

## What is kept

SQLite at `./data/inbox.db`: the encrypted text, its size, when it arrived,
which key it is for, and whether it was read. The sender's name and contact
travel inside the encrypted text. No address is stored, and uvicorn runs
without an access log, because the page says so to senders.

- A message that is not encrypted to the served key is refused with the right
  fingerprint, so nothing unreadable is ever accepted again.
- `GPG_RATE_PER_MIN` (3) and `GPG_RATE_PER_DAY` (50) per address, in memory.
- `GPG_MAX_MSG_BYTES` (64 KiB) of encrypted text, cut off while it is read.
- `GPG_MAX_MESSAGES` (5000) and `GPG_MAX_TOTAL_BYTES` (256 MiB). When full, the
  oldest *read* messages go first; with none left, new ones are refused.

## Files

| File | Role |
|---|---|
| `app/main.py` | routes, rate limit, notices |
| `app/store.py` | the database and its limits |
| `app/pgp.py` | reads fingerprints and recipients out of PGP packets |
| `app/admin.py` | the database as JSON, for `gpg-inbox` |
| `app/static/pgp-page.js` | the page's crypto, also run by the tests |
| `app/package-lock.json` | the one place that names the OpenPGP.js version |

The fingerprint and the key on the page are filled in from `pubkey.asc` at
start; nothing repeats them by hand.

## Tests

`app/tests/test_gpg.py` runs the real server, the page and `gpg-inbox` against
throwaway keys. One test opens the page in a headless browser, types a message,
sends it, and opens it with gpg and `gpg-inbox`; others send awkward text
through the page's crypto code. It is a build input of the home generation
(`nix/modules/user/gpg-inbox.nix`), so a switch fails when it does.

The build has no access to the real private key. Audit check
`30-published-key-opens` covers that on the desktop: before every commit it
encrypts a line to `pubkey.asc` and opens it with the owner's own keyring. It
takes master's copy of the key, or the branch's own if the branch changes it.

## Deploy

`mandragora-switch` deploys what it lands; by hand, `./deploy.sh` from master.

## Change the key

Re-export it, then land the change:

```bash
gpg --armor --export E25E6E87B72ED1BD3EA9B33B204CE57CFFFC9063 > app/static/pubkey.asc
```

The key needs a signing and an encryption subkey, which the tests check. Keep
the backup current too:

```bash
gpg --armor --export-secret-keys E25E6E87B72ED1BD3EA9B33B204CE57CFFFC9063 | sss set gpg/identity_key
```

Then replace the copies other people find, on GitHub (Settings, SSH and GPG
keys) and at <https://keys.openpgp.org/upload>. Both serve this key since
2027-01-01; before that GitHub handed out the lost 2018 key (`921C…`) for
months, and someone could have encrypted to it.
