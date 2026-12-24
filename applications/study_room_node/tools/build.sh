#!/bin/sh
# Builds MCUboot + the signed app. Usage: applications/study_room_node/tools/build.sh [app|boot|all]   (default all)
#   build/study_room_node/study_room.signed.bin  for tools/ota.py
#   build/study_room_mcuboot/mcuboot.bin       for tools/ota.py --bootloader
#   build/study_room_node/full.mot             both, for a USB flash (contains the Wi-Fi password)
set -e
cd "$(dirname "$0")/../../.."
APP=${APP:-$PWD/applications/study_room_node}
KEY=$APP/keys/study-room-signing-key.pem
OUT=${OUT:-$PWD/build/study_room_node}
MB=${MB:-$PWD/build/study_room_mcuboot}
OBJCOPY=${OBJCOPY:-$HOME/zephyr-sdk-1.0.1/gnu/rx-zephyr-elf/bin/rx-zephyr-elf-objcopy}
IMGTOOL_PY=${IMGTOOL_PY:-python3} # needs cbor2, click, cryptography, intelhex
CPU="-DEXTRA_CFLAGS=-mcpu=rx64m -DEXTRA_AFLAGS=-mcpu=rx64m -DEXTRA_LDFLAGS=-mcpu=rx64m"
export ZEPHYR_BASE=$PWD/external/zephyr
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*'

for p in patches/*.patch; do # Zephyr fixes this node depends on
	if ! git -C external/zephyr apply --reverse --check --ignore-whitespace "$PWD/$p" 2>/dev/null; then
		git -C external/zephyr apply --ignore-whitespace "$PWD/$p"
		echo "applied $p"
	fi
done

west() { # source dir, build dir, log name, extra cmake args
	src=$1 dir=$2; shift 2
	mkdir -p build
	.venv/bin/python tools/west_compat.py build -b fpb_rx140 "$src" -d "$dir" --pristine=auto -- $CPU "$@" >"$dir.log" 2>&1 ||
		{ grep -E 'error|Error|overflow|undefined' "$dir.log" | cut -c1-250 | grep -v '^ccache' | head -15; exit 1; }
	grep -E '(RAM|ROM):' "$dir.log" || true
}

if [ "${1:-all}" != app ]; then
	mkdir -p "$MB.d"
	{
		echo "CONFIG_BOOT_SIGNATURE_KEY_FILE=\"$KEY\""
		echo "CONFIG_CUSTOM_LINKER_SCRIPT=\"$APP/mcuboot/mcuboot.ld\""
	} >"$MB.d/paths.conf"
	west external/bootloader/mcuboot/boot/zephyr "$MB" \
		"-DEXTRA_CONF_FILE=$APP/mcuboot/mcuboot.conf;$MB.d/paths.conf" \
		"-DEXTRA_DTC_OVERLAY_FILE=$APP/mcuboot/mcuboot.overlay" $BOOT_ARGS
	"$OBJCOPY" -O binary -R .ofsm --gap-fill 0xff "$MB/zephyr/zephyr.elf" "$MB/mcuboot.bin"
	[ "$(stat -c %s "$MB/mcuboot.bin")" = 40960 ] || { echo "mcuboot.bin must be 40960 bytes"; exit 1; }
fi
if [ "${1:-all}" != boot ]; then
	west "$APP" "$OUT" $APP_ARGS
	"$OBJCOPY" -O binary -R .ofsm --gap-fill 0xff "$OUT/zephyr/zephyr.elf" "$OUT/app.bin"
	V=$(sed -n 's/^#define APP_VERSION_STRING *"\(.*\)"/\1/p' "$OUT/zephyr/include/generated/zephyr/app_version.h")
	$IMGTOOL_PY external/bootloader/mcuboot/scripts/imgtool.py sign -k "$KEY" --version "$V" --align 8 \
		--header-size 0x200 --pad-header --slot-size 0x1b000 --max-sectors 54 "$OUT/app.bin" "$OUT/study_room.signed.bin"
	echo "study_room.signed.bin $V, $(stat -c %s "$OUT/study_room.signed.bin") bytes"
fi
if [ -f "$MB/mcuboot.bin" ] && [ -f "$OUT/study_room.signed.bin" ]; then # slot 0 + bootloader
	(umask 077
	{ cat "$OUT/study_room.signed.bin"; head -c $((0x36000 - $(stat -c %s "$OUT/study_room.signed.bin"))) /dev/zero | tr '\0' '\377'
	  cat "$MB/mcuboot.bin"; } >"$OUT/full.bin")
	(umask 077; "$OBJCOPY" -I binary -O srec --srec-forceS3 --change-addresses 0xfffc0000 "$OUT/full.bin" "$OUT/full.mot")
	echo "full.mot ready (USB)"
fi
