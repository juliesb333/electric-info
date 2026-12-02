# Q-Net official data staging

These files are static production-safe placeholders. They are intentionally
marked `not_retrieved` and contain no fabricated official records.

`legacy-match-report.json` reserves the production contract for exact-name
matching results while leaving all live result counts and records `null`.

The browser does not call Q-Net or data.go.kr. A future reviewed synchronization
must write validated static JSON here only after:

1. the manual workflow succeeds with an authenticated HTTPS request;
2. parameter casing is confirmed in that authenticated response;
3. exact-name legacy matching is reviewed;
4. unmatched, duplicate, and ambiguous entries are resolved;
5. existing valid files are preserved if any request fails.

The current endpoint probe found:

- the documented HTTP qualification-list endpoint responds without a key;
- `jmCd` returned qualification-specific records in a credential-free HTTP
  probe, while `jmcd` returned an empty successful response;
- HTTPS timed out or returned an unavailable-origin response from the agent
  environment.

No credential was transmitted during those probes. Production collectors are
HTTPS-only and do not silently fall back to HTTP.
