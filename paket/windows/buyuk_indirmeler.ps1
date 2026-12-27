# Olay Ani - kurulum sirasinda buyuk dosyalari resmi kaynaklardan indirir (GitHub 2 GB dosya siniri nedeniyle setup.exe'ye girmez).
#   powershell -NoProfile -ExecutionPolicy Bypass -File buyuk_indirmeler.ps1 -Veri "%LOCALAPPDATA%\OlayAni" -Arac "<kurulum>\araclar" [-Gpu auto|nvidia|yok]
# Indirilenler (yaklasik): Whisper large-v3-turbo 1,6 GB + Gemma 3 4B Q4_K_M 2,5 GB + gorsel eki 0,85 GB + llama.cpp 0,04-0,25 GB
#   + (yalniz NVIDIA varsa) CUDA 12 kutuphaneleri cuBLAS/cuDNN ~1,3 GB.  Kaynaklar: Hugging Face, GitHub (ggml-org/llama.cpp), PyPI.
# Kaldigi yerden surer (curl.exe -C -), SHA256 dogrular, program ayni .tamam isaretlerini kullanir (olayani/analiz/modeller.py).
# -Ilerleme <dosya>: tek satir "asama|dosya_adi|inen_bayt|dosya_toplam|genel_inen|genel_toplam|durum" (durum: calisiyor / dogrulama / bitti / eksik (bazi dosyalar inmedi) / durdu). Verilmezse eski davranis.
# Hata olursa kurulumu BOZMAZ (cikis kodu hep 0): program yine acilir, Ayarlar / kurulum sihirbazi ayni indirmeyi yeniden dener.
param(
    [Parameter(Mandatory = $true)][string]$Veri,
    [Parameter(Mandatory = $true)][string]$Arac,
    [ValidateSet("auto", "nvidia", "yok")][string]$Gpu = "auto",
    [string]$LlamaSurum = "b12738",
    [switch]$SadecePlan,   # deneme icin: yalniz plani yazdir, indirme yapma
    [string]$Ilerleme = "",   # verilirse (kurulum sihirbazi): pencere gizli calisir, ilerleme bu dosyaya yazilir; "<dosya>.dur" olusursa guvenle durur
    [switch]$Deneme           # test icin: gercek indirme yok, -Ilerleme dosyasina sahte artan degerler yazar
)
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$HF = "https://huggingface.co"
$Modeller = Join-Path $Veri "data\modeller"
$basarisiz = New-Object System.Collections.Generic.List[string]

$Gizli = [bool]$Ilerleme
$Dur = if ($Ilerleme) { $Ilerleme + ".dur" } else { $null }
$script:Asama = ""; $script:Ad = ""; $script:Inen = 0; $script:Toplam = 0; $script:Biten = 0; $script:Plan = 1; $script:Gecerli = -1; $script:Oge = @()
function Yaz($m) { Write-Host $m }
function DurIstendi { return ($Dur -and (Test-Path -LiteralPath $Dur)) }
function IlerlemeYaz($durum = "calisiyor") {
    if (-not $Ilerleme) { return }
    $g = [Math]::Min([long]($script:Biten + $script:Inen), [long]$script:Plan)
    if ($durum -ne "bitti" -and $durum -ne "eksik") { $g = [Math]::Min([long]$g, [long]($script:Plan * 0.995)) }
    $satir = "{0}|{1}|{2}|{3}|{4}|{5}|{6}" -f $script:Asama, $script:Ad, [long]$script:Inen, [long]$script:Toplam, [long]$g, [long]$script:Plan, $durum
    # ek satirlar: her oge icin "O|durum|inen|toplam" (sirayla: Gemma, Whisper, llama.cpp, [CUDA])
    for ($i = 0; $i -lt $script:Oge.Count; $i++) {
        $o = $script:Oge[$i]; $ib = $o.B
        if ($i -eq $script:Gecerli) { $ib += $script:Inen }
        $satir += "`n" + ("O|{0}|{1}|{2}" -f $o.D, [long][Math]::Min([long]$ib, [long]$o.T), [long]$o.T)
    }
    try {
        $t = $Ilerleme + ".tmp"
        [IO.File]::WriteAllText($t, $satir, (New-Object Text.UTF8Encoding($false)))
        Move-Item -LiteralPath $t -Destination $Ilerleme -Force
    } catch {}
}
function OgeBasla($i) { $script:Gecerli = $i; $script:Oge[$i].D = "iniyor"; $script:Inen = 0; IlerlemeYaz }
function OgeBitir($i, $ok) {
    $o = $script:Oge[$i]; $o.D = $(if ($ok) { "tamam" } else { "hata" }); if ($ok) { $o.B = $o.T }
    $script:Inen = 0; IlerlemeYaz
}
function MB($b) { "{0:N0} MB" -f ($b / 1MB) }

function Isaret($hedef, $sha) {
    $j = '{"boyut": ' + (Get-Item -LiteralPath $hedef).Length + ', "sha256": ' + $(if ($sha) { '"' + $sha + '"' } else { 'null' }) + ', "zaman": ' + [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() + '}'
    [IO.File]::WriteAllText($hedef + ".tamam", $j, (New-Object Text.UTF8Encoding($false)))
}

function Tamam($hedef, $boyut) {
    # modeller.tamam_mi ile ayni mantik: .tamam var ve boyut tutuyor
    if (-not (Test-Path -LiteralPath ($hedef + ".tamam")) -or -not (Test-Path -LiteralPath $hedef)) { return $false }
    $n = (Get-Item -LiteralPath $hedef).Length
    if ($boyut -and $n -ne $boyut) { return $false }
    return $true
}

# url -> hedef, kaldigi yerden. Basari: $true
function Indir($url, $hedef, $boyut = 0, $sha = $null, $ad = $null) {
    if (-not $ad) { $ad = Split-Path $hedef -Leaf }
    $script:Ad = $ad; $script:Toplam = $boyut; $script:Inen = 0
    if (Tamam $hedef $boyut) { Yaz "  [var] $ad"; $script:Biten += $boyut; if ($script:Gecerli -ge 0) { $script:Oge[$script:Gecerli].B += $boyut }; $script:Inen = 0; IlerlemeYaz; return $true }
    New-Item -ItemType Directory -Force -Path (Split-Path $hedef) | Out-Null
    $part = $hedef + ".part"
    $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
    if (-not $curl) { Yaz "  curl.exe bulunamadi; $ad programin ilk acilisinda indirilecek."; return $false }
    Yaz "  Indiriliyor: $ad $(if ($boyut) { '(' + (MB $boyut) + ')' })"
    for ($i = 1; $i -le 20; $i++) {
        if ($boyut -and (Test-Path -LiteralPath $part) -and (Get-Item -LiteralPath $part).Length -eq $boyut) { break }
        if ($Ilerleme) {
            # gizli mod: curl ayri surecte, .part boyutu 400 ms'de ilerleme dosyasina yazilir
            $cp = Start-Process -FilePath $curl.Source -ArgumentList @("-L", "-C", "-", "--fail", "-sS", "--retry", "5", "--retry-delay", "5", "--connect-timeout", "30", "-o", ('"' + $part + '"'), ('"' + $url + '"')) -WindowStyle Hidden -PassThru
            $null = $cp.Handle
            while (-not $cp.HasExited) {
                if (Test-Path -LiteralPath $part) { $script:Inen = (Get-Item -LiteralPath $part).Length }
                IlerlemeYaz
                if (DurIstendi) { try { $cp.Kill() } catch {}; return $false }
                Start-Sleep -Milliseconds 400
            }
            $cp.WaitForExit(); $kod = $cp.ExitCode
        } else {
            & $curl.Source -L -C - --fail --retry 5 --retry-delay 5 --connect-timeout 30 -o $part $url
            $kod = $LASTEXITCODE
        }
        if (DurIstendi) { return $false }
        if ($kod -eq 0) { break }
        if ($kod -eq 33 -and (Test-Path -LiteralPath $part)) { break }    # 33/416: dosya zaten tam olabilir; asagida boyut+SHA ile dogrulanir
        $bek = [Math]::Min(10 * $i, 60)
        Yaz "  baglanti kesildi (curl $kod); $bek sn sonra kaldigi yerden devam ($i/20)..."
        for ($k = 0; $k -lt $bek; $k++) { if (DurIstendi) { return $false }; IlerlemeYaz "yeniden"; Start-Sleep -Seconds 1 }
    }
    if (-not (Test-Path -LiteralPath $part)) { return $false }
    $n = (Get-Item -LiteralPath $part).Length
    if ($boyut -and $n -ne $boyut) { Yaz "  $ad tamamlanamadi ($(MB $n) / $(MB $boyut)); sonra kaldigi yerden surer."; return $false }
    if ($sha) {
        Yaz "  Dogrulaniyor: $ad"; $script:Inen = $n; IlerlemeYaz "dogrulama"
        $h = (Get-FileHash -LiteralPath $part -Algorithm SHA256).Hash.ToLower()
        if ($h -ne $sha.ToLower()) { Remove-Item -LiteralPath $part -Force; Yaz "  $ad bozuk indi (SHA256 uyusmuyor); silindi, yeniden denenecek."; return $false }
    }
    Move-Item -LiteralPath $part -Destination $hedef -Force
    Isaret $hedef $sha
    $script:Biten += $(if ($boyut) { $boyut } else { $n }); if ($script:Gecerli -ge 0) { $script:Oge[$script:Gecerli].B += $(if ($boyut) { $boyut } else { $n }) }; $script:Inen = 0; IlerlemeYaz
    return $true
}

function ZipAc($zip, $hedef, $filtre = $null) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $z = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        $kok = [IO.Path]::GetFullPath($hedef)
        foreach ($e in $z.Entries) {
            if ($e.FullName.EndsWith("/") -or ($filtre -and $e.FullName -notmatch $filtre)) { continue }
            $yol = [IO.Path]::GetFullPath((Join-Path $hedef $e.FullName))
            if (-not $yol.StartsWith($kok, [StringComparison]::OrdinalIgnoreCase)) { throw "zip guvenli degil: $($e.FullName)" }
            New-Item -ItemType Directory -Force -Path (Split-Path $yol) | Out-Null
            [IO.Compression.ZipFileExtensions]::ExtractToFile($e, $yol, $true)
        }
    } finally { $z.Dispose() }
}

function NvidiaVarMi {
    if ($Gpu -eq "nvidia") { return $true }
    if ($Gpu -eq "yok") { return $false }
    if (Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue) { return $true }
    try { return [bool](Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match "NVIDIA" }) } catch { return $false }
}

Yaz ""
Yaz "=== Olay Ani: yapay zeka dosyalari indiriliyor (resmi kaynaklardan) ==="
Yaz "Internete gore uzun surebilir. Pencereyi kapatirsan sorun olmaz: program acilinca kaldigi yerden surer."
$nv = NvidiaVarMi
Yaz ("Ekran karti: " + $(if ($nv) { "NVIDIA bulundu -> CUDA surumleri kurulacak" } else { "NVIDIA yok -> Vulkan/islemci surumu kurulacak (Whisper islemcide calisir)" }))
Yaz "Hedef: $Modeller"
if ($SadecePlan) { Yaz "(deneme: indirme yapilmadi)"; exit 0 }
$script:Plan = 1617884929 + 2489758112 + 851251104 + 40000000 + $(if ($nv) { 1300000000 } else { 0 })
$script:Oge = @(@{ D = "bekliyor"; B = 0; T = (2489758112 + 851251104) }, @{ D = "bekliyor"; B = 0; T = 1617884929 }, @{ D = "bekliyor"; B = 0; T = 40000000 })
if ($nv) { $script:Oge += @{ D = "bekliyor"; B = 0; T = 1300000000 } }
if (DurIstendi) { Remove-Item -LiteralPath $Dur -Force -ErrorAction SilentlyContinue }   # onceki denemeden kalmis dur isareti

if ($Deneme) {
    # sahte indirme: yalniz sihirbaz sayfasini gostermek icin; hicbir sey indirilmez/yazilmaz
    $script:Oge = @(@{ D = "bekliyor"; B = 0; T = 3341009216 }, @{ D = "bekliyor"; B = 0; T = 1617884929 }, @{ D = "bekliyor"; B = 0; T = 40000000 })
    $script:Plan = 0; foreach ($o in $script:Oge) { $script:Plan += $o.T }
    $adlar = @("google_gemma-3-4b-it-Q4_K_M.gguf", "model.bin", "llama-vulkan.zip")
    for ($i = 0; $i -lt 3; $i++) {
        $script:Asama = "x"; $script:Ad = $adlar[$i]; $script:Toplam = $script:Oge[$i].T; OgeBasla $i
        while ($script:Inen -lt $script:Oge[$i].T) {
            if (DurIstendi) { IlerlemeYaz "durdu"; exit 0 }
            $script:Inen = [Math]::Min([long]$script:Oge[$i].T, [long]($script:Inen + [long]($script:Oge[$i].T / 40))); IlerlemeYaz; Start-Sleep -Milliseconds 350
        }
        $script:Biten += $script:Oge[$i].T; OgeBitir $i $true
    }
    IlerlemeYaz "bitti"; exit 0
}

if (DurIstendi) { IlerlemeYaz "durdu"; exit 0 }
$n0 = $basarisiz.Count; OgeBasla 0
# 3) Ozet modeli (Gemma 3 4B Q4_K_M) + gorsel eki
Yaz "- Ozet modeli (Gemma 3 4B, Q4_K_M)"; $script:Asama = "Ozet modeli"
if (-not (Indir "$HF/bartowski/google_gemma-3-4b-it-GGUF/resolve/main/google_gemma-3-4b-it-Q4_K_M.gguf" (Join-Path $Modeller "gemma-3-4b-it\google_gemma-3-4b-it-Q4_K_M.gguf") 2489758112 "4996030242583a40aa151ff93f49ed787ac8c25e4120c3ae4588b2e2a7d1ae94")) { $basarisiz.Add("gemma") }
if (-not (Indir "$HF/ggml-org/gemma-3-4b-it-GGUF/resolve/main/mmproj-model-f16.gguf" (Join-Path $Modeller "gemma-3-4b-it\mmproj-model-f16.gguf") 851251104 "8c0fb064b019a6972856aaae2c7e4792858af3ca4561be2dbf649123ba6c40cb")) { $basarisiz.Add("gemma-gorsel") }
OgeBitir 0 ($basarisiz.Count -eq $n0)

if (DurIstendi) { IlerlemeYaz "durdu"; exit 0 }
$n0 = $basarisiz.Count; OgeBasla 1
# 2) Konusma cozme (faster-whisper large-v3-turbo, CTranslate2)
Yaz "- Konusma cozme modeli (Whisper large-v3-turbo)"; $script:Asama = "Konusma cozme modeli"
$w = "$HF/deepdml/faster-whisper-large-v3-turbo-ct2/resolve/main"
foreach ($f in @(
        @("config.json", 0, $null), @("preprocessor_config.json", 0, $null), @("tokenizer.json", 0, $null), @("vocabulary.json", 0, $null),
        @("model.bin", 1617884929, "e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da"))) {
    if (-not (Indir "$w/$($f[0])" (Join-Path $Modeller "whisper-large-v3-turbo\$($f[0])") $f[1] $f[2])) { $basarisiz.Add("whisper/$($f[0])") }
}
OgeBitir 1 ($basarisiz.Count -eq $n0)

if (DurIstendi) { IlerlemeYaz "durdu"; exit 0 }
$n0 = $basarisiz.Count; OgeBasla 2
# 1) llama.cpp (llama-server)
$lb = Join-Path $Modeller "llama.cpp\bin"
$llamaTamam = Test-Path -LiteralPath (Join-Path $lb "llama-server.exe")
if (-not $llamaTamam) { $llamaTamam = [bool](Get-ChildItem -Path $lb -Recurse -Filter llama-server.exe -ErrorAction SilentlyContinue | Select-Object -First 1) }
if ($llamaTamam) { Yaz "  [var] llama.cpp" }
else {
    Yaz "- llama.cpp ($LlamaSurum)"; $script:Asama = "Yapay zeka calistirici (llama.cpp)"
    $tmp = Join-Path $Modeller "llama.cpp"; New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    $cudaTamam = $false
    if ($nv) {
        try {
            $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/$LlamaSurum" -Headers @{ "User-Agent" = "olayani-kurulum" } -TimeoutSec 30
            $a = $rel.assets | Where-Object { $_.name -match '^llama-.*-bin-win-cuda-12[0-9.]*-x64\.zip$' } | Sort-Object name | Select-Object -Last 1
            $c = $rel.assets | Where-Object { $_.name -match '^cudart-llama-bin-win-cuda-12[0-9.]*-x64\.zip$' } | Sort-Object name | Select-Object -Last 1
            if ($a) {
                $za = Join-Path $tmp $a.name
                $ok = Indir $a.browser_download_url $za $a.size $null
                $okc = $true
                if ($c) { $zc = Join-Path $tmp $c.name; $okc = Indir $c.browser_download_url $zc $c.size $null }
                if ($ok -and $okc) {
                    ZipAc $za $lb; if ($c) { ZipAc $zc $lb }
                    $cudaTamam = [bool](Get-ChildItem -Path $lb -Recurse -Filter llama-server.exe -ErrorAction SilentlyContinue | Select-Object -First 1)
                }
            }
        } catch { Yaz "  CUDA surumu alinamadi ($($_.Exception.Message)); Vulkan surumu denenecek." }
    }
    if (-not $cudaTamam) {
        $ad = "llama-$LlamaSurum-vulkan.zip"      # program ayni dosyayi bekler (modeller.py): ikinci kez inmesin
        $za = Join-Path $tmp $ad
        $u = "https://github.com/ggml-org/llama.cpp/releases/download/$LlamaSurum/llama-$LlamaSurum-bin-win-vulkan-x64.zip"
        if (Indir $u $za 39109411 "63db8a875d2e15114255061e4d758a27d706ef8c1449f9780d9f52495cd52405") {
            try { ZipAc $za $lb } catch { Yaz "  llama.cpp acilamadi: $($_.Exception.Message)"; $basarisiz.Add("llama.cpp") }
        } else { $basarisiz.Add("llama.cpp") }
    }
}
OgeBitir 2 ($basarisiz.Count -eq $n0)

if (DurIstendi) { IlerlemeYaz "durdu"; exit 0 }
# 4) CUDA 12 kutuphaneleri (yalniz NVIDIA): faster-whisper GPU icin cuBLAS + cuDNN, PyPI'daki resmi NVIDIA tekerleklerinden
if ($nv) {
    OgeBasla 3; $n0 = $basarisiz.Count
    $cuda = Join-Path $Arac "cuda"
    if ((Test-Path (Join-Path $cuda "cublas64_12.dll")) -and (Get-ChildItem -Path $cuda -Filter "cudnn*64_9.dll" -ErrorAction SilentlyContinue)) { Yaz "  [var] CUDA kutuphaneleri" }
    else {
        Yaz "- CUDA kutuphaneleri (NVIDIA cuBLAS + cuDNN)"; $script:Asama = "NVIDIA CUDA kutuphaneleri"
        foreach ($p in "nvidia-cublas-cu12", "nvidia-cudnn-cu12") {
            try {
                $j = Invoke-RestMethod -Uri "https://pypi.org/pypi/$p/json" -TimeoutSec 30
                $d = $j.urls | Where-Object { $_.packagetype -eq "bdist_wheel" -and $_.filename -match "win_amd64" } | Select-Object -First 1
                if (-not $d) { throw "Windows tekerlegi yok" }
                $whl = Join-Path $Modeller "tekerlekler\$($d.filename)"
                if (Indir $d.url $whl $d.size $d.digests.sha256) {
                    ZipAc $whl $cuda '(^|/)bin/[^/]+\.dll$'
                    # tekerlek icindeki nvidia/<paket>/bin/ yolunu duzle: DLL'ler dogrudan araclar\cuda altina
                    Get-ChildItem -Path $cuda -Recurse -Filter *.dll | Where-Object { $_.DirectoryName -ne (Resolve-Path $cuda).Path } | ForEach-Object { Move-Item -LiteralPath $_.FullName -Destination $cuda -Force }
                    Remove-Item -LiteralPath $whl, ($whl + ".tamam") -Force -ErrorAction SilentlyContinue
                } else { $basarisiz.Add($p) }
            } catch { Yaz "  $p indirilemedi: $($_.Exception.Message)"; $basarisiz.Add($p) }
        }
        Get-ChildItem -Path $cuda -Directory -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    }
    OgeBitir 3 ($basarisiz.Count -eq $n0)
}

Yaz ""
if (DurIstendi) { IlerlemeYaz "durdu"; exit 0 }
$script:Ad = ""; $script:Inen = 0; IlerlemeYaz $(if ($basarisiz.Count -eq 0) { "bitti" } else { "eksik" })
if ($basarisiz.Count -eq 0) { Yaz "=== Tamam: tum dosyalar hazir. ===" }
else {
    Yaz "=== Bazi dosyalar inmedi: $($basarisiz -join ', ') ==="
    Yaz "Sorun degil: kurulum biter, program acilir; Ayarlar'dan / kurulum sihirbazindan ayni indirme kaldigi yerden yeniden denenir."
}
if (-not $Ilerleme) { Start-Sleep -Seconds 3 }
exit 0
