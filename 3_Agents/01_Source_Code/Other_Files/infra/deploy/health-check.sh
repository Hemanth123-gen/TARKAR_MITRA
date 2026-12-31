#!/usr/bin/env bash
# Checks that the deployed services answer. Exit code 0 = all good.
#   bash infra/deploy/health-check.sh <site-address>      e.g. takrarmitra.duckdns.org
set -uo pipefail
SITE="${1:?usage: $0 <site-address>}"
fail=0
check() {  # name url expected-code
  local code ms
  read -r code ms < <(curl -s -o /dev/null -m 10 -w "%{http_code} %{time_total}" "$2" || echo "000 0")
  if [ "$code" = "$3" ]; then printf "OK    %-22s %s  %4.0f ms\n" "$1" "$code" "$(awk "BEGIN{print $ms*1000}")";
  else printf "FAIL  %-22s got %s, expected %s\n" "$1" "$code" "$3"; fail=1; fi
}
check "website"            "https://$SITE/"                           200
check "api ready (db+opa)" "https://$SITE/api/v1/health/ready"        200
check "trust centre"       "https://$SITE/trust-centre"               200
check "status page"        "https://status.$SITE/status/takrar"       200
check "langfuse"           "https://langfuse.$SITE/api/public/health" 200
check "kuma admin hidden"  "https://status.$SITE/dashboard"           404
exit $fail
