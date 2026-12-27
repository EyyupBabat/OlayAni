; Olay Anı — Inno Setup 6.5+ betiği (Türkçe sihirbaz). Derleme:  iscc paket\windows\olayani.iss   (önce PyInstaller + araclari_indir.ps1)
; Sürüm: ortam değişkeni OLAYANI_SURUM (yoksa paket\SURUM dosyası ya da 0.0.0). Kurulum yönetici izni İSTEMEZ; varsayılan klasör C: dışındaki en boş sabit diskte <disk>:\Programlar\OlayAni (yoksa kullanıcı klasörü), veriler/modeller {app}\veri altında.
#define KokDizin AddBackslash(SourcePath) + "..\.."
#define Surum GetEnv("OLAYANI_SURUM")
#if Surum == ""
  #define Surum "0.0.0"
#endif

[Setup]
AppId={{6F1B0F0E-7A57-4B7E-9C3E-0C1AE0A0E1A1}
AppName=Olay Anı
AppVersion={#Surum}
AppVerName=Olay Anı {#Surum}
AppPublisher=Olay Anı katkıcıları
DefaultDirName={code:VarsayilanKlasor}
DisableDirPage=no
UsePreviousAppDir=yes
ExtraDiskSpaceRequired=6000000000
DefaultGroupName=Olay Anı
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir={#KokDizin}\dist\kurulum
OutputBaseFilename=OlayAni-Kurulum-Windows
SetupIconFile={#KokDizin}\paket\windows\olay-ani.ico
UninstallDisplayIcon={app}\OlayAni.exe
LicenseFile={#KokDizin}\LICENSE
Compression=lzma2/max
SolidCompression=yes
#ifdef Stil
WizardStyle={#Stil}
#else
; Windows'un koyu/aydınlık ayarına uyar (Inno Setup 6.5+); görseller gorsel_uret.py ile üretilir, her DPI için ayrı dosya
WizardStyle=modern dynamic
#endif
WizardImageFile=gorsel\buyuk_acik_202.png,gorsel\buyuk_acik_269.png,gorsel\buyuk_acik_336.png,gorsel\buyuk_acik_403.png,gorsel\buyuk_acik_430.png,gorsel\buyuk_acik_498.png,gorsel\buyuk_acik_551.png
WizardImageFileDynamicDark=gorsel\buyuk_koyu_202.png,gorsel\buyuk_koyu_269.png,gorsel\buyuk_koyu_336.png,gorsel\buyuk_koyu_403.png,gorsel\buyuk_koyu_430.png,gorsel\buyuk_koyu_498.png,gorsel\buyuk_koyu_551.png
WizardSmallImageFile=gorsel\kucuk_acik_58.png,gorsel\kucuk_acik_77.png,gorsel\kucuk_acik_97.png,gorsel\kucuk_acik_116.png,gorsel\kucuk_acik_124.png,gorsel\kucuk_acik_143.png,gorsel\kucuk_acik_159.png
WizardSmallImageFileDynamicDark=gorsel\kucuk_koyu_58.png,gorsel\kucuk_koyu_77.png,gorsel\kucuk_koyu_97.png,gorsel\kucuk_koyu_116.png,gorsel\kucuk_koyu_124.png,gorsel\kucuk_koyu_143.png,gorsel\kucuk_koyu_159.png
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "turkish"; MessagesFile: "Turkish.isl"

[Messages]
turkish.WelcomeLabel1=Olay Anı'na hoş geldin
turkish.WelcomeLabel2=Chat'in patladığı anı yakalayıp kesiti senin için hazırlayan program birkaç adımda kurulacak.%n%nKurulacaklar: program, gerekli araçlar (ffmpeg gibi) ve yapay zekâ dosyaları (yaklaşık 5 GB; internet hızına göre sürer, istersen sonraya bırakabilirsin).%n%nYönetici izni gerekmez. Program ve yapay zekâ dosyaları birlikte, seçtiğin klasöre kurulur (C diski yerine boş alanı en çok olan disk önerilir). Programı kaldırsan da verilerin sen istemedikçe silinmez.
turkish.FinishedHeadingLabel=Hazır, kurulum bitti
turkish.FinishedLabelNoIcons=Olay Anı bilgisayarına kuruldu.%n%nİlk açılışta Kick hesabını bağlamana adım adım yardım eden kurulum ekranı gelir.
turkish.FinishedLabel=Olay Anı bilgisayarına kuruldu. Başlat menüsünden ya da masaüstü kısayolundan açabilirsin.%n%nİlk açılışta Kick hesabını bağlamana adım adım yardım eden kurulum ekranı gelir.

[CustomMessages]
turkish.IndirSayfaBaslik=Yapay zekâ dosyaları
turkish.IndirSayfaAciklama=Konuşmayı yazıya çeviren ve olayları özetleyen modeller indiriliyor.
turkish.IndirHazirlik=Hazırlanıyor...
turkish.IndirOnay=İndirme sürüyor.%n%n"Evet" dersen kurulum şimdi biter; program ilk açıldığında indirme kaldığı yerden sürer.%n"Hayır" dersen indirme devam eder.%n%nSonraya bırakılsın mı?
turkish.IndirHataSor=Bazı dosyalar indirilemedi (internet bağlantısı kopmuş olabilir).%n%n"Evet" = tekrar dene (kaldığı yerden sürer)%n"Hayır" = sonra indir (program ilk açıldığında sürer)%n%nTekrar denensin mi?
turkish.IndirBekliyor=Bekliyor
turkish.IndirDogrulama=Doğrulanıyor
turkish.IndirTamamSatir=Tamam
turkish.IndirHata=İnmedi
turkish.IndirYeniden=Bağlantı koptu; birazdan kaldığı yerden yeniden denenecek...
turkish.IndirAd0=Yapay zekâ yorumcusu (Gemma)
turkish.IndirAd1=Konuşma tanıma modeli (Whisper)
turkish.IndirAd2=Yapay zekâ çalıştırıcısı (llama.cpp)
turkish.IndirAd3=Ekran kartı hızlandırma (CUDA)
turkish.DizinNotuDisk=Boş alanı en çok olan disk seçildi (%1, yaklaşık %2 GB boş). Program ve yapay zekâ dosyalarının hepsi bu klasörün içine kurulur; istersen yukarıdan değiştirebilirsin.
turkish.DizinNotuC=Bu bilgisayarda C: dışında yeterli boş yeri olan (en az 12 GB) bir disk bulunamadı; kullanıcı klasörüne kurulacak. İstersen yukarıdan başka bir klasör seçebilirsin.
turkish.IndirNot=İnternet kopsa bile sorun olmaz: indirmeler sırayla, tek tek ve kaldığı yerden sürer. İstersen "Sonra indir"e basıp devam edebilirsin; program açılınca aynı indirme kaldığı yerden sürer.
turkish.IndirSonra=Sonra indir
turkish.IndirDogrulaniyor=Dosya doğrulanıyor
turkish.IndirSimdi=Şu an
turkish.IndirToplam=Toplam
turkish.IndirTamam=Yapay zekâ dosyaları hazır.
turkish.IndirEksik=Bazı yapay zekâ dosyaları inemedi. Sorun değil: program ilk açıldığında kaldığı yerden sürer.
turkish.IndirErtelendi=Yapay zekâ dosyalarının indirmesi sonraya bırakıldı: program ilk açıldığında kaldığı yerden sürer.

[Tasks]
Name: "masaustu"; Description: "Masaüstüne kısayol oluştur"; GroupDescription: "Ek görevler:"
Name: "baslangic"; Description: "Windows açılışında tepside başlat"; GroupDescription: "Ek görevler:"; Flags: unchecked
Name: "modeller"; Description: "Yapay zekâ dosyalarını şimdi indir (~5 GB; NVIDIA ekran kartı varsa ~1,3 GB CUDA kütüphanesi de). Resmi kaynaklardan indirilir, ilerlemesi kurulum penceresinde görünür; kopsa ya da sonraya bıraksan da program açılınca kaldığı yerden sürer"; GroupDescription: "Büyük indirme (önerilir):"

[Dirs]
Name: "{code:VeriKlasoru}"

[UninstallDelete]
; kurulum sırasında indirilen CUDA kütüphaneleri (kullanıcı verisi değil, kurulumun parçası)
Type: filesandordirs; Name: "{app}\araclar\cuda"

[Files]
Source: "{#KokDizin}\dist\OlayAni\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "{#KokDizin}\paket\windows\araclar\*"; DestDir: "{app}\araclar"; Flags: recursesubdirs createallsubdirs ignoreversion skipifsourcedoesntexist
Source: "{#KokDizin}\paket\windows\buyuk_indirmeler.ps1"; DestDir: "{app}\kurulum"; Flags: ignoreversion
Source: "{#KokDizin}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#KokDizin}\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#KokDizin}\README.md"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{autoprograms}\Olay Anı"; Filename: "{app}\OlayAni.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Olay Anı"; Filename: "{app}\OlayAni.exe"; WorkingDir: "{app}"; Tasks: masaustu
Name: "{userstartup}\Olay Anı"; Filename: "{app}\OlayAni.exe"; Parameters: "--tepside"; Tasks: baslangic

[Run]
Filename: "{app}\OlayAni.exe"; Description: "Olay Anı'nı şimdi başlat"; Flags: nowait postinstall skipifsilent

[Code]
const
  EnAzBosMB = 12288;   // C: dışı disk için en az boş alan (12 GB)
  OgeSayisi = 4;       // Gemma, Whisper, llama.cpp, CUDA

var
  SecilenDiskKok: String;   // '' = C: dışı uygun disk yok
  SecilenDiskBosMB: Cardinal;
  IndirSayfa: TWizardPage;
  OgeAd, OgeDurum: array[0..3] of TNewStaticText;
  IndirDosya, IndirToplamEtiket, IndirNotEtiket: TNewStaticText;
  IndirCubuk: TNewProgressBar;
  DizinNotu: TNewStaticText;
  IndirSonraDugme: TNewButton;
  BitisNotu: TNewStaticText;
  IndirIptal, IndirSoruyor: Boolean;
  IndirSonuc: String;   // '' = sürüyor/hiç denenmedi, 'tamam', 'ertelendi'
  IndirZamanlayici: Longword;
  IndirOnceki: String;
  IndirBos: Integer;
#ifdef DenemeIptalTik
  DenemeSayac: Integer;
#endif

function GetDriveTypeW(lpRootPathName: String): Cardinal;
  external 'GetDriveTypeW@kernel32.dll stdcall';
function SetTimer(hWnd, nIDEvent, uElapse, lpTimerFunc: Longword): Longword;
  external 'SetTimer@user32.dll stdcall';
function KillTimer(hWnd, nIDEvent: Longword): Bool;
  external 'KillTimer@user32.dll stdcall';

// ---------------------------------------------------------------- kurulum klasörü (C: dışı, en boş sabit disk)
function KlasorYazilabilir(klasor: String): Boolean;
var yarattik: Boolean; deneme: String;
begin
  yarattik := not DirExists(klasor);
  Result := DirExists(klasor) or ForceDirectories(klasor);
  if Result then
  begin
    deneme := AddBackslash(klasor) + '.yazma_denemesi';
    Result := SaveStringToFile(deneme, 'x', False);
    if Result then DeleteFile(deneme);
  end;
  if yarattik and DirExists(klasor) then RemoveDir(klasor);   // deneme için açtığımız boş klasörü geri al
end;

procedure DiskSec();
var c: Integer; kok, sistem: String; bos, toplam: Cardinal;
begin
  SecilenDiskKok := ''; SecilenDiskBosMB := 0;
  sistem := ExtractFileDrive(ExpandConstant('{sd}'));
  for c := Ord('D') to Ord('Z') do
  begin
    kok := Chr(c) + ':\';
    if CompareText(Copy(kok, 1, 2), sistem) <> 0 then
      if GetDriveTypeW(kok) = 3 then      // DRIVE_FIXED: USB/ağ/CD sürücüleri sayılmaz
        if GetSpaceOnDisk(kok, True, bos, toplam) then
          if (bos >= EnAzBosMB) and (bos > SecilenDiskBosMB) then
            if KlasorYazilabilir(kok + 'Programlar\OlayAni') then
            begin
              SecilenDiskKok := kok; SecilenDiskBosMB := bos;
            end;
  end;
end;

var DiskSecildi: Boolean;

function VarsayilanKlasor(Param: String): String;
begin
  if not DiskSecildi then begin DiskSec(); DiskSecildi := True; end;
  if SecilenDiskKok <> '' then
    Result := SecilenDiskKok + 'Programlar\OlayAni'
  else
    Result := ExpandConstant('{localappdata}\Programs\OlayAni');    // yönetici izni gerekmez
end;

// Veriler (modeller, ayarlar, çıktılar) programın yanında {app}\veri. Eski kurulum (%LOCALAPPDATA%\OlayAni) varsa ve yeni yer yoksa o kalır (veri kaybı olmasın).
function VeriKlasoru(Param: String): String;
var eski: String;
begin
  eski := ExpandConstant('{localappdata}\OlayAni');
  if DirExists(eski) and (not DirExists(ExpandConstant('{app}\veri'))) then
    Result := eski
  else
    Result := ExpandConstant('{app}\veri');
end;

function IlerlemeYolu(): String;
begin
  Result := AddBackslash(VeriKlasoru('')) + 'kurulum_ilerleme.txt';
end;

// ---------------------------------------------------------------- yardımcılar
function BoyutMetni(b: Int64): String;
begin
  if b >= 1073741824 then
    Result := Format('%.1f GB', [Extended(b) / 1073741824.0])
  else
    Result := Format('%d MB', [b div 1048576]);
end;

function Alan(const s: String; n: Integer): String;    // '|' ile ayrılmış n'inci alan (0'dan)
var i, k: Integer; t: String;
begin
  t := s;
  for i := 1 to n do
  begin
    k := Pos('|', t);
    if k = 0 then begin t := ''; Break; end;
    t := Copy(t, k + 1, Length(t));
  end;
  k := Pos('|', t);
  if k > 0 then Result := Copy(t, 1, k - 1) else Result := t;
end;

function Satir(const s: String; n: Integer): String;   // n'inci satır (0'dan)
var i, k: Integer; t: String;
begin
  t := s;
  for i := 1 to n do
  begin
    k := Pos(#10, t);
    if k = 0 then begin t := ''; Break; end;
    t := Copy(t, k + 1, Length(t));
  end;
  k := Pos(#10, t);
  if k > 0 then Result := Copy(t, 1, k - 1) else Result := t;
  Result := Trim(Result);
end;

// ---------------------------------------------------------------- indirme sayfası (kurulum penceresinin içinde)
procedure IndirSonraTikla(Sender: TObject); forward;

procedure IndirSayfaKur();
var i, y: Integer;
begin
  IndirSayfa := CreateCustomPage(wpInstalling, CustomMessage('IndirSayfaBaslik'), CustomMessage('IndirSayfaAciklama'));
  y := 2;
  for i := 0 to OgeSayisi - 1 do
  begin
    OgeAd[i] := TNewStaticText.Create(IndirSayfa);
    OgeAd[i].Parent := IndirSayfa.Surface;
    OgeAd[i].Left := 0; OgeAd[i].Top := ScaleY(y); OgeAd[i].Width := IndirSayfa.SurfaceWidth * 6 div 10;
    OgeAd[i].Caption := CustomMessage('IndirAd' + IntToStr(i));
    OgeDurum[i] := TNewStaticText.Create(IndirSayfa);
    OgeDurum[i].Parent := IndirSayfa.Surface;
    OgeDurum[i].Left := IndirSayfa.SurfaceWidth * 6 div 10; OgeDurum[i].Top := ScaleY(y); OgeDurum[i].Width := IndirSayfa.SurfaceWidth * 4 div 10;
    OgeDurum[i].Caption := CustomMessage('IndirBekliyor');
    y := y + 22;
  end;
  IndirCubuk := TNewProgressBar.Create(IndirSayfa);
  IndirCubuk.Parent := IndirSayfa.Surface;
  IndirCubuk.Left := 0; IndirCubuk.Top := ScaleY(y + 8); IndirCubuk.Width := IndirSayfa.SurfaceWidth; IndirCubuk.Height := ScaleY(16);
  IndirCubuk.Min := 0; IndirCubuk.Max := 1000;
  IndirToplamEtiket := TNewStaticText.Create(IndirSayfa);
  IndirToplamEtiket.Parent := IndirSayfa.Surface;
  IndirToplamEtiket.Left := 0; IndirToplamEtiket.Top := ScaleY(y + 30); IndirToplamEtiket.Width := IndirSayfa.SurfaceWidth;
  IndirToplamEtiket.Caption := CustomMessage('IndirHazirlik');
  IndirDosya := TNewStaticText.Create(IndirSayfa);
  IndirDosya.Parent := IndirSayfa.Surface;
  IndirDosya.Left := 0; IndirDosya.Top := ScaleY(y + 48); IndirDosya.Width := IndirSayfa.SurfaceWidth;
  IndirDosya.Caption := ' ';
  IndirNotEtiket := TNewStaticText.Create(IndirSayfa);
  IndirNotEtiket.Parent := IndirSayfa.Surface;
  IndirNotEtiket.AutoSize := False; IndirNotEtiket.WordWrap := True;
  IndirNotEtiket.Left := 0; IndirNotEtiket.Top := ScaleY(y + 76); IndirNotEtiket.Width := IndirSayfa.SurfaceWidth; IndirNotEtiket.Height := ScaleY(48);
  IndirNotEtiket.Caption := CustomMessage('IndirNot');
  IndirSonraDugme := TNewButton.Create(IndirSayfa);
  IndirSonraDugme.Parent := IndirSayfa.Surface;
  IndirSonraDugme.Width := ScaleX(120); IndirSonraDugme.Height := ScaleY(26);
  IndirSonraDugme.Left := IndirSayfa.SurfaceWidth - IndirSonraDugme.Width;
  IndirSonraDugme.Top := ScaleY(y + 126);
  IndirSonraDugme.Caption := CustomMessage('IndirSonra');
  IndirSonraDugme.OnClick := @IndirSonraTikla;
end;

procedure DizinNotuKur();
begin
  DizinNotu := TNewStaticText.Create(WizardForm);
  DizinNotu.Parent := WizardForm.SelectDirPage;
  DizinNotu.AutoSize := False; DizinNotu.WordWrap := True;
  DizinNotu.Left := WizardForm.DirEdit.Left;
  DizinNotu.Width := WizardForm.DirBrowseButton.Left + WizardForm.DirBrowseButton.Width - WizardForm.DirEdit.Left;
  DizinNotu.Top := WizardForm.DirEdit.Top + WizardForm.DirEdit.Height + ScaleY(14);
  DizinNotu.Height := ScaleY(48);
  if SecilenDiskKok <> '' then
    DizinNotu.Caption := FmtMessage(CustomMessage('DizinNotuDisk'), [Copy(SecilenDiskKok, 1, 2), IntToStr(SecilenDiskBosMB div 1024)])
  else
    DizinNotu.Caption := CustomMessage('DizinNotuC');
end;

procedure BitisNotuKur();
begin
  BitisNotu := TNewStaticText.Create(WizardForm);
  BitisNotu.Parent := WizardForm.FinishedPage;
  BitisNotu.AutoSize := False; BitisNotu.WordWrap := True;
  BitisNotu.Left := WizardForm.FinishedLabel.Left;
  BitisNotu.Width := WizardForm.FinishedLabel.Width;
  BitisNotu.Height := ScaleY(48);
  BitisNotu.Top := WizardForm.FinishedPage.ClientHeight - BitisNotu.Height - ScaleY(8);
  BitisNotu.Visible := False;
end;

procedure InitializeWizard();
begin
  IndirSayfaKur();
  DizinNotuKur();
  BitisNotuKur();
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if (IndirSayfa <> nil) and (PageID = IndirSayfa.ID) then
    Result := not WizardIsTaskSelected('modeller');
end;

procedure IndirSonraTikla(Sender: TObject);
begin
  // "Sonra indir": ONAY sor; Evet ise betiği durdur ve bitiş sayfasına geç (program ilk açıldığında indirme kaldığı yerden sürer).
  // Hiçbir şey kendiliğinden kapanmaz/iptal olmaz.
  if IndirSoruyor or (IndirSonuc <> '') then Exit;
  IndirSoruyor := True;
  if MsgBox(CustomMessage('IndirOnay'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then IndirIptal := True;
  IndirSoruyor := False;
end;

procedure IndirGuncelle(const ham: String);
var
  g, ok, durum, ad: String;
  inen, toplam, genel, plan, oi, ot: Int64;
  yuzde, i: Integer;
begin
  g := Satir(ham, 0);
  inen := StrToInt64Def(Alan(g, 2), 0);
  toplam := StrToInt64Def(Alan(g, 3), 0);
  genel := StrToInt64Def(Alan(g, 4), 0);
  plan := StrToInt64Def(Alan(g, 5), 1);
  durum := Alan(g, 6);
  ad := Alan(g, 1);
  if plan < 1 then plan := 1;
  yuzde := Integer((genel * 1000) div plan);
  IndirCubuk.Position := yuzde;
  IndirToplamEtiket.Caption := CustomMessage('IndirToplam') + ':  ' + BoyutMetni(genel) + ' / ' + BoyutMetni(plan) + '  (%' + IntToStr(yuzde div 10) + ')';
  if durum = 'yeniden' then IndirDosya.Caption := CustomMessage('IndirYeniden')
  else if ad <> '' then IndirDosya.Caption := ad
  else IndirDosya.Caption := ' ';
  for i := 0 to OgeSayisi - 1 do
  begin
    ok := Satir(ham, i + 1);
    OgeAd[i].Visible := ok <> '';
    OgeDurum[i].Visible := ok <> '';
    if ok = '' then Continue;
    oi := StrToInt64Def(Alan(ok, 2), 0);
    ot := StrToInt64Def(Alan(ok, 3), 1);
    if ot < 1 then ot := 1;
    if Alan(ok, 1) = 'tamam' then OgeDurum[i].Caption := CustomMessage('IndirTamamSatir')
    else if Alan(ok, 1) = 'hata' then OgeDurum[i].Caption := CustomMessage('IndirHata')
    else if Alan(ok, 1) = 'iniyor' then
    begin
      if durum = 'dogrulama' then OgeDurum[i].Caption := CustomMessage('IndirDogrulama') + '...'
      else OgeDurum[i].Caption := '%' + IntToStr(Integer((oi * 100) div ot)) + '  (' + BoyutMetni(oi) + ' / ' + BoyutMetni(ot) + ')';
    end
    else OgeDurum[i].Caption := CustomMessage('IndirBekliyor');
  end;
end;

procedure IndirBitir();
begin
  if IndirZamanlayici <> 0 then begin KillTimer(0, IndirZamanlayici); IndirZamanlayici := 0; end;
  WizardForm.NextButton.Enabled := True;
  if IndirSonuc = 'tamam' then IndirCubuk.Position := IndirCubuk.Max;
  WizardForm.NextButton.OnClick(WizardForm.NextButton);     // bitiş sayfasına YALNIZ her şey inince / kullanıcı bilerek "sonra" deyince geç
end;

procedure IndirSurecBaslat();    // betiği gizli pencerede başlat (kaldığı yerden sürer); başlatılamazsa False
var exe, args, yol: String; kod: Integer;
begin
  yol := IlerlemeYolu();
  DeleteFile(yol); DeleteFile(yol + '.dur'); DeleteFile(yol + '.tmp');
#ifdef DenemeCmd
  exe := ExpandConstant('{sys}\cmd.exe');
  args := '/c ""{#DenemeCmd}" "' + yol + '""';
#else
  exe := 'powershell.exe';
  args := '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + ExpandConstant('{app}\kurulum\buyuk_indirmeler.ps1') +
          '" -Veri "' + VeriKlasoru('') + '" -Arac "' + ExpandConstant('{app}\araclar') + '" -Ilerleme "' + yol + '"';
#endif
  IndirOnceki := ''; IndirBos := 0;
  if not Exec(exe, args, ExpandConstant('{app}'), SW_HIDE, ewNoWait, kod) then
  begin
    IndirBos := 100000;   // başlatılamadı: aşağıdaki "takıldı" yoluna düş (kullanıcıya sorulur)
  end;
end;

function TekrarDeneSorusu(): Boolean;    // True = tekrar dene
begin
  IndirSoruyor := True;
  Result := MsgBox(CustomMessage('IndirHataSor'), mbError, MB_YESNO) = IDYES;
  IndirSoruyor := False;
end;

procedure IndirTik(Arg1, Arg2, Arg3, Arg4: Longword);
var ham: AnsiString; metin, g, durum, yol: String;
begin
  if (IndirZamanlayici = 0) or IndirSoruyor then Exit;
#ifdef DenemeIptalTik
  // yalnız deneme derlemesi: kullanıcı "Sonra indir"e basmış gibi davran (wine'da fare/klavye girdisi güvenilmez)
  DenemeSayac := DenemeSayac + 1;
  if DenemeSayac = {#DenemeIptalTik} then begin IndirSonraTikla(nil); Exit; end;
#endif
  yol := IlerlemeYolu();
  if IndirIptal then
  begin
    SaveStringToFile(yol + '.dur', 'dur', False);   // betik curl'ü durdurup çıkar; .part dosyası kalır, program açılınca kaldığı yerden sürer
    IndirSonuc := 'ertelendi';
    IndirBitir();
    Exit;
  end;
  if LoadStringFromFile(yol, ham) then
  begin
    metin := String(ham);
    if metin <> IndirOnceki then
    begin
      IndirOnceki := metin; IndirBos := 0;
      IndirGuncelle(metin);
      g := Satir(metin, 0);
      durum := Alan(g, 6);
      if durum = 'bitti' then begin IndirSonuc := 'tamam'; IndirBitir(); Exit; end;
      if durum = 'durdu' then begin IndirSonuc := 'ertelendi'; IndirBitir(); Exit; end;
      if durum = 'eksik' then IndirBos := 100000;    // bazı dosyalar inmedi: aşağıda sor
    end;
  end;
  IndirBos := IndirBos + 1;
  if IndirBos > 1000 then     // ~5 dk hiç ilerleme yok ya da betik "eksik" bitirdi
  begin
    SaveStringToFile(yol + '.dur', 'dur', False);   // takılmış olabilecek betiği durdur
    if TekrarDeneSorusu() then
    begin
      Sleep(2500);
      IndirSurecBaslat();           // kaldığı yerden yeniden başlar
    end else begin
      IndirSonuc := 'ertelendi';
      IndirBitir();
    end;
  end;
end;

procedure IndirBaslat();
begin
  IndirIptal := False; IndirSoruyor := False; IndirSonuc := '';
  WizardForm.NextButton.Enabled := False;
  WizardForm.ActiveControl := IndirSonraDugme;     // İleri pasifken odak boşta kalmasın
  IndirSurecBaslat();
  IndirZamanlayici := SetTimer(0, 0, 300, CreateCallback(@IndirTik));
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (IndirSayfa <> nil) and (CurPageID = IndirSayfa.ID) then
    IndirBaslat()
  else if CurPageID = wpFinished then
  begin
    // yalnız kullanıcı bilerek "sonra indir" dediyse not göster; her şey indiyse hiçbir şey ekleme
    if IndirSonuc = 'ertelendi' then
    begin
      BitisNotu.Caption := CustomMessage('IndirErtelendi');
      BitisNotu.Visible := True;
    end;
  end;
end;

procedure DeinitializeSetup();
begin
  // pencere kapatılarak çıkıldıysa (Inno'nun kendi "çıkılsın mı?" onayından sonra) gizli indirme betiğini durdur; .part dosyaları kalır, program açılınca sürer
  if IndirZamanlayici <> 0 then
  begin
    KillTimer(0, IndirZamanlayici); IndirZamanlayici := 0;
    SaveStringToFile(IlerlemeYolu() + '.dur', 'dur', False);
  end;
end;

// ---------------------------------------------------------------- kurulum / kaldırma
procedure ProgramiKapat();
var kod: Integer;
begin
  // Çalışan Olay Anı (dinleyici, tünel, kesit...) varsa kibarca durdur; yoksa sessizce geç.
  if FileExists(ExpandConstant('{app}\OlayAni.exe')) then
    Exec(ExpandConstant('{app}\OlayAni.exe'), '--kapat', '', SW_HIDE, ewWaitUntilTerminated, kod);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  ProgramiKapat();
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  ProgramiKapat();
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and DirExists(VeriKlasoru('')) and (not UninstallSilent()) then
  begin
    if MsgBox('Olay Anı kaldırıldı.' + #13#10 + #13#10 +
              'Kullanıcı verilerin de silinsin mi?' + #13#10 +
              '(ayarlar, chat kayıtları, indirilen modeller, çıktılar)' + #13#10 + #13#10 +
              VeriKlasoru('') + #13#10 + #13#10 +
              'Hayır dersen verilerin korunur; yeniden kurarsan kaldığın yerden devam edersin.',
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(VeriKlasoru(''), True, True, True);
  end;
end;
