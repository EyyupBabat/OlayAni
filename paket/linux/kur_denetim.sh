#!/usr/bin/env bash
# kur.sh sistem_paketleri(): eksik kütüphane varken betiği (set -e) öldürmemeli, sudo komutunu yazıp sürmeli.
# Hem "her şey var" hem "hepsi eksik" (sahte boş ldconfig) dağıtımlarında denenir. Ağ/sudo yok.
set -euo pipefail
cd "$(dirname "$0")"
S="$(mktemp -d "${RUNNER_TEMP:-$HOME/.cache}/kurden.XXXX")"; trap 'rm -rf "$S"' EXIT
printf '#!/bin/sh\nexit 0\n' > "$S/ldconfig"; chmod +x "$S/ldconfig"
calistir() {   # $1 = os-release ID, $2 = PATH öneki (boş: gerçek ldconfig)
  printf 'ID=%s\n' "$1" > "$S/os-release"
  PATH="$2$PATH" bash -c "set -euo pipefail; source <(sed -n '/^sistem_paketleri()/,/^}/p' kur.sh | sed 's#/etc/os-release#$S/os-release#g');
    uyari(){ echo \"U: \$*\" >&2; }; bilgi(){ :; }; tty_var_mi(){ return 1; }; SUDO_SOR=0; KOK=/yok; sistem_paketleri; echo SURDU"
}
for d in arch ubuntu fedora bilinmeyen; do
  c="$(calistir "$d" "$S:" 2>&1)" || { echo "HATA ($d, eksik): betik öldü"; echo "$c"; exit 1; }
  case "$c" in *SURDU*) ;; *) echo "HATA ($d): sürmedi"; exit 1 ;; esac
  case "$d" in bilinmeyen) ;; *) case "$c" in *"Komut: sudo"*) ;; *) echo "HATA ($d): sudo komutu yazılmadı"; exit 1 ;; esac ;; esac
done
c="$(calistir ubuntu "" 2>&1)" || { echo "HATA (gerçek ldconfig): betik öldü"; echo "$c"; exit 1; }
echo "kur.sh sistem_paketleri denetimi tamam"
