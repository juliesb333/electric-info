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

## Parameter casing

- API A follows its documented example by testing `ServiceKey` first, then
  `serviceKey` after an API-level rejection. API B uses `serviceKey` first.
- A credential-free HTTP behavior probe found that `jmCd` returns records for
  `getJMList` and `getFeeList`; `jmcd` returned an empty successful response.
- Authenticated service-key casing and HTTPS behavior remain pending until the
  manual GitHub Actions workflow succeeds.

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

`automation/qnet-scheduled-sync.yml.template` is intentionally inactive.
Activate and review it only after a successful authenticated HTTPS connectivity
run. A scheduled job must limit examination requests to the existing 33
qualifications and open a pull request rather than publishing directly.
