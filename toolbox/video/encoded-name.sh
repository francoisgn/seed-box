#!/usr/bin/env bash
# File name for a re-encoded copy, so the name keeps describing the file: the
# old resolution and codec words are replaced by the real ones of the new file.
#   <base>.<res>p.[<source>.]<vcodec>.<acodec>[-<suffix>].<ext>
# Also: a trailing "-WORD" in capitals is dropped, YY.MM.DD dates become YYYYMMDD,
# a DOLBY word is kept only when the new audio is Dolby (AC3, EAC3, TRUEHD).
# Usage: encoded-name.sh OLD_NAME VCODEC ACODEC HEIGHT [SUFFIX]   (or NAME_SUFFIX=word encoded-name.sh ...)
#   OLD_NAME  file name with extension; VCODEC x265|x264|...; ACODEC AAC|AC3|EAC3|...
#   HEIGHT    pixel height of the new file (1080 -> 1080p); SUFFIX optional word appended after a hyphen
# Output extension is .mp4 unless EXT is set in the environment.
# Example: encoded-name.sh My.Holiday.24.07.14.1080p.WEB-DL.H264-CAM.mkv x265 AAC 720
#   -> My.Holiday.20240714.720p.WEB-DL.x265.AAC.mp4
set -eu
die() { echo "ko $*" >&2; exit 1; }
case "${1:-}" in -h | --help) sed -n '2,/^set -eu/p' "$0" | sed '$d;s/^# \{0,1\}//'; exit 0 ;; esac
[ $# -ge 4 ] || die "usage: encoded-name.sh OLD_NAME VCODEC ACODEC HEIGHT [SUFFIX]"
old="$1" v="$2" a="$3" h="$4" suffix="${5:-${NAME_SUFFIX:-}}"
ext="${EXT:-mp4}"
stem="${old%.*}"

# 1. trailing "-WORD" in capitals (a source word such as WEB-DL is not one)
last="${stem##*-}"
if [ "$last" != "$stem" ] && ! printf '%s' "$last" | grep -q '[a-z]' && ! printf '%s' "$stem" | grep -qE '(^|\.)WEB-DL$'; then stem="${stem%-*}"; fi
# 2. container words, old resolution and codec words
stem="$(printf '%s' "$stem" | sed -E 's/\.(MP4|WMV|AVI|MKV|MOV)(\.|$)/\2/g; s/\.[0-9]{3,4}p(\.|$)/\1/g; s/\.(x264|x265|H\.?264|H\.?265|HEVC|AVC|XviD|DivX)(\.|$)/\2/gI')"
# 3. DOLBY word only for Dolby audio
case "$a" in AC3 | EAC3 | TRUEHD) ;; *) stem="$(printf '%s' "$stem" | sed -E 's/\.DOLBY(\.[A-Z])*(\.|$)/\2/')" ;; esac
# 4. YY.MM.DD -> YYYYMMDD
stem="$(printf '%s' "$stem" | sed -E 's/\.([0-9]{2})\.([0-9]{2})\.([0-9]{2})(\.|$)/.20\1\2\3\4/')"
# 5. resolution before the source word, else at the end
if printf '%s' "$stem" | grep -qE '\.(BluRay|BDRip|WEB-DL|WEBRip|DVDRip|HDTV|BRRip)(\.|$)'; then
  stem="$(printf '%s' "$stem" | sed -E "s/\.(BluRay|BDRip|WEB-DL|WEBRip|DVDRip|HDTV|BRRip)(\.|$)/.${h}p.\1\2/")"
else
  stem="$stem.${h}p"
fi
stem="$(printf '%s' "$stem" | sed -E 's/\.{2,}/./g; s/\.$//')"
printf '%s.%s.%s%s.%s\n' "$stem" "$v" "$a" "${suffix:+-$suffix}" "$ext"
