# Q-Net Phase 1 integration

## Commands

Set `DATA_GO_KR_API_KEY` in the execution environment. Never place it in a
command, repository file, generated JSON, or browser code.

```bash
python scripts/fetch_qualification_list.py \
  --output artifacts/qnet/qualification-catalog.json \
  --sample-xml artifacts/qnet/samples/qualification-list.xml

python scripts/validate_data.py \
  --catalog artifacts/qnet/qualification-catalog.json \
  --legacy-csv electric_certificates.csv \
  --match-report artifacts/qnet/legacy-match-report.json

python scripts/fetch_exam_information.py \
  --jmcd 1150 \
  --qualification-name 전기기사 \
  --output-dir artifacts/qnet
```

Collectors use HTTPS endpoints only. Before adding the credential to a request,
the client performs an unauthenticated HTTPS preflight. HTTPS-to-HTTP redirects
are rejected.

Run the credential-free connectivity probe separately when diagnosing endpoint
availability:

```bash
python scripts/probe_qnet_connectivity.py --retries 0
```

The probe and collector diagnostics identify DNS, TCP, TLS certificate, TLS
handshake, timeout, redirect, and HTTP-status failures. Diagnostic endpoint
URLs never include query strings, and therefore cannot print service keys.
TLS certificate verification remains enabled.

## HTTPS investigation

The approved Q-Net service definitions use
`http://openapi.q-net.or.kr` operation URLs. The current official
public-data record for the examination service still documents only HTTP; a
search for the qualification-list service identifier on data.go.kr returned no
current record. On 2026-12-02, credential-free tests of the corresponding
approved HTTPS URLs established:

- DNS resolution succeeded.
- TCP port 443 and TLS 1.3 negotiation succeeded.
- The certificate hostname and trust-chain checks succeeded.
- No redirect occurred.
- Both API families returned Cloudflare HTTP 522 after about 20 seconds,
  indicating that the HTTPS gateway could not connect to its upstream origin.
- No credential was transmitted.

The public-data record for the examination API is
<https://www.data.go.kr/data/15003029/openapi.do>. It does not publish an
alternative HTTPS operation URL. No official alternate secure endpoint was
found for the qualification-list API either. `www.q-net.or.kr` responding over
HTTPS does not establish that the separate `openapi.q-net.or.kr` API origin is
available. Do not replace the approved service URLs with an inferred host or
path.

## Official CSV fallback investigation

The official file dataset
<https://www.data.go.kr/data/3038404/fileData.do> is downloadable CSV and also
has an automatically converted HTTPS API on `api.odcloud.kr`. Its published
schema contains `종목명`, `항목`, and `내용` for descriptive qualification
information. It does not publish the qualification-code catalog, current
per-qualification schedules, or examination fees required by this integration.
It is therefore a useful independent descriptive source, but not a
schema-compatible replacement for the two approved real-time APIs. Do not map
missing CSV fields to invented values or use absence to mark a qualification
as discontinued.

## Parameter casing

- API A follows its documented example by testing `ServiceKey` first, then
  `serviceKey` after an API-level rejection. API B uses `serviceKey` first.
- A credential-free HTTP behavior probe found that `jmCd` returns records for
  `getJMList` and `getFeeList`; `jmcd` returned an empty successful response.
- Authenticated service-key casing remains pending until the Q-Net HTTPS origin
  responds and the manual GitHub Actions workflow succeeds.

## Safety and quotas

- Default timeout: 20 seconds.
- Default retries: two, with bounded backoff.
- Default minimum request interval: 350 ms.
- The initial workflow makes approximately three to five credentialed requests,
  safely below the stated daily quota of 1,000.
- JSON and sanitized XML samples are written atomically only after every
  required request and validation step succeeds.
- Missing qualification schedules do not alter active/discontinued status.
- Fee numbers are extracted only when labels or surrounding text make the
  amount unambiguous.

## Scheduling gate

`automation/qnet-api-connectivity-test.yml.template` contains the reviewed
manual connectivity workflow. It is inactive because the current GitHub App
cannot write `.github/workflows`; copy it there only with an authorized
workflow change.

The inactive template runs the credential-free probe before the collector.
After this repository update is deployed, the currently installed manual
workflow already benefits from the improved collector diagnostics without any
workflow-file change. To add the separately named probe step, manually copy the
inactive template over the active workflow using an identity with GitHub
Actions workflow-write permission.

`automation/qnet-scheduled-sync.yml.template` is intentionally inactive.
Activate and review it only after a successful authenticated HTTPS connectivity
run. A scheduled job must limit examination requests to the existing 33
qualifications and open a pull request rather than publishing directly.
