# Tiphys yerel pilot: baslat / durdur / sil. Windows PowerShell 5.1 ile çalışır.
# Kullanım: depo klasöründeki Tiphys-Baslat.cmd dosyasına çift tıklamak yeterli (bu dosyayı elle açmanız gerekmez).
#
# Ne yapar, ne yapmaz (ayrıntı: docs/ops/yerel-pilot.md):
# - Yalnızca BU bilgisayarda (127.0.0.1) çalışır. Dışarıdan erişilemez.
# - Bütün pilot verisi TEK klasörde durur: <depo>\pilot-veri (veritabanı, yüklenen dosyalar, gizli anahtarlar, kayıtlar).
# - Yalnızca kendi başlattığı işlemleri (PID + başlama zamanı kayıtlı) durdurur; ada ya da kapıya göre asla öldürmez.
# - "sil" yalnızca o klasörü siler; başka hiçbir yere dokunmaz.
param(
    [Parameter(Position = 0)][ValidateSet("baslat", "durdur", "sil")][string]$Islem = "baslat",
    [string]$VeriKlasoru = "",       # yalnızca testler için; depo klasörünün DOĞRUDAN altında ve "pilot-" ile başlamalı
    [switch]$TarayiciAcma,           # testler için
    [int]$ArkaUcKapisi = 8000,
    [int]$OnUcKapisi = 3000
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.Encoding]::UTF8
} catch { }

$Depo = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ArkaUc = Join-Path $Depo "backend"
$OnUc = Join-Path $Depo "frontend"
$Venv = Join-Path $Depo ".venv-pilot"
$IsaretDosyasi = ".tiphys-pilot-veri"
$IsaretMetni = "tiphys-yerel-pilot-veri-klasoru-v1"

if ($VeriKlasoru) { $Veri = [System.IO.Path]::GetFullPath($VeriKlasoru) } else { $Veri = Join-Path $Depo "pilot-veri" }
$Calisma = Join-Path $Veri "veri"          # arka ucun çalışma klasörü: aicfo_dev.db, langgraph_checkpoints.sqlite, agent_memory.db
$Yuklemeler = Join-Path $Calisma "uploads"
$Kayit = Join-Path $Veri "kayit"
$Gizli = Join-Path $Veri "gizli.env"
$PidDosyasi = Join-Path $Kayit "islemler.json"

function Yaz($m) { Write-Host $m }
function Baslik($m) { Write-Host ""; Write-Host ("== " + $m) -ForegroundColor Cyan }
function Hata($m) { Write-Host ""; Write-Host ("HATA: " + $m) -ForegroundColor Red }
function Bitir($kod) { exit $kod }

function Join-Args($liste) {
    # Windows PowerShell 5.1 Start-Process -ArgumentList birlestirirken tirnak EKLEMEZ: bosluklu ya da Turkce harfli bir yol
    # (C:\Users\Ali Veli\...) tek bir arguman olarak gitmez. Bosluk, tirnak ya da ASCII disi harf iceren her arguman tirnaklanir.
    $parcalar = @()
    foreach ($a in $liste) {
        $t = "" + $a
        if ($t -eq "" -or $t -match '[\s"&|<>^%()!]' -or $t -match '[^\x20-\x7E]') {
            $t = $t -replace '(\\*)"', '$1$1\"'
            $t = $t -replace '(\\+)$', '$1$1'
            $t = '"' + $t + '"'
        }
        $parcalar += $t
    }
    return ($parcalar -join " ")
}

# ---------------------------------------------------------------- yardımcılar

function Get-DosyaOzeti($yollar) {
    $parcalar = @()
    foreach ($y in $yollar) { if (Test-Path -LiteralPath $y) { $parcalar += (Get-FileHash -LiteralPath $y -Algorithm SHA256).Hash } }
    return ($parcalar -join "-")
}

function Test-Url($url, $sn) {
    try {
        $r = [System.Net.HttpWebRequest]::Create($url)
        $r.Proxy = $null
        $r.Timeout = $sn * 1000
        $r.AllowAutoRedirect = $false
        $yanit = $r.GetResponse()
        $kod = [int]$yanit.StatusCode
        $yanit.Close()
        return ($kod -ge 200 -and $kod -lt 500)
    } catch [System.Net.WebException] {
        if ($_.Exception.Response) { $kod = [int]$_.Exception.Response.StatusCode; return ($kod -ge 200 -and $kod -lt 500) }
        return $false
    } catch { return $false }
}

function Get-KullanilanKapilar {
    $set = @{}
    try { Get-NetTCPConnection -State Listen -ErrorAction Stop | ForEach-Object { $set[[int]$_.LocalPort] = $true } } catch {
        $out = netstat -ano -p tcp 2>$null
        foreach ($satir in $out) { if ($satir -match "LISTENING" -and $satir -match ":(\d+)\s") { $set[[int]$Matches[1]] = $true } }
    }
    return $set
}

function Get-BosKapi($tercih, $kullanilan, $adi) {
    for ($k = $tercih; $k -lt ($tercih + 40); $k++) {
        if (-not $kullanilan.ContainsKey($k)) {
            if ($k -ne $tercih) {
                Yaz "  $adi için $tercih numaralı kapı başka bir program tarafından kullanılıyor; bunun yerine $k kullanılacak."
            }
            return $k
        }
    }
    Hata "$adi için $tercih ile $($tercih + 39) arasında boş kapı bulunamadı. Bilgisayarı yeniden başlatıp tekrar deneyin."
    Bitir 1
}

function Get-EkranKokenleri($kapi) {
    # Oturumsuz korumalı sayfada ekran (next start) giriş sayfasına "localhost" adresiyle yönlendirir; API o kökeni de
    # kabul etmezse giriş yapılsa bile hiçbir ekran yüklenmez. İkisi de yalnızca bu bilgisayardır.
    return "http://127.0.0.1:$kapi,http://localhost:$kapi"
}

function Get-IslemAgaci($kokPid) {
    # Kök işlem ve torunları: (pid, başlama zamanı). Windows'ta sanal ortamın python.exe'si gerçek yorumlayıcıyı çocuk olarak başlatır.
    $hepsi = @{}
    foreach ($p in (Get-CimInstance Win32_Process)) { $hepsi[[int]$p.ProcessId] = $p }
    $sonuc = @()
    $kuyruk = New-Object System.Collections.Queue
    $kuyruk.Enqueue([int]$kokPid)
    $gorulen = @{}
    while ($kuyruk.Count -gt 0) {
        $kimlik = $kuyruk.Dequeue()
        if ($gorulen.ContainsKey($kimlik)) { continue }
        $gorulen[$kimlik] = $true
        if ($hepsi.ContainsKey($kimlik)) {
            $sonuc += @{ pid = $kimlik; basladi = $hepsi[$kimlik].CreationDate.ToUniversalTime().ToString("o"); ad = $hepsi[$kimlik].Name }
        }
        foreach ($p in $hepsi.Values) { if ([int]$p.ParentProcessId -eq $kimlik -and $p.CreationDate -ge $hepsi[$kimlik].CreationDate) { $kuyruk.Enqueue([int]$p.ProcessId) } }
    }
    return $sonuc
}

function Test-KayitliIslemCanli($kayit) {
    # Kayıtlı (pid, başlama zamanı) çifti hâlâ aynı işleme aitse. PID başka bir programa geçmişse $false.
    if (-not $kayit) { return $false }
    $cim = Get-CimInstance Win32_Process -Filter ("ProcessId=" + [int]$kayit.pid) -ErrorAction SilentlyContinue
    if (-not $cim) { return $false }
    return ($cim.CreationDate.ToUniversalTime().ToString("o") -eq $kayit.basladi)
}

function Clear-Ortam {
    # Alt islemler (arka uc, ekran) kullanicinin ortam degiskenlerini MIRAS ALMAZ: ayarli bir LLM/SMTP/Sentry/OTel anahtari,
    # DATABASE_URL, REDIS_URL, proxy vb. veri disari cikarmasin ya da baska bir veritabanina baglanmasin. Yalnizca Windows'un
    # calismak icin gerektirdigi degiskenler kalir. Etki: yalnizca bu betik sureci ve cocuklari (sistemi/kullaniciyi degistirmez).
    $kalsin = @("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "TEMP", "TMP", "USERPROFILE", "APPDATA",
        "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH", "USERNAME", "USERDOMAIN", "COMPUTERNAME", "OS", "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "PROCESSOR_LEVEL", "PROCESSOR_REVISION", "PROGRAMFILES",
        "PROGRAMFILES(X86)", "PROGRAMW6432", "PROGRAMDATA", "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432",
        "ALLUSERSPROFILE", "PUBLIC", "LOGONSERVER", "SESSIONNAME", "DRIVERDATA", "PSMODULEPATH")
    $silinen = @()
    foreach ($ad in @([System.Environment]::GetEnvironmentVariables("Process").Keys)) {
        if ($kalsin -notcontains ("" + $ad).ToUpperInvariant()) {
            [System.Environment]::SetEnvironmentVariable($ad, $null, "Process")
            $silinen += $ad
        }
    }
    return $silinen
}

function Save-Islemler($bilgi) {
    $bilgi | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $PidDosyasi -Encoding ASCII
}

function Start-Kayitli($grup, $exe, $argumanlar, $calismaYeri, $out, $err, $adres) {
    # Islemi baslatir ve HEMEN (saglikli olmasini beklemeden) kayda yazar: pencere kapanirsa da Durdur/Sil bu islemi bulur.
    $p = Start-Process -FilePath $exe -ArgumentList (Join-Args $argumanlar) -WorkingDirectory $calismaYeri -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err
    $bilgi = Read-Islemler
    $yeni = @{ adres = $adres; arkaAdres = ""; arkauc = @(); onuc = @(); basladi = (Get-Date).ToUniversalTime().ToString("o") }
    if ($bilgi) { foreach ($k in @("adres", "arkaAdres", "arkauc", "onuc", "basladi")) { if ($null -ne $bilgi.$k) { $yeni[$k] = $bilgi.$k } } }
    $yeni[$grup] = @(Get-IslemAgaci $p.Id)
    Save-Islemler $yeni
    return $p
}

function Update-Kayit($grup, $kokPid) {
    $bilgi = Read-Islemler
    if (-not $bilgi) { return @() }
    $yeni = @{ adres = $bilgi.adres; arkaAdres = $bilgi.arkaAdres; arkauc = @($bilgi.arkauc); onuc = @($bilgi.onuc); basladi = $bilgi.basladi }
    $agac = @(Get-IslemAgaci $kokPid)
    $yeni[$grup] = $agac
    Save-Islemler $yeni
    return $agac
}

function Read-Islemler {
    if (-not (Test-Path -LiteralPath $PidDosyasi)) { return $null }
    try { return (Get-Content -LiteralPath $PidDosyasi -Raw | ConvertFrom-Json) } catch { return $null }
}

function Test-HerhangiCanli($bilgi) {
    if (-not $bilgi) { return $false }
    foreach ($g in @($bilgi.arkauc, $bilgi.onuc)) { foreach ($k in @($g)) { if (Test-KayitliIslemCanli $k) { return $true } } }
    return $false
}

function Stop-KayitliIslemler($bilgi) {
    # Yalnızca kayıtlı (pid, başlama zamanı) çifti hâlâ eşleşiyorsa durdurur. Torunlar önce (büyük PID'den küçüğe).
    foreach ($grup in @($bilgi.arkauc, $bilgi.onuc)) {
        if (-not $grup) { continue }
        $kayitli = @($grup)
        # Kayit alindiktan sonra dogan torunlar (venv launcher'in gercek yorumlayicisi) kokten yeniden bulunur; kok pid+zaman eslesmeli.
        if ($kayitli.Count -gt 0 -and (Test-KayitliIslemCanli $kayitli[0])) {
            $bilinen = @{}
            foreach ($k in $kayitli) { $bilinen[[int]$k.pid] = $true }
            foreach ($k in @(Get-IslemAgaci ([int]$kayitli[0].pid))) { if (-not $bilinen.ContainsKey([int]$k.pid)) { $kayitli += $k } }
        }
        foreach ($k in ($kayitli | Sort-Object { [int]$_.pid } -Descending)) {
            if (Test-KayitliIslemCanli $k) { try { Stop-Process -Id ([int]$k.pid) -Force -ErrorAction Stop } catch { } }
        }
    }
    Start-Sleep -Milliseconds 800
    $kalan = 0
    foreach ($grup in @($bilgi.arkauc, $bilgi.onuc)) { foreach ($k in @($grup)) { if (Test-KayitliIslemCanli $k) { $kalan++ } } }
    return $kalan
}

function Get-SonSatirlar($satirlar, $n) {
    if (-not $satirlar) { return "" }
    $liste = @($satirlar)
    $bas = [Math]::Max(0, $liste.Count - $n)
    return (($liste[$bas..($liste.Count - 1)]) -join "`n")
}

# ---------------------------------------------------------------- durdur

function Invoke-Durdur {
    Baslik "Tiphys durduruluyor"
    $bilgi = Read-Islemler
    if (-not $bilgi) { Yaz "Bu bilgisayarda benim başlattığım çalışan bir Tiphys yok."; return }
    $kalan = Stop-KayitliIslemler $bilgi
    if ($kalan -gt 0) {
        Hata "$kalan işlem kapanmadı. Bilgisayarı yeniden başlatmak yeterlidir; verileriniz silinmez."
        Bitir 1
    }
    Remove-Item -LiteralPath $PidDosyasi -Force -ErrorAction SilentlyContinue
    Yaz "Tiphys durduruldu. Verileriniz yerinde duruyor. Tekrar açmak için Tiphys-Baslat dosyasına çift tıklayın."
}

# ---------------------------------------------------------------- sil

function Test-GuvenliSilmeHedefi($hedef) {
    # Döndürdüğü: $null (güvenli) ya da neden. Bu kontrol silmeden ÖNCE, onaydan SONRA ve silmeden hemen önce yeniden çalışır.
    $tam = [System.IO.Path]::GetFullPath($hedef).TrimEnd("\")
    $kok = [System.IO.Path]::GetPathRoot($tam).TrimEnd("\")
    $depoTam = $Depo.TrimEnd("\")
    if ($tam -eq $kok) { return "Hedef bir sürücü kökü." }
    if ($tam -eq $depoTam) { return "Hedef Tiphys klasörünün kendisi." }
    if ($depoTam.StartsWith($tam + "\")) { return "Hedef, Tiphys klasörünü içeren bir üst klasör." }
    $ust = [System.IO.Path]::GetDirectoryName($tam)
    if ($ust -ne $depoTam) { return "Hedef Tiphys klasörünün doğrudan altında değil (yalnızca $depoTam altındaki pilot klasörü silinebilir)." }
    $ad = [System.IO.Path]::GetFileName($tam)
    if (-not $ad.StartsWith("pilot-")) { return "Klasör adı 'pilot-' ile başlamıyor." }
    if (-not (Test-Path -LiteralPath $tam -PathType Container)) { return "Klasör yok." }
    $kendisi = Get-Item -LiteralPath $tam -Force
    if ($kendisi.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { return "Klasör bir bağlantı (junction/symlink)." }
    $isaret = Join-Path $tam $IsaretDosyasi
    if (-not (Test-Path -LiteralPath $isaret -PathType Leaf)) { return "Klasörde pilot işaret dosyası ($IsaretDosyasi) yok; bu Tiphys'in pilot klasörü değil." }
    if ((Get-Content -LiteralPath $isaret -Raw).Trim() -ne $IsaretMetni) { return "İşaret dosyasının içeriği beklenen değil." }
    foreach ($oge in (Get-ChildItem -LiteralPath $tam -Recurse -Force -ErrorAction SilentlyContinue)) {
        if ($oge.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { return "Klasörün içinde başka yere giden bir bağlantı var: $($oge.FullName)" }
    }
    return $null
}

function Invoke-Sil {
    Baslik "Bu bilgisayardaki bütün pilot verisini sil"
    if (-not (Test-Path -LiteralPath $Veri)) { Yaz "Silinecek pilot verisi yok: $Veri"; return }
    $neden = Test-GuvenliSilmeHedefi $Veri
    if ($neden) {
        Hata "Silme reddedildi, hiçbir şey silinmedi. Neden: $neden"
        Bitir 1
    }
    $bilgi = Read-Islemler
    $calisiyor = Test-HerhangiCanli $bilgi

    $dosyalarHepsi = @(Get-ChildItem -LiteralPath $Veri -Recurse -Force -File -ErrorAction SilentlyContinue)
    $toplam = ($dosyalarHepsi | Measure-Object -Property Length -Sum).Sum
    if (-not $toplam) { $toplam = 0 }
    Yaz ""
    Yaz "SİLİNECEK KLASÖR (yalnızca bu):"
    Yaz "  $Veri"
    Yaz ""
    Yaz "İçinde:"
    foreach ($o in (Get-ChildItem -LiteralPath $Veri -Force | Sort-Object Name)) {
        if ($o.PSIsContainer) {
            $dosyalar = @(Get-ChildItem -LiteralPath $o.FullName -Recurse -Force -File -ErrorAction SilentlyContinue)
            $mb = [Math]::Round((($dosyalar | Measure-Object -Property Length -Sum).Sum) / 1MB, 1)
            Yaz ("  {0,-30} klasör, {1} dosya, {2} MB" -f ($o.Name + "\"), $dosyalar.Count, $mb)
            if ($o.Name -eq "veri") {
                foreach ($alt in (Get-ChildItem -LiteralPath $o.FullName -Force | Sort-Object Name)) { Yaz ("      {0}" -f $alt.Name) }
            }
        } else {
            Yaz ("  {0,-30} {1} KB" -f $o.Name, [Math]::Round($o.Length / 1KB, 1))
        }
    }
    Yaz ""
    Yaz "Bunlar: kayıt olan şirket ve kullanıcılar, yüklediğiniz banka/alacak dosyaları, hesaplanmış bütün rakamlar,"
    Yaz "yapay zekâ/analiz hafızası, gizli anahtarlar ve kayıt dosyaları. TOPLAM: $($dosyalarHepsi.Count) dosya, $([Math]::Round($toplam / 1MB, 1)) MB."
    Yaz "GERİ ALINAMAZ. Çöp kutusuna gitmez."
    Yaz ""
    Yaz "SİLİNMEYECEK olanlar: kurulum (.venv-pilot, node_modules), Tiphys kodu, bankadan indirdiğiniz asıl dosyalar"
    Yaz "ve bu bilgisayarın başka hiçbir klasörü."
    if ($calisiyor) { Yaz ""; Yaz "Tiphys şu an çalışıyor; onay verirseniz önce durdurulacak." }
    Yaz ""
    $cevap = Read-Host "Silmek için büyük harflerle SIL yazıp Enter'a basın (vazgeçmek için yalnızca Enter)"
    if ($cevap -cne "SIL") { Yaz "Vazgeçtiniz. Hiçbir şey silinmedi."; return }

    if ($bilgi) {
        $kalan = Stop-KayitliIslemler $bilgi
        if ($kalan -gt 0) { Hata "Tiphys kapanmadı; dosyalar kullanımda. Hiçbir şey silinmedi. Bilgisayarı yeniden başlatıp tekrar deneyin."; Bitir 1 }
    }
    # Son kontrol: onay ile silme arasında hedef değişmiş olabilir.
    $neden = Test-GuvenliSilmeHedefi $Veri
    if ($neden) { Hata "Silme reddedildi (son kontrol), hiçbir şey silinmedi. Neden: $neden"; Bitir 1 }
    try {
        Remove-Item -LiteralPath $Veri -Recurse -Force -ErrorAction Stop
    } catch {
        Hata "Silinemedi: $($_.Exception.Message). Tiphys'i durdurup tekrar deneyin."
        Bitir 1
    }
    if (Test-Path -LiteralPath $Veri) {
        Hata "Silme doğrulanamadı: klasör hâlâ duruyor ($Veri). Kalan dosyaları elle silin."
        Bitir 1
    }
    Yaz ""
    Yaz "DOĞRULANDI: $Veri artık yok. Bu bilgisayarda pilot verisi kalmadı."
}

# ---------------------------------------------------------------- başlat

function Find-Python {
    $adaylar = @(@("py", "-3.12"), @("python"), @("python3"))
    foreach ($a in $adaylar) {
        $exe = $a[0]
        $arg = @()
        if ($a.Count -gt 1) { $arg = $a[1..($a.Count - 1)] }
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        try { $cikti = & $exe @arg -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null } catch { continue }
        $surum = ("" + $cikti).Trim()
        if ($surum -eq "3.12") {
            $yol = (& $exe @arg -c "import sys; print(sys.executable)" 2>$null)
            return @{ yol = ("" + $yol).Trim(); surum = $surum }
        }
    }
    return $null
}

function Find-Node {
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) { return $null }
    try { $s = ("" + (& node --version 2>$null)).Trim() } catch { return $null }
    if ($s -match "^v(\d+)\.") { return @{ yol = (Get-Command node).Source; surum = $s; ana = [int]$Matches[1] } }
    return $null
}

function New-Gizli($bayt) {
    $b = New-Object byte[] $bayt
    $rng = New-Object System.Security.Cryptography.RNGCryptoServiceProvider
    $rng.GetBytes($b)
    $rng.Dispose()
    return (($b | ForEach-Object { $_.ToString("x2") }) -join "")
}

function Read-GizliDosya {
    $d = @{}
    foreach ($s in (Get-Content -LiteralPath $Gizli)) {
        if ($s -match "^\s*([A-Z0-9_]+)=(.*)$") { $d[$Matches[1]] = $Matches[2] }
    }
    return $d
}

function Invoke-Adim($ad, $exe, $argumanlar, $calismaYeri, $kayitAdi) {
    $log = Join-Path $Kayit $kayitAdi
    $hataLog = $log + ".hata"
    $p = Start-Process -FilePath $exe -ArgumentList (Join-Args $argumanlar) -WorkingDirectory $calismaYeri -NoNewWindow -Wait -PassThru `
        -RedirectStandardOutput $log -RedirectStandardError $hataLog
    if ($p.ExitCode -ne 0) {
        Hata "$ad başarısız oldu (çıkış kodu $($p.ExitCode))."
        Yaz "Son satırlar:"
        Yaz (Get-SonSatirlar (Get-Content -LiteralPath $hataLog -ErrorAction SilentlyContinue) 12)
        Yaz (Get-SonSatirlar (Get-Content -LiteralPath $log -ErrorAction SilentlyContinue) 6)
        Yaz ""
        Yaz "Ne yapmalı: internet bağlantısını kontrol edip Tiphys-Baslat dosyasına tekrar çift tıklayın. Yine olmazsa şu iki dosyayı bana gönderin:"
        Yaz "  $log"
        Yaz "  $hataLog"
        Bitir 1
    }
}

function Invoke-Baslat {
    $baslama = Get-Date
    Baslik "Tiphys yerel pilot"

    # Zaten çalışıyor mu?
    $var = Read-Islemler
    if ($var -and (Test-KayitliIslemCanli @($var.arkauc)[0]) -and (Test-KayitliIslemCanli @($var.onuc)[0])) {
        Yaz "Tiphys zaten çalışıyor: $($var.adres)"
        if (-not $TarayiciAcma) { Start-Process $var.adres }
        Yaz "Kapatmak için Tiphys-Durdur dosyasına çift tıklayın."
        return
    }
    if ($var) {
        # Yarım kalmış bir önceki açılış: kayıtlı ve hâlâ aynı olan işlemleri durdur, sonra baştan başla.
        [void](Stop-KayitliIslemler $var)
        Remove-Item -LiteralPath $PidDosyasi -Force -ErrorAction SilentlyContinue
    }

    # 1) Python ve Node
    Baslik "1/6  Gerekli programlar"
    $py = Find-Python
    $node = Find-Node
    $eksik = @()
    if (-not $py) { $eksik += "Python 3.12 bulunamadı. https://www.python.org/downloads/ adresinden 'Python 3.12' indirip kurun; kurarken 'Add python.exe to PATH' kutusunu işaretleyin. (Microsoft Store'daki python kısayolu yeterli değildir; 3.13 ve eski sürümler de olmaz.)" }
    if (-not $node) { $eksik += "Node.js bulunamadı. https://nodejs.org adresinden 'LTS' sürümünü indirip kurun." }
    elseif ($node.ana -lt 20) { $eksik += "Node.js sürümünüz $($node.surum); en az 20 gerekir. https://nodejs.org adresinden 'LTS' sürümünü kurun." }
    if ($eksik.Count -gt 0) {
        foreach ($e in $eksik) { Hata $e }
        Yaz ""
        Yaz "Kurulumdan sonra bu pencereyi kapatıp Tiphys-Baslat dosyasına yeniden çift tıklayın."
        Bitir 1
    }
    Yaz "  Python $($py.surum) ve Node $($node.surum) tamam."

    # 2) Pilot veri klasörü ve gizli anahtarlar
    Baslik "2/6  Pilot veri klasörü"
    New-Item -ItemType Directory -Force -Path $Veri, $Calisma, $Yuklemeler, $Kayit | Out-Null
    $isaret = Join-Path $Veri $IsaretDosyasi
    if (-not (Test-Path -LiteralPath $isaret)) { Set-Content -LiteralPath $isaret -Value $IsaretMetni -Encoding ASCII }
    if (-not (Test-Path -LiteralPath $Gizli)) {
        $satirlar = @(
            "# Bu bilgisayara özel rastgele anahtarlar. Kimseyle paylaşmayın. Git'e girmez (pilot-veri/ yoksayılır).",
            ("BACKEND_SECRET_KEY=" + (New-Gizli 32)),
            ("NEXTAUTH_SECRET=" + (New-Gizli 32)),
            ("ERASURE_PSEUDONYM_SECRET=" + (New-Gizli 32))
        )
        Set-Content -LiteralPath $Gizli -Value $satirlar -Encoding ASCII
        Yaz "  Yeni gizli anahtarlar üretildi (yalnızca bu bilgisayarda: $Gizli)."
    }
    $g = Read-GizliDosya
    Yaz "  Veri klasörü: $Veri"

    # 3) Kurulum (yalnızca ilk çalıştırmada)
    Baslik "3/6  Kurulum (yalnızca ilk seferde; 10-15 dakika sürebilir, pencereyi kapatmayın)"
    $venvPy = Join-Path $Venv "Scripts\python.exe"
    $gerekenler = Get-DosyaOzeti @((Join-Path $ArkaUc "requirements.txt"), (Join-Path $ArkaUc "constraints.txt"))
    $damgaPy = Join-Path $Venv ".pilot-kurulum"
    $kurulu = (Test-Path -LiteralPath $venvPy) -and (Test-Path -LiteralPath $damgaPy) -and ((Get-Content -LiteralPath $damgaPy -Raw).Trim() -eq $gerekenler)
    if ($kurulu) { Yaz "  Python paketleri kurulu." } else {
        if (-not (Test-Path -LiteralPath $venvPy)) {
            Yaz "  Python ortamı oluşturuluyor..."
            Invoke-Adim "Python ortamı" $py.yol @("-m", "venv", $Venv) $Depo "kurulum-venv.log"
        }
        Yaz "  Python paketleri indiriliyor ve kuruluyor (birkaç dakika)..."
        Invoke-Adim "Python paketlerinin kurulumu" $venvPy @("-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt", "-c", "constraints.txt") $ArkaUc "kurulum-pip.log"
        Set-Content -LiteralPath $damgaPy -Value $gerekenler -Encoding ASCII
    }
    # npm, cmd.exe araciligi olmadan dogrudan node ile calistirilir (C:\Program Files\nodejs gibi bosluklu yollarda .cmd tirnak sorunu cikarir).
    $npmJs = Join-Path (Split-Path $node.yol -Parent) "node_modules\npm\bin\npm-cli.js"
    if (-not (Test-Path -LiteralPath $npmJs)) {
        Hata "npm bulunamadi ($npmJs). Node.js'i https://nodejs.org adresinden yeniden kurun."
        Bitir 1
    }
    $kilit = Get-DosyaOzeti @((Join-Path $OnUc "package-lock.json"))
    $damgaNpm = Join-Path $OnUc "node_modules\.pilot-kurulum"
    $nodeKurulu = (Test-Path -LiteralPath $damgaNpm) -and ((Get-Content -LiteralPath $damgaNpm -Raw).Trim() -eq $kilit)
    if ($nodeKurulu) { Yaz "  Ekran paketleri kurulu." } else {
        Yaz "  Ekran paketleri indiriliyor ve kuruluyor (birkaç dakika)..."
        Invoke-Adim "Ekran paketlerinin kurulumu" $node.yol @($npmJs, "ci", "--no-audit", "--no-fund") $OnUc "kurulum-npm.log"
        Set-Content -LiteralPath $damgaNpm -Value $kilit -Encoding ASCII
    }

    # Buradan sonrasi (derleme, arka uc, ekran) kullanicinin ortamini miras almaz.
    $temizlenen = Clear-Ortam
    Yaz "  Ortam temizlendi: $($temizlenen.Count) değişken alt işlemlere GEÇMEZ (anahtarlar, DATABASE_URL, proxy vb.)."

    # 4) Kapılar ve ekran derlemesi
    Baslik "4/6  Kapılar ve ekran derlemesi"
    $kul = Get-KullanilanKapilar
    $arkaKapi = Get-BosKapi $ArkaUcKapisi $kul "Arka uç"
    $kul[$arkaKapi] = $true
    $onKapi = Get-BosKapi $OnUcKapisi $kul "Ekran"
    $arkaAdres = "http://127.0.0.1:$arkaKapi"
    $onAdres = "http://127.0.0.1:$onKapi"
    $derlemeDamga = Join-Path $OnUc ".next\.pilot-derleme"
    $srcSon = (Get-ChildItem -LiteralPath (Join-Path $OnUc "src") -Recurse -File | Measure-Object -Property LastWriteTimeUtc -Maximum).Maximum.Ticks
    $beklenen = "api=$arkaAdres;kilit=$kilit;src=$srcSon"
    $derlendi = (Test-Path -LiteralPath $derlemeDamga) -and ((Get-Content -LiteralPath $derlemeDamga -Raw).Trim() -eq $beklenen) -and (Test-Path -LiteralPath (Join-Path $OnUc ".next\BUILD_ID"))
    if ($derlendi) { Yaz "  Ekran önceden derlenmiş (hızlı sürüm)." } else {
        Yaz "  Ekran üretim sürümü olarak derleniyor (ilk seferde 3-6 dakika; sonraki açılışlarda yapılmaz)..."
        $env:NEXT_PUBLIC_API_URL = $arkaAdres
        $env:NEXTAUTH_URL = $onAdres
        $env:NEXTAUTH_SECRET = $g["NEXTAUTH_SECRET"]
        $env:NEXT_TELEMETRY_DISABLED = "1"
        Invoke-Adim "Ekran derlemesi" $node.yol @($npmJs, "run", "build") $OnUc "kurulum-derleme.log"
        Set-Content -LiteralPath $derlemeDamga -Value $beklenen -Encoding ASCII
    }

    # 5) Arka uç
    Baslik "5/6  Arka uç başlatılıyor"
    $env:USE_SQLITE = "true"
    $env:LOCAL_PILOT_MODE = "true"
    $env:LOCAL_PILOT_BIND = "127.0.0.1"
    $env:APP_ENV = "development"
    $env:BACKEND_SECRET_KEY = $g["BACKEND_SECRET_KEY"]
    $env:ERASURE_PSEUDONYM_SECRET = $g["ERASURE_PSEUDONYM_SECRET"]
    $env:NEXTAUTH_SECRET = $g["NEXTAUTH_SECRET"]
    $env:STORAGE_LOCAL_PATH = $Yuklemeler
    $env:CHECKPOINT_SQLITE_PATH = Join-Path $Calisma "langgraph_checkpoints.sqlite"
    $env:AGENT_MEMORY_SQLITE_PATH = Join-Path $Calisma "agent_memory.db"
    $env:BACKEND_CORS_ORIGINS = Get-EkranKokenleri $onKapi
    $env:FRONTEND_URL = $onAdres
    $env:BACKEND_URL = $arkaAdres
    $env:ALLOWED_HOSTS = "127.0.0.1,localhost"
    $env:OUTBOX_TRANSPORT = "noop"
    $env:NEXT_PUBLIC_API_URL = $arkaAdres
    $env:NEXTAUTH_URL = $onAdres
    $env:BACKEND_INTERNAL_URL = $arkaAdres
    $env:PYTHONUTF8 = "1"
    # Veri disari cikmasin: dil modeli kapali, e-posta/hata izleme/telemetri/kur servisi anahtarsiz.
    $env:NEXT_TELEMETRY_DISABLED = "1"
    $env:LLM_DATA_MODE = "off"
    $env:LLM_ORG_MAY_RELAX = "false"
    $env:SMTP_HOST = ""
    $env:SENTRY_DSN = ""
    $env:TCMB_API_KEY = ""
    $env:OTEL_SDK_DISABLED = "true"
    $env:DATABASE_URL_OVERRIDE = ""
    $arkaOut = Join-Path $Kayit "arkauc.log"
    $arkaErr = Join-Path $Kayit "arkauc.hata.log"
    $arka = Start-Kayitli "arkauc" $venvPy @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$arkaKapi", "--app-dir", $ArkaUc) `
        $Calisma $arkaOut $arkaErr $onAdres
    $bilgiA = Read-Islemler
    $bilgiA.arkaAdres = $arkaAdres
    Save-Islemler $bilgiA
    $saglikli = $false
    for ($i = 0; $i -lt 180; $i++) {
        Start-Sleep -Seconds 1
        if ($arka.HasExited) { break }
        if (Test-Url "$arkaAdres/health" 3) { $saglikli = $true; break }
        if (($i % 15) -eq 14) { Yaz "  hâlâ açılıyor ($($i + 1) sn)..." }
    }
    $arkaAgac = @(Update-Kayit "arkauc" $arka.Id)
    if (-not $saglikli) {
        Hata "Arka uç açılamadı."
        Yaz "Son satırlar:"
        Yaz (Get-SonSatirlar (Get-Content -LiteralPath $arkaErr -ErrorAction SilentlyContinue) 15)
        Yaz ""
        Yaz "Ne yapmalı: bu pencereyi ve yukarıdaki satırları ekran görüntüsü olarak gönderin. Kayıt dosyası: $arkaErr"
        foreach ($k in $arkaAgac) { if (Test-KayitliIslemCanli $k) { Stop-Process -Id ([int]$k.pid) -Force -ErrorAction SilentlyContinue } }
        Remove-Item -LiteralPath $PidDosyasi -Force -ErrorAction SilentlyContinue
        Bitir 1
    }
    Yaz "  Arka uç hazır ($arkaAdres)."

    # 6) Ekran
    Baslik "6/6  Ekran başlatılıyor"
    $nextBin = Join-Path $OnUc "node_modules\next\dist\bin\next"
    $onOut = Join-Path $Kayit "ekran.log"
    $onErr = Join-Path $Kayit "ekran.hata.log"
    $env:PORT = "$onKapi"
    $env:HOSTNAME = "127.0.0.1"
    $on = Start-Kayitli "onuc" $node.yol @($nextBin, "start", "-H", "127.0.0.1", "-p", "$onKapi") $OnUc $onOut $onErr $onAdres
    $onSaglikli = $false
    for ($i = 0; $i -lt 90; $i++) {
        Start-Sleep -Seconds 1
        if ($on.HasExited) { break }
        if (Test-Url "$onAdres/" 5) { $onSaglikli = $true; break }
    }
    $onAgac = @(Update-Kayit "onuc" $on.Id)
    if (-not $onSaglikli) {
        Hata "Ekran açılamadı."
        Yaz (Get-SonSatirlar (Get-Content -LiteralPath $onErr -ErrorAction SilentlyContinue) 12)
        Yaz (Get-SonSatirlar (Get-Content -LiteralPath $onOut -ErrorAction SilentlyContinue) 8)
        Yaz ""
        Yaz "Ne yapmalı: bu yazıyı bana gönderin; arka uç kapatılıyor. Kayıt dosyası: $onErr"
        foreach ($k in ($onAgac + $arkaAgac)) { if (Test-KayitliIslemCanli $k) { Stop-Process -Id ([int]$k.pid) -Force -ErrorAction SilentlyContinue } }
        Remove-Item -LiteralPath $PidDosyasi -Force -ErrorAction SilentlyContinue
        Bitir 1
    }
    $sure = [Math]::Round(((Get-Date) - $baslama).TotalSeconds)
    Baslik "HAZIR ($sure sn)"
    Yaz "  Tarayıcıda açılacak adres: $onAdres"
    Yaz "  Bu adres yalnızca bu bilgisayardan çalışır."
    Yaz "  İşiniz bitince Tiphys-Durdur dosyasına çift tıklayın. Veriler silinmez."
    if (-not $TarayiciAcma) { Start-Process $onAdres }
}

if ($env:TIPHYS_PILOT_YARDIMCI_TEST -eq "1") { return }   # testler: yalnizca islevleri yukler

switch ($Islem) {
    "baslat" { Invoke-Baslat }
    "durdur" { Invoke-Durdur }
    "sil" { Invoke-Sil }
}
