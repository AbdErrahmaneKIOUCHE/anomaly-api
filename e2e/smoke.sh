#!/usr/bin/env bash
# Black-box smoke test run against a *deployed* instance (container or Kubernetes).
#
#   e2e/smoke.sh http://localhost:8000
#   EXPECTED_SHA=<commit> e2e/smoke.sh http://localhost:8080   # also checks the build
set -euo pipefail

BASE_URL="${1:-http://localhost:8000}"

echo "Waiting for ${BASE_URL}/health ..."
for _ in $(seq 1 30); do
  if curl -fsS "${BASE_URL}/health" >/dev/null 2>&1; then break; fi
  sleep 1
done

check() { echo "  ✓ $1"; }

curl -fsS "${BASE_URL}/health" | grep -q '"status":"ok"'
check "health endpoint answers"

version=$(curl -fsS "${BASE_URL}/version")
if [[ -n "${EXPECTED_SHA:-}" ]]; then
  echo "${version}" | grep -q "\"commit\":\"${EXPECTED_SHA}\"" \
    || { echo "  ✗ wrong build deployed: ${version} (expected ${EXPECTED_SHA})"; exit 1; }
  check "the deployed build is ${EXPECTED_SHA:0:7}"
fi

response=$(curl -fsS -X POST "${BASE_URL}/v1/anomalies" \
  -H 'content-type: application/json' \
  -d '{"values": [10, 11, 9, 10, 12, 10, 11, 95, 10, 9], "method": "mad"}')
echo "${response}" | grep -q '"count":1' && echo "${response}" | grep -q '"index":7' \
  || { echo "  ✗ unexpected detection result: ${response}"; exit 1; }
check "detection returns the expected anomaly"

status=$(curl -s -o /dev/null -w '%{http_code}' -X POST "${BASE_URL}/v1/anomalies" \
  -H 'content-type: application/json' -d '{"values": [1]}')
[[ "${status}" == "422" ]] || { echo "  ✗ expected 422, got ${status}"; exit 1; }
check "invalid input is rejected with 422"

echo "Smoke test passed."
