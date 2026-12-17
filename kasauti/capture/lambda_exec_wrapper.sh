#!/bin/sh
# Lambda passes the runtime interpreter and its arguments directly to this file.

if [ "$#" -eq 0 ]; then
    echo "Kasauti exec wrapper requires a runtime command" >&2
    exit 64
fi

if [ -n "${KASAUTI_CAPTURE_SHIM_DIR:-}" ]; then
    export PYTHONPATH="${KASAUTI_CAPTURE_SHIM_DIR}${PYTHONPATH:+:${PYTHONPATH}}"
fi

if [ -n "${KASAUTI_NEXT_WRAPPER:-}" ]; then
    case "$KASAUTI_NEXT_WRAPPER" in
        /*) ;;
        *)
            echo "KASAUTI_NEXT_WRAPPER must be an absolute path" >&2
            exit 64
            ;;
    esac
    if [ "$KASAUTI_NEXT_WRAPPER" -ef "$0" ]; then
        echo "KASAUTI_NEXT_WRAPPER points to the Kasauti exec wrapper" >&2
        exit 64
    fi
    exec "$KASAUTI_NEXT_WRAPPER" "$@"
fi

exec "$@"
