#!/usr/bin/env bash
# Creates or updates .env at the repo root by asking for the settings that matter:
# what answers, its key, speech-to-text, text-to-speech, the app's language, whether
# the app is open to the network and whether the demo users are added. It also makes
# the key that signs logins (JWT_SECRET) when there is none. Then run
# docker compose up --build.
# Every other value keeps its default from .env.example (or its current value in .env).
# Keys are read without being shown on screen.
#
# Usage: scripts/setup_env.sh        (from anywhere inside the repo)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT/.env"
EXAMPLE="$ROOT/.env.example"

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
    sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
    exit 0
fi

# Current value of a variable in .env, empty when unset.
get_var() {
    sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1
}

# Set a variable in .env: replace its line, or append one if it has none.
set_var() {
    local tmp
    tmp="$(mktemp "$ENV_FILE.XXXXXX")"
    NAME="$1" VALUE="$2" awk '
        BEGIN { name = ENVIRON["NAME"]; value = ENVIRON["VALUE"] }
        index($0, name "=") == 1 { print name "=" value; done = 1; next }
        { print }
        END { if (!done) print name "=" value }
    ' "$ENV_FILE" > "$tmp"
    cat "$tmp" > "$ENV_FILE"
    rm -f "$tmp"
}

# Ask to pick one of the options and print the answer.
# The question goes to stderr, so answer="$(choose ...)" works.
# Usage: choose "question" option...
choose() {
    local question="$1" answer option
    shift
    while true; do
        read -r -p "$question [$(IFS=/; echo "$*")]: " answer || {
            echo >&2; echo "No answer: stopping. Settings saved so far stay in .env." >&2; exit 1
        }
        for option in "$@"; do
            if [[ "$answer" == "$option" ]]; then
                echo "$answer"
                return
            fi
        done
        echo "Please answer one of: $*" >&2
    done
}

# Ask for a plain value; Enter keeps the current one.
ask_value() {
    local var="$1" question="$2" current answer
    current="$(get_var "$var")"
    read -r -p "$question [${current:-not set}]: " answer || answer=""
    if [[ -n "$answer" ]]; then
        set_var "$var" "$answer"
    elif [[ -z "$current" ]]; then
        echo "  $var stays empty: set it in .env later." >&2
    fi
}

# Ask for a key without showing it; Enter keeps the current one.
ask_secret() {
    local var="$1" question="$2" current answer state="not set"
    current="$(get_var "$var")"
    [[ -n "$current" ]] && state="set, Enter keeps it"
    read -r -s -p "$question ($state): " answer || answer=""
    echo
    if [[ -n "$answer" ]]; then
        set_var "$var" "$answer"
    elif [[ -z "$current" ]]; then
        echo "  $var stays empty: set it in .env later." >&2
    fi
}

if [[ -f "$ENV_FILE" ]]; then
    echo "Updating the existing .env (values you do not change are kept)."
else
    cp "$EXAMPLE" "$ENV_FILE"
    echo "Created .env from .env.example."
fi
chmod 600 "$ENV_FILE"

backend="$(choose "What answers the questions: scripted demo, Apertus or Claude (development only)?" \
    dummy apertus claude)"
set_var CSS_APP_BACKEND "$backend"
case "$backend" in
    apertus) ask_secret LLM_API_KEY "Apertus gateway key (LLM_API_KEY)" ;;
    claude) ask_secret ANTHROPIC_API_KEY "Anthropic API key (ANTHROPIC_API_KEY)" ;;
esac

stt="$(choose "Speech-to-text: Whisper in the container (local) or on Hugging Face (hf)?" \
    local hf)"
set_var STT_BACKEND "$stt"
need_hf_token=no
[[ "$stt" == "hf" ]] && need_hf_token=yes

tts="$(choose "Text-to-speech: your Hugging Face Inference Endpoint (hf_endpoint), serverless (hf_provider) or the public Space (hf_space, for trying out)?" \
    hf_endpoint hf_provider hf_space)"
set_var TTS_BACKEND "$tts"
case "$tts" in
    hf_endpoint)
        echo "  HF_TTS_ENDPOINT_URL is the address of a Qwen3-TTS server you create yourself on" >&2
        echo "  Hugging Face (src/tts/README.md, \"Inference Endpoint\"), e.g." >&2
        echo "  https://xxxxxxxx.eu-west-1.aws.endpoints.huggingface.cloud. Needed only for" >&2
        echo "  hf_endpoint; without one, choose hf_provider or hf_space." >&2
        ask_value HF_TTS_ENDPOINT_URL "URL of the Inference Endpoint (HF_TTS_ENDPOINT_URL)"
        need_hf_token=yes ;;
    hf_provider) need_hf_token=yes ;;
esac

if [[ "$need_hf_token" == "yes" ]]; then
    ask_secret HF_TOKEN "Hugging Face token (HF_TOKEN)"
fi

current="$(get_var UI_LANGUAGE)"
language="$(choose "Language of the app: the phone's or browser's (device), or always de, fr, it or en?" \
    device de fr it en)"
if [[ "$language" != "device" ]]; then
    set_var UI_LANGUAGE "$language"
elif [[ -n "$current" ]]; then
    set_var UI_LANGUAGE ""
fi

network="$(choose "docker compose: open the app to other devices on the network, e.g. a phone?" \
    no yes)"
if [[ "$network" == "yes" ]]; then
    set_var BIND_ADDRESS 0.0.0.0
else
    set_var BIND_ADDRESS 127.0.0.1
fi

mock="$(choose "Add the demo users with past chats? Their passwords are public: answer no wherever real people use the app" \
    yes no)"
if [[ "$mock" == "yes" ]]; then
    set_var NO_MOCK_DB ""
else
    set_var NO_MOCK_DB 1
fi

if [[ -z "$(get_var JWT_SECRET)" ]]; then
    set_var JWT_SECRET "$(head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '=\n')"
    echo "Made a new JWT_SECRET, so logins survive a restart of the API."
fi

echo "Done: settings saved in $ENV_FILE"
echo "Start the app with: docker compose up --build   (then open http://localhost:8080)"
