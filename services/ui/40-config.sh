#!/bin/sh
# Runs on container start (nginx image runs /docker-entrypoint.d/*.sh).
printf '{ "apiBaseUrl": "%s" }\n' "${API_BASE_URL:-/api}" > /tmp/config.json
