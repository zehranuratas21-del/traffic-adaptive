# docs/rapor/*.md dosyalarini numara sirasina gore RAPOR.md'de birlestirir.
# Kullanim (repo kok klasorunde): powershell -ExecutionPolicy Bypass -File tools/build_report.ps1
$parts = Get-ChildItem -Path "docs/rapor" -Filter "*.md" | Sort-Object Name
$header = "<!-- Bu dosya tools/build_report.ps1 ile docs/rapor/ altindaki bolumlerden uretilir. Duzenlemeleri oradaki dosyalarda yapin. -->"
$body = $parts | ForEach-Object { (Get-Content -Raw -Encoding UTF8 $_.FullName).Trim() }
$text = $header + "`n`n" + ($body -join "`n`n---`n`n") + "`n"
[System.IO.File]::WriteAllText((Join-Path (Get-Location) "RAPOR.md"), $text, (New-Object System.Text.UTF8Encoding($false)))
Write-Host ("RAPOR.md olusturuldu: " + $parts.Count + " bolum")
$parts | ForEach-Object { Write-Host ("  - " + $_.Name) }