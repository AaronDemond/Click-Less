$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    & .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name ShortcutMaster --icon shortcutmaster\assets\app.ico --add-data 'shortcutmaster/assets;shortcutmaster/assets' --distpath . --workpath build run.py
    if ($LASTEXITCODE -ne 0) { throw 'Packaging failed.' }
} finally {
    Pop-Location
}



