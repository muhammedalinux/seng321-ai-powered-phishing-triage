#!/usr/bin/env bash
# Create the two E2E accounts in the running docker compose stack.
# It uses the backend's own user CLI, so passwords are stored as Argon2 hashes
# exactly as for real accounts. Running it again keeps existing accounts.
set -euo pipefail
cd "$(dirname "$0")/.."

create_user() {
  local email="$1" role="$2" password="$3" output
  if output=$(printf '%s\n%s\n' "$password" "$password" \
      | docker compose exec -T backend python -m app.cli create-user --email "$email" --role "$role" 2>&1); then
    echo "$output" | tail -n 1
  elif echo "$output" | grep -q "already exists"; then
    echo "User $email already exists; keeping it."
  else
    echo "$output" >&2
    exit 1
  fi
}

create_user "${E2E_EMPLOYEE_EMAIL:-e2e.employee@example.com}" Employee "${E2E_EMPLOYEE_PASSWORD:-e2e-employee-password-1}"
create_user "${E2E_ANALYST_EMAIL:-e2e.analyst@example.com}" Analyst "${E2E_ANALYST_PASSWORD:-e2e-analyst-password-1}"
