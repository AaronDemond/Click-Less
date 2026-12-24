$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $assets = @{
        'minilm.onnx' = 'B941BF19F1F1283680F449FA6A7336BB5600BDCD5F84D10DDC5CD72218A0FD21'
        'tokenizer.json' = 'BE50C3628F2BF5BB5E3A7F17B1F74611B2561A3A27EEAB05E5AA30F411572037'
    }
    foreach ($name in $assets.Keys) {
        if ((Get-FileHash "shortcutmaster/assets/$name").Hash -ne $assets[$name]) {
            throw "Unexpected offline model asset: $name"
        }
    }
    $packages = '.venv/Lib/site-packages'
    & .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name ShortcutMaster --icon shortcutmaster\assets\app.ico --add-data 'shortcutmaster/assets;shortcutmaster/assets' `
        --add-data "$packages/onnxruntime/LICENSE;licenses/onnxruntime" `
        --add-data "$packages/onnxruntime/ThirdPartyNotices.txt;licenses/onnxruntime" `
        --add-data "$packages/numpy-*.dist-info/LICENSE.txt;licenses/numpy" `
        --add-data "$packages/rapidfuzz-*.dist-info/licenses/LICENSE;licenses/rapidfuzz" `
        --exclude-module huggingface_hub --distpath . --workpath build run.py
    if ($LASTEXITCODE -ne 0) { throw 'Packaging failed.' }
} finally {
    Pop-Location
}



