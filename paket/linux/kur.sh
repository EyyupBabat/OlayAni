#!/usr/bin/env bash
# Olay Anı — Linux tek komut kurulum (sudo YOK, her şey kullanıcı klasörüne).
#
#   Yollar (hangisi kolaysa):
#   a) Sürümler sayfasından kur.sh + olayani-linux-<sürüm>.tar.gz dosyalarını AYNI klasöre indir, sonra:  bash kur.sh
#      (betik yanındaki en yeni olayani-linux-*.tar.gz'yi kendiliğinden kullanır)
#   b) tek komut:
#      curl -fsSL https://raw.githubusercontent.com/EyyupBabat/OlayAni/main/paket/linux/kur.sh | bash
#      (kod da gh ile indirilir: önce son sürüm arşivi, yoksa ana dal)
#   bash kur.sh [--otomatik-baslat] [--modelsiz] [--cuda] [--sudo-sorma] [--acma]
#     Varsayılan: her şeyi kurar = uygulama + Python ortamı + ffmpeg + llama.cpp + yapay zekâ modelleri (~5 GB, ilerleme çubuğu, kaldığı yerden sürer).
#     --modelsiz: modelleri indirme (sonra aynı komutla ya da uygulamadaki sihirbazdan). --cuda: NVIDIA CUDA kütüphanelerini zorla kur
#     (nvidia-smi varsa zaten kendiliğinden kurulur, ~1 GB). --sudo-sorma: eksik sistem paketi için sudo SORMA, yalnız komutu yaz.
#     --acma: kurulum bitince programı açma. Tekrar çalıştırmak GÜNCELLER (kod yenilenir; ayar/veri/modeller korunur, inenler yeniden inmez).
#   bash kur.sh --kaldir [--veriyi-de-sil]        (kurulumdan sonra: olayani-kaldir [--veriyi-de-sil])
#
# Ortam değişkenleri:
#   OLAYANI_KAYNAK   yerel klasör ya da .tar.gz dosyası/adresi (yerel test; yoksa betiğin yanındaki arşiv, o da yoksa GitHub'dan indirilir)
#   OLAYANI_ARSIV    indirilecek .tar.gz adresi (varsayılan: depo ana dalı)
#   OLAYANI_DEPO     GitHub "sahip/depo" (varsayılan: EyyupBabat/OlayAni)
#   OLAYANI_KURULUM_KOKU  kurulum kökü (varsayılan: ev klasöründe görünür ~/Programlar/OlayAni). XDG_DATA_HOME AÇIKÇA verilmişse kök $XDG_DATA_HOME/olayani olur.
#   HTTPS_PROXY/HTTP_PROXY/ALL_PROXY saygı görür
# Kurulanlar: <kök>/{app,venv,veri,araclar} (veri = modeller, ayarlar, çıktılar), ~/.local/bin/{olayani,olayani-kaldir}, ~/.local/share/applications/olay-ani.desktop, simgeler.
# ESKİ kurulum (~/.local/share/olayani) varsa veri kaybı olmadan yeni köke taşınır; eski yerde kısa NEREYE_TASINDI.txt kalır.
# Kaldırma, kullanıcı verisini (veri/: config, .env, chat kayıtları, modeller, çıktılar) SORMADAN silmez; yalnız --veriyi-de-sil ile siler.
set -euo pipefail

VERI_KOKU="${XDG_DATA_HOME:-$HOME/.local/share}"          # masaüstü girişi + simgeler burada (XDG)
if [ -n "${OLAYANI_KURULUM_KOKU:-}" ]; then KOK="${OLAYANI_KURULUM_KOKU%/}"
elif [ -n "${XDG_DATA_HOME:-}" ]; then KOK="$XDG_DATA_HOME/olayani"
else KOK="$HOME/Programlar/OlayAni"; fi
ESKI_KOK="$VERI_KOKU/olayani"                              # eski varsayılan kurulum yeri (taşınır)
BIN="$HOME/.local/bin"
UYG="$VERI_KOKU/applications"
SIMGELER="$VERI_KOKU/icons/hicolor"
OTO="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/olay-ani.desktop"
DEPO="${OLAYANI_DEPO:-EyyupBabat/OlayAni}"
BOYUTLAR="16 24 32 48 64 128 256 512"
SUDO_SOR=1

bilgi() { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
uyari() { printf '\033[1;33mUyarı:\033[0m %s\n' "$*" >&2; }
hata()  { printf '\033[1;31mHata:\033[0m %s\n' "$*" >&2; exit 1; }

dene() {   # dene <sayi> komut... : zayıf internette yeniden dener (kaldığı yerden: uv/curl önbelleği ve -C -)
  local n="$1"; shift; local i
  for i in $(seq 1 "$n"); do "$@" && return 0; uyari "Deneme $i/$n başarısız, 5 sn sonra tekrar: $1"; sleep 5; done
  return 1
}

tty_var_mi() { ( : </dev/tty ) 2>/dev/null; }   # curl | bash'te stdin betiktir; soru için terminali (/dev/tty) kullan

sistem_paketleri() {   # Eksik sistem kütüphaneleri varsa NEDENİNİ söyler, sudo'yu YALNIZ sen "e" dersen çalıştırır
  local id="" like="" paketler="" nedenler="" kmd=""
  [ -r /etc/os-release ] && { id="$(. /etc/os-release; echo "${ID:-}")"; like="$(. /etc/os-release; echo "${ID_LIKE:-}")"; }
  local mpv_yok=0 pango_yok=0 vk_yok=0 ff_yok=0
  local kutup; kutup="$(ldconfig -p 2>/dev/null || true)"     # bir kez oku: "ldconfig | grep -q" pipefail'de SIGPIPE ile yanlış "yok" der
  case "$kutup" in *libmpv.so*) ;; *) mpv_yok=1 ;; esac
  case "$kutup" in *libpango-1.0*) ;; *) pango_yok=1 ;; esac
  case "$kutup" in *libvulkan.so.1*) ;; *) vk_yok=1 ;; esac
  [ -x "$KOK/araclar/ffmpeg" ] || command -v ffmpeg >/dev/null 2>&1 || ff_yok=1
  [ "$((mpv_yok + pango_yok + vk_yok + ff_yok))" = 0 ] && return 0
  local arch=0 deb=0 fed=0
  case " $id $like " in
    *" arch "*|*" manjaro "*|*" endeavouros "*) arch=1 ;;
    *" debian "*|*" ubuntu "*) deb=1 ;;
    *" fedora "*|*" rhel "*) fed=1 ;;
  esac
  # (paket adları) mpv=libmpv, pango=PDF raporu, vulkan=yapay zekâ modelinin ekran kartı hızlandırması, ffmpeg=sudo'suz statik sürüm inmediyse
  [ "$mpv_yok" = 1 ]   && { nedenler="$nedenler\n  - libmpv: canlı video önizleme"; paketler="$paketler $( [ $arch = 1 ] && echo mpv; [ $deb = 1 ] && echo libmpv2; [ $fed = 1 ] && echo mpv-libs || true )"; }
  [ "$pango_yok" = 1 ] && { nedenler="$nedenler\n  - pango: PDF rapor ve yorum görselleri"; paketler="$paketler $( [ $arch = 1 ] && echo pango; [ $deb = 1 ] && echo libpango-1.0-0 libpangoft2-1.0-0; [ $fed = 1 ] && echo pango || true )"; }
  [ "$vk_yok" = 1 ]    && { nedenler="$nedenler\n  - vulkan yükleyici: yapay zekâ modelinin ekran kartında hızlı çalışması"; paketler="$paketler $( [ $arch = 1 ] && echo vulkan-icd-loader; [ $deb = 1 ] && echo libvulkan1; [ $fed = 1 ] && echo vulkan-loader || true )"; }
  [ "$ff_yok" = 1 ]    && { nedenler="$nedenler\n  - ffmpeg: kesit/ses işleme (sudo'suz sürüm indirilemedi)"; paketler="$paketler ffmpeg"; }
  [ "$deb" = 1 ] && paketler="$paketler libegl1 libxkbcommon-x11-0 libdbus-1-3"
  [ -n "${paketler// /}" ] || { uyari "Eksik sistem paketi var ama dağıtımın tanınmadı; libmpv, pango, vulkan yükleyici, ffmpeg paketlerini kendin kur."; return 0; }
  [ "$arch" = 1 ] && kmd="sudo pacman -S --needed $paketler"
  [ "$deb" = 1 ]  && kmd="sudo apt install -y $paketler"
  [ "$fed" = 1 ]  && kmd="sudo dnf install -y $paketler"
  uyari "Bazı sistem kütüphaneleri eksik; bunlar kullanıcı klasörüne kurulamaz, yönetici (sudo) izni ister:"
  printf '%b\n' "$nedenler" >&2
  printf '  Komut: %s\n' "$kmd" >&2
  if [ "$SUDO_SOR" = 1 ] && tty_var_mi; then
    local c=""
    printf 'Bu komutu şimdi çalıştırayım mı? (sudo parolanı terminal ister; ben görmem) [e/H] ' >&2
    read -r c </dev/tty || c=""
    case "$c" in e|E|evet|Evet) if $kmd </dev/tty; then bilgi "Sistem paketleri kuruldu."; else uyari "Sistem paketleri kurulamadı; komutu kendin çalıştırabilirsin."; fi ;;
      *) bilgi "Atlandı. İstediğinde yukarıdaki komutu kendin çalıştır; eksikse video önizleme/PDF/yapay zekâ hızlandırma çalışmaz." ;; esac
  else
    uyari "Yukarıdaki komutu kendin çalıştır (kurulum sudo'yu kendiliğinden çalıştırmaz)."
  fi
}

# Büyük dosya: ilerleme çubuğu + kaldığı yerden (curl -C -) + SHA256; program aynı .tamam işaretini (olayani/analiz/modeller.py) kullanır.
model_indir() {   # model_indir <url> <hedef> <boyut> <sha256|->
  local url="$1" hedef="$2" boyut="$3" sha="$4" ad; ad="$(basename "$hedef")"
  if [ -f "$hedef.tamam" ] && [ -f "$hedef" ] && [ "$(stat -c %s "$hedef")" = "$boyut" ]; then bilgi "Var: $ad"; return 0; fi
  mkdir -p "$(dirname "$hedef")"
  bilgi "İndiriliyor: $ad ($((boyut / 1048576)) MB)"
  local i
  for i in $(seq 1 20); do
    [ -f "$hedef.part" ] && [ "$(stat -c %s "$hedef.part")" = "$boyut" ] && break
    curl -fL -C - --progress-bar --connect-timeout 30 -o "$hedef.part" "$url" && break
    if [ "$?" = 33 ]; then   # 33 = sunucu Range desteklemiyor ya da dosya zaten tam: tam değilse baştan başla
      [ -f "$hedef.part" ] && [ "$(stat -c %s "$hedef.part")" = "$boyut" ] && break
      rm -f "$hedef.part"; continue
    fi
    uyari "Bağlantı kesildi; 10 sn sonra kaldığı yerden sürer ($i/20)"; sleep 10
  done
  [ -f "$hedef.part" ] && [ "$(stat -c %s "$hedef.part")" = "$boyut" ] || { uyari "$ad tamamlanamadı; aynı komutu tekrar çalıştır, kaldığı yerden sürer."; return 1; }
  if [ "$sha" != "-" ]; then
    printf '%s  %s\n' "$sha" "$hedef.part" | sha256sum -c --status - || { rm -f "$hedef.part"; uyari "$ad bozuk indi (SHA256), silindi; tekrar çalıştır."; return 1; }
  fi
  mv "$hedef.part" "$hedef"
  printf '{"boyut": %s, "sha256": %s, "zaman": %s}' "$boyut" "$([ "$sha" = "-" ] && echo null || echo "\"$sha\"")" "$(date +%s)" > "$hedef.tamam"
}

modelleri_indir() {   # Hugging Face / GitHub'dan; sabitler olayani/analiz/modeller.py ile aynı olmalı
  local d="$KOK/veri/data/modeller" hf="${OLAYANI_MODEL_TABAN:-https://huggingface.co}" ok=0
  local ll="${OLAYANI_LLAMA_TABAN:-https://github.com/ggml-org/llama.cpp/releases/download/b12738}"
  [ "$(uname -m)" = x86_64 ] || uyari "llama.cpp hazır sürümü yalnız x86_64 için; bu mimaride özet modeli kurulamayabilir."
  model_indir "$ll/llama-b12738-bin-ubuntu-vulkan-x64.tar.gz" "$d/llama.cpp/llama-b12738-vulkan.tar.gz" 37116706 9f1903a47cad278ed1d52c601ce781ac75dcbea3a85de2fa1453561f6449e082 || ok=1
  model_indir "$hf/deepdml/faster-whisper-large-v3-turbo-ct2/resolve/main/model.bin" "$d/whisper-large-v3-turbo/model.bin" 1617884929 e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da || ok=1
  model_indir "$hf/bartowski/google_gemma-3-4b-it-GGUF/resolve/main/google_gemma-3-4b-it-Q4_K_M.gguf" "$d/gemma-3-4b-it/google_gemma-3-4b-it-Q4_K_M.gguf" 2489758112 4996030242583a40aa151ff93f49ed787ac8c25e4120c3ae4588b2e2a7d1ae94 || ok=1
  model_indir "$hf/ggml-org/gemma-3-4b-it-GGUF/resolve/main/mmproj-model-f16.gguf" "$d/gemma-3-4b-it/mmproj-model-f16.gguf" 851251104 8c0fb064b019a6972856aaae2c7e4792858af3ca4561be2dbf649123ba6c40cb || ok=1
  # küçük dosyalar + llama.cpp'yi açma + doğrulama: programın kendi kurucusu (inenleri atlar)
  ( cd "$KOK/app" && OLAYANI_KURULU=1 OLAYANI_KOK="$KOK/veri" PATH="$KOK/araclar:$PATH" "$KOK/venv/bin/python" modelleri_kur.py --pip-yok ) || ok=1
  [ "$ok" = 0 ] || uyari "Bazı model dosyaları inmedi. Sorun değil: program yine açılır; aynı komutu tekrar çalıştır ya da uygulamadaki kurulum sihirbazından sürdür."
}

arac_indir() {   # arac_indir <ad> <url> : kullanıcı klasörüne (araclar/), kaldığı yerden
  local ad="$1" url="$2"
  mkdir -p "$KOK/araclar"
  dene 4 curl -fL -C - --retry 3 -o "$KOK/araclar/$ad.part" "$url" && mv "$KOK/araclar/$ad.part" "$KOK/araclar/$ad" && chmod 755 "$KOK/araclar/$ad"
}

araclari_hazirla() {   # sistemde yoksa sudo'suz tek dosyalık araçlar
  local mimari; mimari="$(uname -m)"
  if ! command -v cloudflared >/dev/null 2>&1 && [ ! -x "$KOK/araclar/cloudflared" ]; then
    case "$mimari" in x86_64) m=amd64 ;; aarch64|arm64) m=arm64 ;; *) m="" ;; esac
    [ -n "$m" ] && { bilgi "cloudflared indiriliyor (kullanıcı klasörüne)"; arac_indir cloudflared "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$m" || uyari "cloudflared indirilemedi; sonra tekrar çalıştır."; }
  fi
  if ! command -v ffmpeg >/dev/null 2>&1 && [ ! -x "$KOK/araclar/ffmpeg" ] && [ "$mimari" = x86_64 ]; then
    bilgi "ffmpeg yok; statik sürüm indiriliyor (kullanıcı klasörüne, ~100 MB)"
    local t="$TMP/ff.tar.xz"
    if dene 4 curl -fL -C - --retry 3 -o "$t" "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz"; then
      tar -xJf "$t" -C "$TMP" --wildcards '*/bin/ffmpeg' '*/bin/ffprobe' && cp "$TMP"/ffmpeg-*/bin/ffmpeg "$TMP"/ffmpeg-*/bin/ffprobe "$KOK/araclar/" || uyari "ffmpeg açılamadı."
    else uyari "ffmpeg indirilemedi; dağıtım paketiyle kur."; fi
  fi
}

onbellek_yenile() {
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$UYG" >/dev/null 2>&1 || true
  command -v gtk-update-icon-cache  >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$SIMGELER" >/dev/null 2>&1 || true
  command -v kbuildsycoca6          >/dev/null 2>&1 && kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
}

guvenli_kok() {   # rm -rf'den önce: yol gerçekten .../olayani ile mi bitiyor, boş/kök değil mi
  case "$KOK" in */olayani|*/OlayAni) [ "${#KOK}" -gt 12 ] && [ "$KOK" != "$HOME" ] || hata "Güvensiz kurulum yolu: $KOK" ;; *) hata "Güvensiz kurulum yolu: $KOK" ;; esac
}

# ---------------------------------------------------------------- eski yerden taşıma
eski_tasi() {   # ~/.local/share/olayani -> yeni kök. Veri kaybı yok: aynı dosya sisteminde mv, değilse kopyala + doğrula + sonra sil.
  [ -d "$ESKI_KOK" ] && [ ! -e "$KOK" ] && [ "$ESKI_KOK" != "$KOK" ] || return 0
  [ -L "$ESKI_KOK" ] && return 0
  bilgi "Eski kurulum bulundu: $ESKI_KOK -> $KOK (taşınıyor; verin korunur)"
  mkdir -p "$(dirname "$KOK")"
  if [ "$(stat -c %d "$ESKI_KOK")" = "$(stat -c %d "$(dirname "$KOK")")" ]; then
    mv "$ESKI_KOK" "$KOK" || hata "Taşıma başarısız: $ESKI_KOK"
  else
    cp -a "$ESKI_KOK" "$KOK" || { rm -rf "$KOK"; hata "Kopyalama başarısız (yer yok?); eski kurulum yerinde duruyor."; }
    local a b
    a="$(cd "$ESKI_KOK" && find . | wc -l):$(du -sb "$ESKI_KOK" | cut -f1)"
    b="$(cd "$KOK" && find . | wc -l):$(du -sb "$KOK" | cut -f1)"
    if [ "$a" != "$b" ]; then rm -rf "$KOK"; hata "Kopya doğrulanamadı ($a != $b); eski kurulum yerinde duruyor."; fi
    rm -rf "$ESKI_KOK"
  fi
  rm -rf "$KOK/venv"      # sanal ortam taşınınca bozulur (mutlak yollar); aşağıdaki kurulum onu yeniden kurar
  mkdir -p "$ESKI_KOK"
  printf 'Olay Anı artık burada: %s\nEski konumdaki her şey (ayarlar, modeller, çıktılar) oraya taşındı.\nBaşlatmak için: olayani   (ya da uygulama menüsünden)\n' "$KOK" > "$ESKI_KOK/NEREYE_TASINDI.txt"
  bilgi "Taşındı. Eski yerde NEREYE_TASINDI.txt bırakıldı."
}

# ---------------------------------------------------------------- kaldırma
kaldir() {
  local veriyi_sil=0
  for a in "$@"; do [ "$a" = "--veriyi-de-sil" ] && veriyi_sil=1; done
  guvenli_kok
  bilgi "Olay Anı kaldırılıyor"
  rm -f "$BIN/olayani" "$BIN/olayani-kaldir" "$UYG/olay-ani.desktop" "$OTO"
  for b in $BOYUTLAR; do rm -f "$SIMGELER/${b}x${b}/apps/olay-ani.png"; done
  rm -f "$SIMGELER/scalable/apps/olay-ani.svg"
  local mk; mk="$(command -v xdg-user-dir >/dev/null 2>&1 && xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
  rm -f "$mk/olay-ani.desktop"
  rm -rf "$KOK/app" "$KOK/venv" "$KOK/araclar"
  rm -f "$ESKI_KOK/NEREYE_TASINDI.txt"; rmdir "$ESKI_KOK" 2>/dev/null || true     # taşıma notu (başka şey yoksa klasör de gider)
  if [ "$veriyi_sil" = 1 ]; then
    rm -rf "$KOK"
    bilgi "Kullanıcı verisi de silindi: $KOK"
  else
    rm -f "$KOK/kur.sh"
    [ -d "$KOK/veri" ] && bilgi "Verin KORUNDU: $KOK/veri  (tamamen silmek için: olayani-kaldir --veriyi-de-sil, ya da elle rm -rf)" || rmdir "$KOK" 2>/dev/null || true
  fi
  onbellek_yenile
  bilgi "Kaldırma bitti."
}

# ---------------------------------------------------------------- kurulum
uv_bul_ya_da_kur() {
  if command -v uv >/dev/null 2>&1; then UV="$(command -v uv)"; return; fi
  for d in "$HOME/.local/bin/uv" "$KOK/uv-bin/uv"; do [ -x "$d" ] && { UV="$d"; return; }; done
  bilgi "uv indiriliyor (kullanıcı klasörüne, sudo yok)"
  command -v curl >/dev/null 2>&1 || hata "curl gerekli."
  curl -fsSL https://astral.sh/uv/install.sh | UV_UNMANAGED_INSTALL="$KOK/uv-bin" UV_NO_MODIFY_PATH=1 sh >/dev/null
  UV="$KOK/uv-bin/uv"; [ -x "$UV" ] || hata "uv kurulamadı (ağ/proxy kontrol et)."
}

kaynagi_hazirla() {   # TMP/kaynak altına kod ağacını koyar
  local src="${OLAYANI_KAYNAK:-}" dst="$TMP/kaynak"
  mkdir -p "$dst"
  if [ -n "$src" ] && [ -d "$src" ]; then
    bilgi "Kaynak: yerel klasör $src"
    tar -C "$src" \
      --exclude=./.git --exclude=./.github --exclude=./.claude --exclude=./.venv --exclude=./data --exclude=./output --exclude=./logs \
      --exclude=./referans --exclude=./docs --exclude=./tests --exclude=./modeller --exclude=./config.yaml --exclude=./.env --exclude='./.env.*' \
      --exclude=__pycache__ --exclude='*.pyc' --exclude='*.gguf' --exclude=./araclar -cf - . | tar -C "$dst" -xf -
    return
  fi
  local arsiv="${OLAYANI_ARSIV:-}"
  [ -n "$src" ] && arsiv="$src"
  if [ -z "$arsiv" ]; then   # 1) betiğin yanındaki en yeni sürüm arşivi (Sürümler sayfasından indirilmişse)
    local yan="" bd=""
    [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ] && bd="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    [ -n "$bd" ] && yan="$(ls -1 "$bd"/olayani-linux-*.tar.gz 2>/dev/null | sort -V | tail -n 1 || true)"
    if [ -n "$yan" ]; then arsiv="$yan"; bilgi "Betiğin yanındaki arşiv kullanılıyor: $(basename "$yan")"; fi
  fi
  if [ -z "$arsiv" ]; then   # 2) girişsiz indirme (herkese açık depo), olmazsa 3) gh ile (gizli depo)
    command -v curl >/dev/null 2>&1 || hata "curl gerekli."
    bilgi "Kod indiriliyor: https://github.com/$DEPO (ana dal)"
    if curl -fSL --retry 3 -o "$TMP/kod.tar.gz" "https://github.com/$DEPO/archive/refs/heads/main.tar.gz" 2>/dev/null; then
      arsiv="$TMP/kod.tar.gz"
    elif command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
      bilgi "Depo gizli görünüyor; gh ile indiriliyor."
      mkdir -p "$TMP/gh"
      if gh release download --repo "$DEPO" --pattern 'olayani-linux-*.tar.gz' --dir "$TMP/gh" >/dev/null 2>&1; then
        arsiv="$(ls -1 "$TMP"/gh/olayani-linux-*.tar.gz | sort -V | tail -n 1)"
      elif gh api "repos/$DEPO/tarball/main" > "$TMP/kod.tar.gz" 2>/dev/null; then
        arsiv="$TMP/kod.tar.gz"
      else
        hata "gh ile kod indirilemedi (depoya erişimin var mı? 'gh auth status' kontrol et)."
      fi
    else
      hata "Depo gizli: Sürümler sayfasından kur.sh ve olayani-linux-….tar.gz dosyalarını aynı klasöre indirip 'bash kur.sh' çalıştır ya da 'gh auth login' yap."
    fi
  fi
  case "$arsiv" in
    http://*|https://*) bilgi "Kod indiriliyor: $arsiv"; command -v curl >/dev/null 2>&1 || hata "curl gerekli."
                        curl -fSL --retry 3 -o "$TMP/kod.tar.gz" "$arsiv" || hata "Kod indirilemedi: $arsiv"; arsiv="$TMP/kod.tar.gz" ;;
    *) [ -f "$arsiv" ] || hata "Kaynak bulunamadı: $arsiv" ;;
  esac
  tar -xzf "$arsiv" -C "$dst" --strip-components=1
}

kur() {
  local oto=0 cuda=0 modeller=1 ac=1
  command -v nvidia-smi >/dev/null 2>&1 && cuda=1
  for a in "$@"; do case "$a" in --otomatik-baslat) oto=1 ;; --cuda) cuda=1 ;; --modelsiz) modeller=0 ;; --modeller) modeller=1 ;; --sudo-sorma) SUDO_SOR=0 ;; --acma) ac=0 ;; esac; done
  guvenli_kok
  [ "$(id -u)" -ne 0 ] || hata "root olarak çalıştırma; normal kullanıcıyla çalıştır (sudo gerekmez)."
  eski_tasi
  mkdir -p "$KOK" "$BIN" "$UYG" "$KOK/veri" "$KOK/araclar"
  TMP="$(mktemp -d "${TMPDIR:-/tmp}/olayani-kur.XXXXXX")"; trap 'rm -rf "$TMP"' EXIT
  kaynagi_hazirla
  [ -f "$TMP/kaynak/uygulama.py" ] || hata "Kaynakta uygulama.py yok; arşiv/klasör yanlış."
  # 1) kod
  bilgi "Uygulama kodu kuruluyor: $KOK/app"
  rm -rf "$KOK/app"; mkdir -p "$KOK/app"
  cp -a "$TMP/kaynak/." "$KOK/app/"
  [ -f "$KOK/app/paket/SURUM" ] && cp "$KOK/app/paket/SURUM" "$KOK/app/SURUM"
  cp "$KOK/app/SURUM" "$KOK/app/KURULU" 2>/dev/null || echo kurulu > "$KOK/app/KURULU"
  [ -f "$KOK/veri/config.yaml" ] || cp "$KOK/app/paket/config.varsayilan.yaml" "$KOK/veri/config.yaml" 2>/dev/null || true
  # 2) python + venv (uv)
  uv_bul_ya_da_kur
  bilgi "Python 3.14 + sanal ortam (uv): $KOK/venv"
  "$UV" python find 3.14 >/dev/null 2>&1 || dene 3 "$UV" python install 3.14 >/dev/null 2>&1 || hata "Python 3.14 kurulamadı."
  "$UV" venv --python 3.14 --allow-existing "$KOK/venv" >/dev/null
  bilgi "Paketler kuruluyor (ilk seferde indirme büyük olabilir)"
  dene 4 "$UV" pip install --python "$KOK/venv/bin/python" -r "$KOK/app/requirements.txt" || hata "Paket kurulumu başarısız (ağ/proxy?). Aynı komutu tekrar çalıştır: kaldığı yerden sürer."
  if [ "$cuda" = 1 ]; then dene 3 "$UV" pip install --python "$KOK/venv/bin/python" -r "$KOK/app/requirements-cuda.txt" || uyari "CUDA paketleri kurulamadı (isteğe bağlı)."; fi
  # 3) başlatıcı + kaldırıcı
  cp "$0" "$KOK/kur.sh" 2>/dev/null || cp "$KOK/app/paket/linux/kur.sh" "$KOK/kur.sh"
  chmod 755 "$KOK/kur.sh"
  cat > "$BIN/olayani" <<EOF
#!/bin/sh
# Olay Anı başlatıcı (kur.sh yazdı). Seçenekler: --surum | --duman | --kaldir [--veriyi-de-sil] | (diğerleri uygulamaya gider)
K="$KOK"
export OLAYANI_KURULU=1 OLAYANI_KOK="\$K/veri"
export PATH="\$K/araclar:\$PATH"
cd "\$K/app" || exit 1
case "\$1" in
  --surum) cat "\$K/app/SURUM" 2>/dev/null || echo ?; exit 0 ;;
  --duman) exec "\$K/venv/bin/python" -m olayani.sistem --duman ;;
  --kaldir) shift; exec bash "\$K/kur.sh" --kaldir "\$@" ;;
esac
exec "\$K/venv/bin/python" "\$K/app/uygulama.py" "\$@"
EOF
  printf '#!/bin/sh\nexec bash "%s/kur.sh" --kaldir "$@"\n' "$KOK" > "$BIN/olayani-kaldir"
  chmod 755 "$BIN/olayani" "$BIN/olayani-kaldir"
  # 4) simgeler + .desktop (KDE/GNOME)
  for b in $BOYUTLAR; do
    mkdir -p "$SIMGELER/${b}x${b}/apps"; cp "$KOK/app/paket/simge/olay-ani-$b.png" "$SIMGELER/${b}x${b}/apps/olay-ani.png"
  done
  mkdir -p "$SIMGELER/scalable/apps"; cp "$KOK/app/paket/simge/olay-ani.svg" "$SIMGELER/scalable/apps/olay-ani.svg"
  masaustu_yaz() {  # $1 hedef, $2 ek argüman
    sed -e "s|^Exec=.*|Exec=\"$BIN/olayani\"$2|" -e "s|^Path=.*|Path=$KOK/veri|" "$KOK/app/paket/olay-ani.desktop.sablon" > "$1"
    chmod 644 "$1"
  }
  masaustu_yaz "$UYG/olay-ani.desktop" ""
  if [ "$oto" = 1 ]; then mkdir -p "$(dirname "$OTO")"; masaustu_yaz "$OTO" " --tepside"; fi
  onbellek_yenile
  # 5) doğrulama
  bilgi "Doğrulama"
  "$BIN/olayani" --surum
  "$BIN/olayani" --duman >/dev/null || hata "Kurulum doğrulaması başarısız."
  QT_QPA_PLATFORM=offscreen "$KOK/venv/bin/python" -c "from PySide6.QtWidgets import QApplication; QApplication([]); print('Qt tamam')" \
    || hata "PySide6 açılamadı."
  case ":$PATH:" in *":$BIN:"*) ;; *) uyari "$BIN PATH'inde değil; uygulama menüsünden aç ya da: export PATH=\"$BIN:\$PATH\"" ;; esac
  araclari_hazirla
  sistem_paketleri
  if [ "$modeller" = 1 ]; then
    bilgi "Yapay zekâ modelleri indiriliyor (~5 GB; kopsa da aynı komut kaldığı yerden sürer)"
    modelleri_indir
  else
    bilgi "Yapay zekâ modelleri atlandı. Sonra: bash $KOK/kur.sh   (ya da uygulamadaki kurulum sihirbazı)"
  fi
  bilgi "Bitti. Uygulama menüsünde 'Olay Anı' diye aranabilir, ya da terminalde: olayani"
  bilgi "Kaldırmak için: olayani-kaldir   (verini silmek için: olayani-kaldir --veriyi-de-sil)"
  if [ "$ac" = 1 ] && { [ -n "${WAYLAND_DISPLAY:-}" ] || [ -n "${DISPLAY:-}" ]; }; then
    bilgi "Program açılıyor; kurulum sihirbazı gerisini anlatır."
    nohup "$BIN/olayani" >/dev/null 2>&1 &
  fi
}

main() {
  case "${1:-}" in
    --kaldir) shift; kaldir "$@" ;;
    -h|--yardim|--help) sed -n '2,20p' "$0" 2>/dev/null || true ;;
    *) kur "$@" ;;
  esac
}
[ -n "${OLAYANI_KUR_KUTUPHANE:-}" ] || main "$@"
