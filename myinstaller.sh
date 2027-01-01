#!/bin/sh

# =========================================================================
# One-liner installation command:
# wget -qO - https://raw.githubusercontent.com/popking159/QuranKareem/main/myinstaller.sh | /bin/sh
#
# Always downloads and installs the latest universal pure-Python IPK from
# GitHub Releases (supports Python 3.8 - 3.15+ on all Enigma2 architectures).
# =========================================================================

PLUGIN_NAME="QuranKareem"
PKG_BASE="enigma2-plugin-extensions-qurankareem"
USERNAME="popking159"
REPO="QuranKareem"

PLUGIN_PATH="/usr/lib/enigma2/python/Plugins/Extensions/QuranKareem"
LATEST_API_URL="https://api.github.com/repos/${USERNAME}/${REPO}/releases/latest"
FALLBACK_IPK_URL="https://github.com/${USERNAME}/${REPO}/releases/latest/download/${PKG_BASE}_all.ipk"

# Terminal Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

# Workspace paths
TMP_DIR="/var/volatile/tmp"
[ -d "$TMP_DIR" ] || TMP_DIR="/tmp"

PKG_MANAGER=""
PY_VER=""
PY_MAJOR=""
RELEASE_TAG=""
PLUGIN_URL=""
IPK_NAME="${PKG_BASE}_all.ipk"

log() {
    case "$1" in
        *\[INFO\]*)  printf '%b\n' "${CYAN}$1${NC}" ;;
        *\[OK\]*)    printf '%b\n' "${GREEN}$1${NC}" ;;
        *\[WARN\]*)  printf '%b\n' "${YELLOW}$1${NC}" ;;
        *\[ERROR\]*) printf '%b\n' "${RED}$1${NC}" ;;
        *)           printf '%b\n' "$1" ;;
    esac
}

has_cmd() {
    command -v "$1" >/dev/null 2>&1
}

fetch_stdout() {
    _url="$1"
    if has_cmd curl; then
        curl -fsSLk --connect-timeout 15 --max-time 30 "$_url" 2>/dev/null && return 0
    fi
    if has_cmd wget; then
        wget -qO- --no-check-certificate --timeout=20 "$_url" 2>/dev/null && return 0
    fi
    return 1
}

download_file() {
    _url="$1"
    _dest="$2"
    rm -f "$_dest"
    if has_cmd curl; then
        if curl -fsSLk --connect-timeout 15 --max-time 120 "$_url" -o "$_dest" 2>/dev/null && [ -s "$_dest" ]; then
            return 0
        fi
        rm -f "$_dest"
    fi
    if has_cmd wget; then
        if wget -q --no-check-certificate --timeout=30 "$_url" -O "$_dest" 2>/dev/null && [ -s "$_dest" ]; then
            return 0
        fi
        rm -f "$_dest"
    fi
    return 1
}

is_valid_ipk() {
    _file="$1"
    [ -s "$_file" ] || return 1
    _magic=$(head -c 7 "$_file" 2>/dev/null)
    if [ "$_magic" = "!<arch>" ]; then
        return 0
    fi
    return 1
}

printf '%b\n' "${GREEN}====================================================${NC}"
printf '%b\n' "${GREEN}           $PLUGIN_NAME IPK INSTALLER               ${NC}"
printf '%b\n' "${GREEN}          Universal (Python 3.8 - 3.15+)            ${NC}"
printf '%b\n' "${GREEN}                  by MNASR                          ${NC}"
printf '%b\n' "${GREEN}====================================================${NC}"

# 1. Detect Package Manager
if has_cmd opkg; then
    PKG_MANAGER="opkg"
elif has_cmd apt-get; then
    PKG_MANAGER="apt"
else
    log "[ERROR] No supported package manager (opkg/apt) found!"
    exit 1
fi
log "[INFO] Package manager detected: ${PKG_MANAGER}"

# 2. Verify Python 3 availability (supports Python 3.8 - 3.15+)
if has_cmd python3; then
    PY_VER=$(python3 -c 'import sys; print("%d.%d" % (sys.version_info.major, sys.version_info.minor))' 2>/dev/null)
    PY_MAJOR=$(python3 -c 'import sys; print(sys.version_info.major)' 2>/dev/null)
    if [ "${PY_MAJOR:-0}" -lt 3 ] 2>/dev/null; then
        log "[ERROR] Python 3 is required (detected Python ${PY_VER:-unknown}). Aborting."
        exit 1
    fi
    log "[INFO] Detected Python Version: Python ${PY_VER:-3.x} (Supported: Python 3.8 - 3.15+)"
else
    log "[ERROR] Python 3 is required to run $PLUGIN_NAME!"
    exit 1
fi

# 3. Resolve latest GitHub Release IPK URL before removing old version
log "[INFO] Checking latest GitHub Release..."
RELEASE_JSON=$(fetch_stdout "$LATEST_API_URL" || true)
if [ -n "$RELEASE_JSON" ]; then
    RELEASE_TAG=$(printf '%s' "$RELEASE_JSON" | tr ',' '\n' | sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)
    PLUGIN_URL=$(printf '%s' "$RELEASE_JSON" | tr ',' '\n' | sed -n 's/.*"browser_download_url"[[:space:]]*:[[:space:]]*"\([^"]*'"${PKG_BASE}"'_[0-9][^"]*_all\.ipk\)".*/\1/p' | head -n 1)
    if [ -z "$PLUGIN_URL" ]; then
        PLUGIN_URL=$(printf '%s' "$RELEASE_JSON" | tr ',' '\n' | sed -n 's/.*"browser_download_url"[[:space:]]*:[[:space:]]*"\([^"]*'"${PKG_BASE}"'_all\.ipk\)".*/\1/p' | head -n 1)
    fi
fi

if [ -z "$PLUGIN_URL" ]; then
    log "[WARN] GitHub API lookup unavailable; using direct latest-release URL."
    PLUGIN_URL="$FALLBACK_IPK_URL"
fi

IPK_NAME=$(basename "$PLUGIN_URL")
TMP_FILE="$TMP_DIR/$IPK_NAME"

if [ -n "$RELEASE_TAG" ]; then
    log "[INFO] Latest Release: ${RELEASE_TAG}"
fi
log "[INFO] Target Package: ${IPK_NAME}"

# 4. Download IPK Archive from GitHub Releases and validate BEFORE uninstalling old copy
log "[INFO] Downloading IPK package from latest release..."
if ! download_file "$PLUGIN_URL" "$TMP_FILE" || ! is_valid_ipk "$TMP_FILE"; then
    if [ "$PLUGIN_URL" != "$FALLBACK_IPK_URL" ]; then
        log "[WARN] Primary URL failed; retrying direct latest-release link..."
        PLUGIN_URL="$FALLBACK_IPK_URL"
        IPK_NAME="${PKG_BASE}_all.ipk"
        TMP_FILE="$TMP_DIR/$IPK_NAME"
        download_file "$PLUGIN_URL" "$TMP_FILE" || true
    fi
fi

if ! is_valid_ipk "$TMP_FILE"; then
    log "[ERROR] Download failed or invalid IPK archive received!"
    log "[ERROR] URL Checked: $PLUGIN_URL"
    rm -f "$TMP_FILE"
    exit 1
fi
log "[OK] Package downloaded and verified."

# 5. Remove Previous Version (cleans legacy .so and .py installs)
log "[INFO] Checking for previous installations..."
OLD_INSTALLED=0

if [ "$PKG_MANAGER" = "opkg" ]; then
    if opkg status "$PKG_BASE" 2>/dev/null | grep -q "^Status:.*installed"; then
        log "[WARN]    -> Old package version detected. Uninstalling via opkg..."
        opkg remove "$PKG_BASE" --force-depends >/dev/null 2>&1 || true
        OLD_INSTALLED=1
    fi
elif [ "$PKG_MANAGER" = "apt" ]; then
    if dpkg-query -W -f='${Status}' "$PKG_BASE" 2>/dev/null | grep -q "install ok installed"; then
        log "[WARN]    -> Old package version detected. Uninstalling via apt..."
        apt-get remove -y "$PKG_BASE" >/dev/null 2>&1 || true
        OLD_INSTALLED=1
    fi
fi

if [ -d "$PLUGIN_PATH" ]; then
    log "[WARN]    -> Old plugin directory detected. Removing..."
    rm -rf "$PLUGIN_PATH"
    OLD_INSTALLED=1
fi

if [ $OLD_INSTALLED -eq 1 ]; then
    log "[OK]    -> Uninstallation of previous version complete."
else
    log "[INFO]    -> No previous version found."
fi

# 6. Update Package Feeds (best-effort so IPK dependencies resolve automatically)
log "[INFO] Updating package feeds..."
if [ "$PKG_MANAGER" = "opkg" ]; then
    opkg update >/dev/null 2>&1 || log "[WARN] opkg update failed, attempting installation anyway..."
elif [ "$PKG_MANAGER" = "apt" ]; then
    apt-get update >/dev/null 2>&1 || log "[WARN] apt-get update failed, attempting installation anyway..."
fi

# 7. Install the IPK
log "[INFO] Installing package..."
if [ "$PKG_MANAGER" = "opkg" ]; then
    opkg install --force-reinstall --force-overwrite "$TMP_FILE"
elif [ "$PKG_MANAGER" = "apt" ]; then
    dpkg -i "$TMP_FILE" && apt-get install -f -y
fi

INSTALL_STATUS=$?
rm -f "$TMP_FILE"
sync

if [ "$INSTALL_STATUS" -ne 0 ]; then
    log "[ERROR] Installation failed!"
    exit 1
fi

printf '%b\n' "${GREEN}====================================================${NC}"
printf '%b\n' "${GREEN}       $PLUGIN_NAME INSTALLATION COMPLETE           ${NC}"
printf '%b\n' "${GREEN}====================================================${NC}"
log "[OK] Installed ${RELEASE_TAG:-latest} (all / Python ${PY_VER:-3.x}) successfully."
log "[INFO] Please restart GUI / Enigma2 to activate changes."

exit 0
