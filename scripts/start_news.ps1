# Chay news collector rieng va de LUON BAT: RSS chi giu 20-30 tin moi nhat, tat la mat tin.
# Chi chay 1 cua so nay; 2 collector cung ghi data/news_raw.jsonl se ghi trung tin.
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot
$Py = if (Test-Path "$RepoRoot\.venv\Scripts\python.exe") { "$RepoRoot\.venv\Scripts\python.exe" } else { "python" }
$Host.UI.RawUI.WindowTitle = "NewsCollector"
& $Py src/news_collector/collect.py
