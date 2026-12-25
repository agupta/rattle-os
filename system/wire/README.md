# wire: DNS, HTTP/1.1 and URL formats

A pure crate that does no I/O. It turns DNS queries, HTTP requests and URLs into bytes and back, and
reads DNS and HTTP responses. Each function is proved equal to a spec in `specs/`, written to be read
against the RFC. The crate is `#![total]`: every function terminates on every input and cannot
panic. No `unsafe`, axioms or unproved items.

`tools/rbuild build //wire/...` checks everything. `tools/rbuild test //wire:all` runs 18 tests.

| Item | Code | Spec |
|---|---|---|
| `parse_url(&[u8]) -> Option<Url>`, `print_url(&Url) -> Vec<u8>` | `src/url.rt` | `specs/Url.antt` |
| `query(id: u16, name: &[u8]) -> Option<Vec<u8>>` (A, class IN, RD set) | `src/dns.rt` | `specs/Dns.antt` |
| `parse_response(&[u8]) -> Option<Response>` (`id`, `rcode`, `truncated`, `answers: Vec<ARecord>`) | `src/dns.rt` | `specs/Dns.antt` |
| `write_request(method, host, path, headers: &[Header]) -> Option<Vec<u8>>` | `src/request.rt` | `specs/Request.antt` |
| `write_request_body(method, host, path, headers, body: &[u8]) -> Option<Vec<u8>>` (wave 17) | `src/request.rt` | `specs/Request.antt` |
| `decimal(n: u64) -> Vec<u8>` (wave 17) | `src/bytes.rt` | `specs/Bytes.antt` |
| `ResponseParser`: `new`, `feed(&mut self, &[u8])`, `is_complete`, `finish(self) -> Result<HttpResponse, HttpError>`; `parse_http(&[u8])` | `src/response.rt` | `specs/Response.antt` |
| Byte classes, decimal and hex values, ASCII case | `src/bytes.rt` | `specs/Bytes.antt` |
| `content_coding(&[Header]) -> Coding`, `coding::coding_of(&[u8]) -> Coding` (wave 12) | `src/coding.rt` | `specs/Coding.antt` |
| `parse_set_cookie(&[u8]) -> Option<SetCookie>`, `cookie_date(&[u8]) -> Option<u64>`, `cookie_line(&[Header]) -> Vec<u8>`, `cookie::civil_seconds(y, m, d, h, mi, s) -> u64` (wave 18) | `src/cookie.rt` | `specs/Cookie.antt` |

`HttpResponse` holds `status: u16`, `headers: Vec<Header>` (in order, every header kept) and `body`
(with the chunking removed). `HttpError` is `Malformed`, `TooLarge`, `Truncated` or `Unsupported`.
`Coding` is `Identity`, `Gzip`, `Deflate` or `Unknown` (a content coding, RFC 9110 8.4.1).

## What is proved

Clause names are those in the source. Lemmas are in `lemmas/`.

**URL.**
- `parse_url` ensures `result ≡ specs.parse_url b.now`. It accepts only `http://` or `https://`
  (lower case), a host of letters, digits, `-` and `.` (at least one byte), an optional `:port` of
  1–5 digits with a value of at most 65535, and an optional path of visible ASCII starting with `/`.
  A missing path is read as `/`.
- `print_url`, clause `value`: `result ≡ specs.print_url u.now`.
- `print_url`, clause `round_trip`: `specs.UrlOk u.now → specs.parse_url result ≡ Some u.now`, from
  lemma `url-round-trip`. `UrlOk` says the host and path are made of the bytes the parser accepts.

**DNS.**
- `query`, clause `value`: `result ≡ specs.query id name.now`, which is `None` unless the name is
  valid (`specs.name_ok`: at most 253 bytes, labels of 1–63 host bytes separated by single dots).
  Otherwise it is the 12-byte header (ID, RD=1, QDCOUNT=1), the labels, and QTYPE=A, QCLASS=IN.
- `query`, clause `round_trip`: `result ≡ Some q → specs.parse_query q ≡ Some (id, name.now)`, from
  lemmas `query-round-trip` and `query-parse`. `parse_query` reads the header and the question back
  with `specs.name_at`, the same name reader that responses use. So the encoder and the decoder agree.
- `parse_response` ensures `result ≡ specs.parse_response m.now`. The spec needs a 12-byte header
  with QR=1. It skips QDCOUNT questions and reads ANCOUNT answers. A records (type 1, class 1,
  RDLENGTH 4) are kept, and other records are skipped after their bounds are checked. Anything that
  does not fit the message gives `None`.
- Compression pointers: `specs.read_name` follows a pointer only if it points strictly before the
  segment it was found in. It also stops after `FUEL` = 255 labels or pointers, and refuses a name
  longer than 253 bytes as dotted text. So a pointer loop ends in `None`, and every byte read is
  checked against the length first (no over-read). The code's indexing is proved in range by the
  build, and its loop (`name_at`) is proved equal to the spec.

**HTTP request.**
- `write_request`, clause `value`: `result ≡ specs.write_request …`. This is `None` unless the method
  is a token, the host and path are visible ASCII (and not empty), and every header name is a token
  and every value is field bytes (tab, 0x20–0x7e, 0x80–0xff). Otherwise the bytes are
  `METHOD SP path SP HTTP/1.1 CRLF Host: host CRLF (name: value CRLF)* CRLF`.
- `write_request`, clause `lines`: the request has exactly `length headers + 3` LF bytes (lemma
  `write-lfs`). So no field can inject a line, whatever the caller passes.
- `write_request_body` (wave 17, for POST): `result ≡ specs.write_request_body …`, which is `None`
  exactly when `write_request` is, and otherwise `request_bytes_body m h p hs body = request_bytes m
  h p hs ++ body`: the request as above, then exactly the body's bytes. The caller puts
  Content-Length and Content-Type among the headers (`fetch` does). Lemma `request-body-empty`:
  with an empty body it is `write_request`. Mutation: appending one more byte after the body fails
  the clause.
- `decimal` (wave 17): `result ≡ specs.decimal n`, `dec_digits 20 n`: the digits most significant
  first, no leading zeros, "0" for zero; 21 digits of fuel cover every `u64`. Mutation: digit base
  49 instead of 48 fails `push_digits`. Tested on 0, 7, 10, 65536 and 2^64 - 1.

**HTTP response.** The spec is a byte-at-a-time machine, `specs.step`. `specs.feed s bytes` is
`foldl step s bytes`, `specs.finish` reads off the result at end of input, and
`specs.parse_http bytes = finish (feed start bytes)`.
- `ResponseParser::new` ensures `result ≡ specs.start`. `finish` ensures `result ≡ specs.finish self`.
  `is_complete` ensures `result ≡ specs.complete self.now`. `parse_http` ensures
  `result ≡ specs.parse_http bytes.now`.
- `feed`, clause `value`: `self.new ≡ specs.feed self.old bytes.now`. Every helper (`step`,
  `head_byte`, `line_byte`, `end_line`, `add_header`, `end_headers`, …) is proved equal to its
  namesake in the spec.
- `feed`, clause `cut`: if the parser has read `done` (`self.old ≡ feed start done`), then after the
  call `self.new ≡ feed start (done ++ bytes)`.
- Lemma `cut-independence`: `(cs : List (List ℕ)) → finish (feed_all start cs) ≡ parse_http (concat cs)`.
  Feeding the pieces one after another and finishing gives the spec parser's result on the whole
  input, however it is cut (lemmas `feed-cut` and `feed-all`).
- `feed`, clause `bounded`: `specs.Bounded self.old → specs.Bounded self.new`. `Bounded` is
  `head ≤ MAX_HEAD` (65536 bytes of status line, headers and trailers read) and
  `length line ≤ MAX_LINE` (8192 bytes in an unfinished line). `start` is bounded. Lemma `bounded`
  says `Bounded (feed start bytes)` for every input. The headers kept are made of head bytes, so they
  are bounded too.
- Total: the crate is `#![total]`, so `feed`/`finish` end and cannot panic on any bytes. All
  arithmetic is proved not to overflow, including Content-Length and chunk sizes (at most 15 digits).

What the response spec accepts (RFC 9112):
- Lines end at LF, and a CR just before it is dropped (section 2.2 allows a bare LF).
- The status line is `HTTP/1.0` or `HTTP/1.1`, SP, three digits, then the end of the line or SP and a
  reason phrase (not kept).
- Header lines are a token name, `:`, and field bytes, with white space around the value trimmed.
  A line that starts with white space (obs-fold) is `Malformed`.
- `Transfer-Encoding` equal to `chunked` (ignoring case) means a chunked body. Any other transfer
  coding is `Unsupported`.
- `Content-Length` is 1–15 digits. A second one with another value, or one that is not a number, is
  `Malformed`. Chunked wins over Content-Length.
- With neither, the body runs until the input ends.
- A 1xx status is `Unsupported`. 204 and 304 have no body.
- Chunks are a hex size of 1–15 digits, with an optional `;extension` or white space after it (not
  checked), then the data, then CRLF (or LF). The last chunk has size 0, and trailer lines up to an
  empty line are read but not kept.
- `is_complete` turns true once the body has all its bytes. Bytes after that are ignored. At end of
  input, a complete response, or a read-until-close body, is `Ok`. Otherwise the result is the error,
  or `Truncated`.

**Content-Encoding** (wave 12, an addition; nothing else in the crate changed).
- `content_coding` ensures `result ≡ specs.content_coding headers.now`: `Identity` without a
  `Content-Encoding` header (the name compared ignoring case); with exactly one, the coding its
  value names (`specs.coding_of`: `gzip` or `x-gzip`, `deflate`, `identity`, ignoring case; any
  other value, a list such as `gzip, br` included, is `Unknown`); with two or more, `Unknown`.
  The spec reads the headers in order with the coding seen so far (`coding_from`); the code's
  loop has the invariant `coding_from seen rest ≡ coding_from None headers`, and the default
  tactic proves it. A mutation (the one header's coding replaced by `Identity`) fails.
- `coding_of` ensures `result ≡ specs.coding_of v.now`.

**Cookies** (wave 18, RFC 6265; an addition: `rtrim_len` in `src/response.rt` became `pub`, nothing
else changed).
- `parse_set_cookie` ensures `result ≡ specs.parse_set_cookie v.now`. The spec is a byte machine
  (`cookie_step`, folded over the header value, then `cookie_segment` for the last segment), written
  after section 5.2: the value is cut at `;` into segments, the first is the name-value pair, the
  rest are cookie-avs; a segment is cut at its first `=` (none: all name, empty value); names and
  values are trimmed of SP and HTAB at both ends (`header_value`, the same trim as header values).
  The header is ignored (`None`) when the pair has no `=` or its name is empty. Attributes, names
  compared ignoring case, each the last of its name (as section 5.3 uses them): `Expires` (a
  `cookie_date`, ignored if it does not parse), `Max-Age` (digits, capped at 10^10; `-` and digits
  or `0` give 0, "expire now"; anything else ignored), `Domain` (empty ignored, one leading `.`
  dropped, lower-cased), `Path` (`None`, the default path, unless the value starts with `/`),
  `Secure`, `HttpOnly`, `SameSite` (`Strict` 1, `Lax` 2, `None` 3, other values ignored; recorded
  only). `SetCookie` holds the result.
- `cookie_date` ensures `result ≡ specs.cookie_date v.now`: section 5.1.1's algorithm (tokens cut at
  the RFC's delimiters, each tried as time, day of month, month, year until each is found; two-digit
  years 70–99 are 19xx and 0–69 20xx; refused unless all four are found, the date exists (day within
  its month, leap years), year ≥ 1601, hour ≤ 23, minute and second ≤ 59), as seconds since
  1970-01-01T00:00:00Z (`civil_seconds`, days by Hinnant's days-from-civil; 0 before 1970). It reads
  the three HTTP date forms (RFC 9110 5.6.7), which the brief asks for, and the other forms the
  RFC's algorithm accepts.
- `civil_seconds` ensures `result ≡ specs.civil_seconds …` (requires the parts in range; `nav` uses
  it for the session clock).
- `cookie_line` ensures `result ≡ specs.cookie_line pairs.now`: each pair `name=value`, in order,
  separated by `; ` (section 5.4 step 4).
- Mutations (code only, each failed at its function's clause and was restored): two-digit years up
  to 68 instead of 69 (`full_year`), the day count off by one (`civil_seconds`), the pair accepted
  without `=` (`segment`), `;` without the space between pairs (`cookie_line`).

## What is only tested

`src/tests.rt` checks the specs against real bytes. The proofs show the code equals the spec, and the
tests show the spec does what the RFCs say on these inputs.
- **DNS:** a response captured from this machine's resolver for `www.example.com` (two A records,
  owner names as `c00c` pointers). A hand-built response with a CNAME, nested pointers and a skipped
  AAAA record. Malformed messages: truncated header, QR=0, cuts in an answer and in a name, a pointer
  loop, a forward pointer, the reserved label type 0x40, RDATA past the end, a label past the end.
  Queries compared with bytes built by Python, and invalid names.
- **HTTP request:** compared with the bytes Python's `http.client` sent, plus rejected methods, hosts,
  paths, header names and a CRLF-injection attempt.
- **HTTP response:** bytes captured from Python's `http.server`:
  - `SimpleHTTPRequestHandler` 200 and 404 with Content-Length;
  - a chunked response, and one with `Chunked`, an extension, white space after a size and a trailer;
  - an HTTP/1.0 read-until-close response.

  Each is parsed whole, fed cut in two at every position, and fed one byte at a time, and all three
  agree. Further tests cover 204/304/`Content-Length: 0`, completion before the end, bare-LF line ends,
  truncation, the line and head limits, and 20 malformed responses.
- **Content-Encoding** (`content_codings`): none, `gzip`, `GZip` with spaces, `x-gzip`, `deflate`,
  `identity`, `br`, `zstd`, `gzip, br`, an empty value, two headers, `Transfer-Encoding` alone and
  a header named `Content-Encodings`.

- **Cookies** (`cookie_dates`, `set_cookies`, `cookie_lines`): the three date forms of RFC 9110's
  example date, lower/upper case, 1970, 1999, 2000-02-29, 2038; two-digit years 69/70; refused:
  1900-02-29, April 31, hour 24, minute 60, year 1600, a missing part, empty and text. Set-Cookie:
  a plain pair, every attribute at once with odd case and white space, last-wins, the default
  path, an empty Domain and a bad Expires ignored, Max-Age 0/-5/`5s`/`-`/empty/huge, an empty
  value, unknown attributes, headers ignored (no `=`, empty name, empty). Cookie lines of 0, 1
  and 3 pairs. Values are compared with Python's `calendar.timegm`.

## What is not established

- The specs are checked against the RFCs by reading them and by the tests, not by proof.
- **DNS:**
  - `FUEL` = 255 refuses pathological but RFC-valid names that need more than 255 labels and pointers
    together (a name has at most 127 labels, so only long pointer chains are affected).
  - Pointers must point backwards (RFC 1035 calls them "prior occurrence").
  - Names are returned dotted, so a label that contains `.` is ambiguous in the output.
  - The authority and additional sections are not read.
  - Only A records are returned.
  - `parse_query` exists only in the spec (it is what the round trip is stated with).
- **URL:**
  - Lower-case scheme only.
  - No userinfo, IPv6 literals or percent-decoding.
  - Query and fragment are not split from the path: `?` is allowed in a path that starts with `/`,
    but `http://host?q` is refused.
- **HTTP request:** header values may contain bytes 0x80 and above (obs-text, allowed by RFC 9110).
  The caller chooses the headers; nothing checks for duplicate `Host`.
- **HTTP response:**
  - 1xx responses are refused, not skipped.
  - Only the single coding `chunked` is supported.
  - The parser does not know the request method, so a response to `HEAD` with a Content-Length waits
    for a body that never comes. A caller sending `HEAD` must stop at the end of the headers itself.
  - Trailers and chunk extensions are not validated or kept.
  - The body's size is not bounded by the crate: a caller must cap it.
  - `Content-Length: 3, 3` (a list) is refused, which RFC 9110 permits but does not require.
  - The reason phrase is not checked.
- **Content-Encoding:** one coding only; a list of codings (RFC 9110 allows `gzip, deflate`
  applied in order) and two Content-Encoding headers are `Unknown`, as is `compress`. Decoding is
  not here: `fetch` does it with `flate`.
- **Cookies:** the specs are read against RFC 6265 by eye and by the tests. Not done: the RFC's
  4096-byte limits on a Set-Cookie value (the jar limits stored cookies); `Expires` and `Max-Age`
  are recorded, and turning them into an expiry is the jar's (`system/jar`); a Max-Age over 10^10
  seconds is capped; dates before 1970 are 0; SameSite is read and recorded only. A cookie name or
  value may hold any byte a header value may (no check of RFC 6265 section 4.1's cookie-octet).
