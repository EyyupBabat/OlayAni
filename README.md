<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/ekran/banner-koyu.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/ekran/banner-acik.svg">
  <img alt="Olay Anı — Kick chat'i patladığı an, Short'un hazır." src="docs/ekran/banner-koyu.svg" width="100%">
</picture>

<br>

[![Windows kurulumunu indir](https://img.shields.io/badge/Windows-Kurulumu%20indir-14B85F?style=for-the-badge&logo=windows&logoColor=white&labelColor=0F0F12)](../../releases/latest/download/OlayAni-Kurulum-Windows.exe)
&nbsp;
[![Linux kurulumu](https://img.shields.io/badge/Linux-Kurulum-14B85F?style=for-the-badge&logo=linux&logoColor=white&labelColor=0F0F12)](#linux-kurulum)
&nbsp;
[![Kaynak kodu indir](https://img.shields.io/badge/Kaynak%20kod-ZIP-6B7385?style=for-the-badge&logo=github&logoColor=white&labelColor=0F0F12)](../../archive/refs/heads/main.zip)

[![Testler](https://github.com/EyyupBabat/OlayAni/actions/workflows/ci.yml/badge.svg?branch=main)](../../actions/workflows/ci.yml)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-1F2330)
![Dil](https://img.shields.io/badge/aray%C3%BCz-T%C3%BCrk%C3%A7e-1F2330)
![Lisans](https://img.shields.io/badge/lisans-MIT-1F2330)

**Kick yayınlarında chat'in patladığı anı yakalar, kesiti hazırlar, Short'a dönüştürmene yardım eder.**<br>
Son kararı her zaman sen verirsin. YouTube'a giden her şey **gizli** yüklenir; yayımlamayı sen yaparsın.
İstersen Videoluk anlar kendiliğinden düzenlenip 10-15 hashtag ile kanalına gizli yüklenir (Ayarlar > YouTube; varsayılan kapalı).

</div>

<p align="center">
  <img src="docs/ekran/tanitim.gif" alt="Olay Anı tanıtım: Ana Ekran, Olay Detay, Edit Konsolu, Yorum Stüdyosu, YouTube, Kick rehberi" width="92%">
</p>

---

## ✨ Ne yapar?

```mermaid
flowchart LR
    A["💬 Kick chat<br/>canlı dinlenir"] --> B{"⚡ Chat hızı<br/>normalin kaç katı?"}
    B -- "sıçrama" --> C["🎬 Kesit<br/>olaydan önce + sonra"]
    C --> D["🧠 Puan + neden<br/>ses, chat, transkript"]
    D --> E["✂️ Edit Konsolu<br/>9:16 Short"]
    E --> F["🔒 YouTube'a<br/>gizli yükleme"]
    B -- "normal" --> A
```

| | |
|---|---|
| **Yalnız chat dinler** | Sürekli video kaydı yok. Her yayın kendi normaline göre ölçülür; chat aniden hızlanınca o an "olay" olur. |
| **Kesit kendiliğinden** | Olaydan önceki ve sonraki pencere en yüksek kalitede alınır, ses analiziyle tepki anı bulunur. |
| **Neden olay?** | Her olaya 0-100 video değeri, kısa gerekçe ve kanca cümlesi. Yerel yapay zekâ (Whisper + Gemma), internete veri gitmez. |
| **Edit Konsolu** | Solda ham video, sağda Short'un canlı önizlemesi. Kamera kutusu, altyazı, kanca, animasyonlu chat yorumları, zaman çizelgesi. |
| **Chat raporu** | Penceredeki bütün mesajlar ve en çok yazılanlar, Kick görünümünde seçilebilir metinli PDF. |
| **YouTube** | Başlık, açıklama, 10-15 hashtag, kapak hazır; istersen Videoluk anlar kendiliğinden yüklenir, hep gizli. Kanal sayfası, izlenme ve abone kaynakları program içinde. |
| **Hafif ve akıcı** | Görünmeyen ekran çizilmez, ağır işler arka planda ve düşük öncelikte. Boşta işlemci ~%9; arayüz donarsa sebebi günlüğe yazılır. |

## 🖼️ Ekranlar

<table>
  <tr>
    <td width="50%"><img src="docs/ekran/ana-koyu.png" alt="Ana Ekran, koyu tema"><br><sub><b>Ana Ekran</b>: canlı yayıncılar, chat hızı, bugünkü olaylar</sub></td>
    <td width="50%"><img src="docs/ekran/olay-detay.png" alt="Olay Detay"><br><sub><b>Olay Detay</b>: kesit, chat, "Neden olay?" kartı</sub></td>
  </tr>
  <tr>
    <td><img src="docs/ekran/edit-konsolu.png" alt="Edit Konsolu"><br><sub><b>Edit Konsolu</b>: ham 16:9 + canlı 9:16 Short</sub></td>
    <td><img src="docs/ekran/yorum-studyosu.png" alt="Yorum Animasyon Stüdyosu"><br><sub><b>Yorum Stüdyosu</b>: yorumlar nereden, nasıl gelsin</sub></td>
  </tr>
  <tr>
    <td><img src="docs/ekran/youtube-kanal.png" alt="YouTube kanal sayfası"><br><sub><b>YouTube</b>: videolar, Shorts, gizlilik, izlenme</sub></td>
    <td><img src="docs/ekran/kick-rehberi.png" alt="İlk açılış Kick rehberi"><br><sub><b>İlk açılış</b>: 10 adımda Kick bağlantısı</sub></td>
  </tr>
</table>

<details>
<summary><b>Aydınlık tema ve tema geçişi</b></summary>
<br>
<img src="docs/ekran/tema-gecis.gif" alt="Koyu ve aydınlık tema arasında yanan kâğıt dalgası geçişi" width="100%">
<br><br>
<img src="docs/ekran/ana-acik.png" alt="Ana Ekran, aydınlık tema">
<br><sub>Koyu / Aydınlık / Sistem: sol menüdeki anahtarla, Edit Konsolu dahil her yerde. Tema değişirken sol alttan sağ üste,
kenarı akkor gibi parlayan "yanan kâğıt" dalgası geçer (Ayarlar → Görünüm'den kapatılabilir).</sub>
</details>

---

## ⬇️ İndir

| Ne istiyorsun | İndir | Ne yapar |
|---|---|---|
| **Windows kurulum** | [**OlayAni-Kurulum-Windows.exe**](../../releases/latest/download/OlayAni-Kurulum-Windows.exe) | Çift tıkla, "İleri" de. Program, araçlar ve yapay zekâ modelleri dahil **her şeyi** kurar. |
| **Linux kurulum** | [kur.sh](../../releases/latest/download/kur.sh) + [Sürümler sayfasından](../../releases/latest) `olayani-linux-<sürüm>.tar.gz` | İkisini aynı klasöre koy, `bash kur.sh`. Her şeyi kurar ve programı açar. |
| **Kaynak kod** | [**Kaynak kod (zip)**](../../archive/refs/heads/main.zip) | Yalnız kod; araçları ve modelleri sen kurarsın (geliştiriciler için). |

> **Programı kullanmak için kurulumu indir.** Kaynak kod yalnız kodu incelemek ya da geliştirmek içindir.

### 🪟 Windows kurulum

1. [OlayAni-Kurulum-Windows.exe](../../releases/latest/download/OlayAni-Kurulum-Windows.exe) dosyasını indir ve çalıştır. Yönetici izni gerekmez.
2. Kurulum Türkçedir; **C diski yerine boş alanı en çok olan diski** kendisi seçer (ör. `D:\Programlar\OlayAni`),
   program ve yapay zekâ dosyaları birlikte oraya kurulur. İstersen klasörü değiştirebilirsin. Başlat menüsü ve masaüstü kısayolu oluşturur.
3. **"Yapay zekâ dosyalarını şimdi indir"** işaretli gelir (önerilir). Dosyalar kurulum penceresinin içinde **sırayla** iner ve tek tek doğrulanır;
   internet koparsa kendiliğinden yeniden dener, her şey bitmeden kurulum kapanmaz. İstersen "Sonra indir" diyebilirsin; program açılınca kaldığı yerden sürer.
4. Kaldırma: Windows Ayarlar → Uygulamalar. Ayarların, chat kayıtların ve modellerin **sormadan silinmez**.

<details>
<summary>Kurulum neler getirir?</summary>
<br>

- **Kurulumun içinde:** program (Python dahil), ffmpeg, yt-dlp, libmpv (video önizleme), cloudflared, PDF kütüphaneleri.
- **Kurulum sırasında iner (~5 GB):** Whisper large-v3-turbo (1,6 GB), Gemma 3 4B (2,5 GB + 0,85 GB), llama.cpp (0,04 GB; NVIDIA varsa CUDA sürümü ~0,25 GB),
  yalnız NVIDIA ekran kartı varsa CUDA kütüphaneleri (~1,3 GB).
- NVIDIA yoksa her şey yine çalışır, yalnız yapay zekâ işleri daha yavaş olur.
</details>

### 🐧 Linux kurulum

**Kolay yol:** [Sürümler sayfasından](../../releases/latest) `kur.sh` ve `olayani-linux-<sürüm>.tar.gz` dosyalarını aynı klasöre indir, o klasörde:

```bash
bash kur.sh
```

**Tek komut:**

```bash
curl -fsSL https://raw.githubusercontent.com/EyyupBabat/OlayAni/main/paket/linux/kur.sh | bash
```

- Arch, Ubuntu/Debian ve Fedora'da çalışır. Program, Python ortamı, ffmpeg, llama.cpp, yapay zekâ modelleri (~5 GB, ilerleme çubuğuyla,
  kaldığı yerden sürer), uygulama menüsü kaydı ve simgesi kurulur. Bitince program açılır.
- Her şey ev klasöründe, İndirilenler'in yanında açılan **`~/Programlar/OlayAni`** klasörüne kurulur (program, modeller, ayarlar, çıktılar).
  Eski bir kurulum (`~/.local/share/olayani`) varsa hiçbir şey kaybolmadan oraya taşınır. Yalnız birkaç sistem kütüphanesi (libmpv, pango, vulkan) eksikse `sudo` gerekir:
  betik **neden** gerektiğini yazar, ancak sen "e" dersen çalıştırır.
- Aynı komutu tekrar çalıştırmak programı **günceller**; verin ve inmiş modeller korunur.
- Seçenekler (`bash kur.sh <seçenek>`): `--modelsiz` (modelleri sonra indir), `--otomatik-baslat` (oturumla tepside başlat), `--sudo-sorma`, `--acma`.
- Kaldırma: `olayani-kaldir` (verini de silmek için `olayani-kaldir --veriyi-de-sil`).

<details>
<summary>🛠️ Kaynak koddan elle kurulum (geliştiriciler)</summary>
<br>

1. [Kaynak kodu zip olarak indirip](../../archive/refs/heads/main.zip) aç (ya da `git clone`). Python 3.14 ve `ffmpeg` gerekir (Linux'ta ayrıca `mpv` ve `pango`).
2. Klasörde:
   ```bash
   python -m venv .venv
   .venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
   .venv/bin/python modelleri_kur.py                # yapay zekâ modelleri (~5 GB), isteğe bağlı
   .venv/bin/python uygulama.py
   ```
3. NVIDIA kartta Whisper hızlansın istersen (Linux): `.venv/bin/pip install -r requirements-cuda.txt`.
4. Menüye eklemek için `python kur.py` (kısayol + simge; kaldırmak için `python kaldir.py`).
5. Testler: `python tests/calistir.py hepsi` (her test dosyası ayrı süreçte; ağ gerekmez).
</details>

### ⏪ Eski sürüme dönmek

Her sürüm [Sürümler sayfasında](../../releases) ayrı durur, kendi kurulum dosyası ve kaynak koduyla. Yeni sürümde bir sorun çıkarsa
önceki sürümün kurulumunu indirip çalıştırman yeter; ayarların, chat kayıtların ve modellerin korunur.

---

## 🚀 İlk açılış

Program ilk açılışta **kurulum sihirbazını** açar: eksik araçları kendisi tamamlar, Kick geliştirici panelinde hangi düğmeye
basıp ne yapıştıracağını 10 adımda gösterir, sonunda bağlantıyı dener. Yayıncıları Ayarlar → Yayıncılar'dan eklersin
(başlangıçta liste boştur). Yazılı kılavuz: [docs/KULLANIM.md](docs/KULLANIM.md).

<details>
<summary>🩺 Sorun giderme</summary>
<br>

- **Açılmıyor:** `olayani --duman` (Windows: `OlayAni.exe --duman`) tanı çıktısı verir; `--surum` sürümü gösterir.
- **Modeller inmemiş:** Linux'ta kurulum komutunu tekrar çalıştır; Windows'ta kurulumu yeniden çalıştır ya da programın sihirbazından sürdür.
- **PDF / yorum görseli yok (Linux):** pango kurulu mu? Kurulum çıktısındaki komutu çalıştır.
- **Canlı önizleme yok:** libmpv (Linux) / `araclar\libmpv-2.dll` (Windows) gerekir.
- **Chat gelmiyor:** webhook adresi Kick panelindekiyle aynı mı, tünel açık mı bak (Ana Ekran'daki durum çipleri).
- **Ara sıra takılıyor:** `logs/takilma.log` arayüzün 0,3 sn'den uzun donduğu anları ve sebebini yazar; sorun bildirirken bu dosyayı ekle.
- **Günlükler:** Linux `~/Programlar/OlayAni/veri/logs`, Windows `<kurulum klasörü>\veri\logs` (ör. `D:\Programlar\OlayAni\veri\logs`).
</details>

## 🔐 Gizlilik ve uyarı

- Chat kayıtları ve çıktılar yalnız senin bilgisayarında kalır. Anahtarlar `.env` ya da işletim sisteminin anahtar deposundadır, depoya girmez.
- Video kesitleri yayından teknik araçlarla (yt-dlp/streamlink) alınır; bu Kick'in kullanım şartlarını etkileyebilir. Sorumluluk kullanıcıdadır.
  Araç kibar kullanım sınırlarıyla çalışır.
- Kesit yayıncıya aittir; yayımlamadan önce izin ve telif durumunu sen değerlendirirsin.

<div align="center">
<br>
<sub>Geliştirenler: <a href="https://github.com/EyyupBabat"><b>Eyyüp Babat</b></a> ve <a href="https://github.com/cumakaya0000"><b>Cuma Kaya</b></a></sub>
<br>
<sub><a href="CHANGELOG.md">Değişiklikler</a> · Lisans: <a href="LICENSE">MIT</a> · Üçüncü taraf bileşenler: <a href="THIRD_PARTY_NOTICES.md">THIRD_PARTY_NOTICES.md</a></sub>
</div>
