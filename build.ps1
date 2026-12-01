# Build đầy đủ: test → icon → PyInstaller → Inno Setup. Dừng ngay khi có lỗi.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = ".\.venv\Scripts\python.exe"
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Không tìm thấy ISCC.exe (Inno Setup 6)." }
foreach ($f in "vendor\ffmpeg\ffmpeg.exe", "vendor\ffmpeg\ffprobe.exe", "vendor\whisper-small\model.bin") {
    if (-not (Test-Path $f)) { throw "Thiếu $f" }
}

if ($args -notcontains "-SkipTests") {
    & $py -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "pytest thất bại — dừng build." }
}
& $py tools\make_icon.py
if ($LASTEXITCODE -ne 0) { throw "Tạo icon thất bại." }
& $py -m PyInstaller --noconfirm --clean clipforge.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller thất bại." }
& $iscc installer.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup thất bại." }
$setup = Get-Item dist\Setup_ClipForge_9x16.exe
$setup | Select-Object FullName, @{n='MB';e={[math]::Round($_.Length/1MB,1)}}

# Lưu bản Setup kèm số phiên bản lên Google Drive (cùng phiên bản → ghi đè bằng bản build mới nhất).
$archive = "G:\My Drive\VIDEO-AUTOMATION-MASTER"
if (-not (Test-Path $archive)) { throw "Không thấy thư mục lưu bản Setup: $archive (Google Drive chưa chạy/chưa đăng nhập?)" }
$ver = [regex]::Match((Get-Content clipforge\__init__.py -Raw), '"(.+)"').Groups[1].Value
if (-not $ver) { throw "Không đọc được phiên bản trong clipforge\__init__.py" }
$dst = Join-Path $archive "Setup_ClipForge_9x16_v$ver.exe"
Copy-Item $setup.FullName $dst -Force
if ((Get-FileHash $setup.FullName).Hash -ne (Get-FileHash $dst).Hash) { throw "Bản chép lên Drive bị lỗi (sai mã hash): $dst" }
"Đã lưu: $dst"
# Hướng dẫn PDF đi kèm (dựng lại trước bằng tools\guide_shots.py + tools\make_guide.py khi giao diện đổi).
$guide = "docs\HuongDan_ClipForge_9x16.pdf"
if (-not (Test-Path $guide)) { throw "Thiếu $guide — chạy tools\guide_shots.py rồi tools\make_guide.py." }
$gdst = Join-Path $archive "HuongDan_ClipForge_9x16_v$ver.pdf"
Copy-Item $guide $gdst -Force
"Đã lưu: $gdst"
