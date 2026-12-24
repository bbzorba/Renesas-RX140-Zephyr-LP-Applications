#!/bin/sh
# Study room node log over MQTT (no USB-UART adapter needed). First the retained start-up log, then live lines.
# Usage: tools/study_room_log.sh [node id] [broker]     (Ctrl+C stops)
exec mosquitto_sub -h "${2:-broker.hivemq.com}" -p 8883 --tls-use-os-certs \
	-t "bbzorba/home-hub/v1/${1:-study_room}/log" -F '--- %I (retained %r)\n%p'
