# jar: a cookie jar

The "jar" step of the "cookies" item of `docs/STAGE5.md` (wave 18): the storage model of RFC 6265
section 5.3 and the Cookie header of section 5.4, in memory (nothing is written to the store). It
is pure (no I/O) and `#![total]`: every function terminates and never panics. No `unsafe`,
axioms, unproved items or `#[unconfined]`. Set-Cookie headers are read by `wire`
(`wire::parse_set_cookie`, `system/wire/README.md`).

```
tools/rbuild build //jar/...   # the verdict
tools/rbuild test //jar:all    # 6 unit tests
```

## API

`src/lib.rt`; specs `specs/Cookies.antt` (the jar), `specs/Props.antt` (what it guarantees);
lemmas `lemmas/Jar.antt`; answers `proofs/Jar.antt`.

```rust
pub struct Cookie { pub name, pub value, pub domain, pub path: Vec<u8>, pub host_only, pub secure,
                    pub http_only: bool, pub expiry: Option<u64> }
pub struct Jar { pub cookies: Vec<Cookie> }          // oldest first
impl Jar {
    pub fn new() -> Jar
    pub fn set(&mut self, host: &[u8], path: &[u8], now: u64, sc: &SetCookie)
    pub fn take(&mut self, host: &[u8], path: &[u8], now: u64, headers: &[Header])  // every Set-Cookie
    pub fn sent(&self, host: &[u8], path: &[u8], https: bool, now: u64) -> Vec<Cookie>
    pub fn header(&self, host: &[u8], path: &[u8], https: bool, now: u64) -> Vec<u8>  // empty: none
    pub fn len(&self) -> usize
    pub fn copy(&self) -> Jar                                                    // ≡ self
}
pub fn same, domain_match, settable, default_path, path_match, expired, copy_cookie
```

`host` is the request's host (any case; the jar lower-cases it), `path` the request's path as
`wire::parse_url` gives it (the query, after `?`, is not part of it for cookies), `now` the session
clock in seconds since 1970 (UTC).

Users: `fetch` holds a jar in each `Fetch`. Each request carries `header(...)`, and each response
(redirects included) goes through `take(...)`. `nav`'s `Session` keeps the jar between fetches.
See those READMEs.

The model (`specs/Cookies.antt`):
- **The cookie a Set-Cookie makes** (`made`): name and value over 4096 bytes together: ignored. No
  Domain (or an empty one): host-only, for the request host. A Domain that is not `settable` (one
  label, or a listed public suffix): host-only if it is the request host itself (RFC 6265 5.3 step
  5), else ignored. Any other Domain: for that domain if the request host domain-matches it, else
  ignored. Path: the attribute, or `default_path` of the request path (5.1.4). Expiry: Max-Age
  wins (0 means the earliest time; else `now + Max-Age`, saturating), then Expires, else a
  session cookie (`None`, kept until the jar goes).
- **Storing** (`store`): a cookie already expired only removes the cookie with its key (name,
  domain, path) and is not stored (how a server deletes one); otherwise it replaces the cookie
  with its key in place (keeping its creation order) or goes at the end; expired cookies are
  dropped; then at most 50 per domain and 1000 in all, dropping the oldest. The jar's order is
  creation order.
- **Sending** (`matches`, `sent`): host-only cookies to their host exactly, others to hosts that
  domain-match their domain (an IP address only by equality); the request path (without query)
  path-matches the cookie's; not expired; Secure only over https. In the order of 5.4 step 2:
  longer paths first, equal lengths in creation order (`by_len`).
- **The header** (`cookie_header`): `wire::cookie_line` of the pairs of `sent`.
- **The public suffix list** is not included: only single labels (`com`, `org`, `test`, ...) and
  `co.uk`, `org.uk`, `ac.uk`, `gov.uk`, `com.au`, `net.au`, `org.au`, `co.jp`, `co.nz`, `com.br`,
  `com.cn`, `co.in` are refused as Domains.

## What is proved

Every function equals its spec function (`value` clauses, by the default tactic and the loop
invariants in `proofs/Invariants.antt`). The brief's theorems (`specs/Props.antt`):

- **(a) `Jar::sent`, clause `ok`**: `Each (SendOk H path https now) result`, H the host in lower
  case: every cookie sent has (if host-only) domain exactly H, or (otherwise) H domain-matches its
  domain; `path_match (path_part path) c.path`; it has not expired at `now`; and if Secure, the
  request is https. Lemmas `matches-ok`, `matching-each`, `by_len-each`, `sent-ok`.
- **(b)** in two halves:
  - **`Jar::set` and `Jar::take`, clause `stored`**: `Each (λ c. Mem c old.cookies ⊎ Allowed H c)
    new.cookies`: after a Set-Cookie from host H, each cookie was already in the jar or H was
    allowed to set it: `Allowed H c` is "host-only with domain H" or "not host-only, H
    domain-matches its domain, and the domain is settable". Lemmas `made-ok` (every cookie `made`
    makes is `Allowed` by the request host), `store-from` (storing keeps only old cookies and the
    new one), `set-stored`, `take-stored`. So, by induction over a session's calls, every cookie
    of a jar built by `new`, `set` and `take` is `Allowed` by the host of the response that set it.
  - **lemma `reach`**: `Allowed S c → SendOk R p https now c → ReachOk S R c`: a cookie set by S
    and sent to R has R ≡ S, or R domain-matches a domain that S domain-matches and that is
    settable. With (a) and `stored`: a cookie set by host S is never sent to a host that is neither
    S nor inside a Domain S was allowed to set.
- **(c) `Jar::header`, clause `value`**: the bytes are exactly `wire::cookie_line (pairs (sent …))`,
  wire's serialisation (`name=value` joined by `; `, proved in wire) of the cookies `sent` gives,
  in that order. **`Jar::sent`, clauses `sorted`** (`Sorted result`: each cookie's path is at least
  as long as every later one's; lemmas `by_len-sorted`, `sorted-app`) **and `complete`** (every
  cookie of the jar with `SendOk` for the request is in the result; lemmas `matching-mem`,
  `by_len-mem`, `max-ge`, `sendok-matches`). Within one path length the order is the jar's
  (`with_len` keeps it), which is creation order by the model (new cookies go at the end, a
  replaced cookie keeps its place); that part is by the definition, not a separate theorem.

Mutation checks (spec and code changed alike, built, restored; where a mutation changed the shape
of a spec term, the lemma was patched to the new shape and the failure that remained is the
statement's):

| Mutation | Fails at |
|---|---|
| `matches` without the Secure test | `matches-ok` (`grind`: the goal does not follow) |
| `made_at` takes any settable Domain without `domain_match` | `made-domain` (the case with `domain_match ≡ false` must give `Allowed`) |
| `made_at` takes any Domain without `settable` | `made-domain` (`settable d ≡ false` where `Allowed` needs `true`) |
| `ordered` starts from `max_path l - 1` (drops the longest paths) | `ordered-mem` (`complete`: `length x.path ≤ max_path l - 1` does not follow) |
| `by_len` puts shorter paths first | `by_len-sorted` (`sorted`) |

## What is only tested

`src/tests.rt` (6 tests): host-only cookies (case of the host, other hosts and subdomains refused,
an IP host); Domain cookies (subdomains, `evilsite.test` and `site.test.evil` refused, Domains the
host is not inside refused, one label and `co.uk` refused unless they are the host, an IP address
never suffix-matched); Secure over http and https; paths (`/docs`, `/docs/a/b`, `/docs?x` yes;
`/doc`, `/docsx`, `/` no; `/docs/` and default paths); the order (longer paths first, creation
order, a replacement keeping its place); expiry (Max-Age, Expires, session cookies, Max-Age over
Expires, deleting with `Max-Age=0` and a past Expires); 51 cookies for one domain (the oldest
goes); a cookie over 4096 bytes; `take` over a response's headers.

## What is not established

- The specs are read against RFC 6265 by eye and by the tests, not by proof.
- **Limits** (50 per domain, 1000 in all) are kept by the code as written; that the jar never holds
  more is not a theorem (one cookie is added per `set`, and one evicted if over).
- **Not done**: last-access times (eviction drops the oldest by creation, not the least recently
  used); the full public suffix list; RFC 6265bis rules (SameSite is recorded and not used, `http:`
  responses may set Secure cookies, no `__Secure-`/`__Host-` prefixes); HttpOnly is recorded only
  (there are no scripts); nothing is persisted.
- That the jar's order is creation order is by the model's definition (see (c)).
