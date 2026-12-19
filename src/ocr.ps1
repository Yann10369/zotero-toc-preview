$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language,Windows.Globalization,ContentType=WindowsRuntime]
$method = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Length -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Wait-OcrOperation ($op, $type) {
    $job = $method.MakeGenericMethod($type).Invoke($null, @($op))
    return $job.GetAwaiter().GetResult()
}
function New-LocalRecognizer ($tag) {
    return [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language]::new($tag))
}
$zh = New-LocalRecognizer $env:TOC_LANG
if (!$zh) { throw ('Missing Windows OCR language: ' + $env:TOC_LANG) }
$en = New-LocalRecognizer 'en-US'
if (!$en) { $en = $zh }
$files = Get-ChildItem -LiteralPath $env:TOC_WORK -Filter 'r*.png' | Sort-Object Name
foreach ($file in $files) {
    $engine = if ($file.Name.EndsWith('p.png')) { $en } else { $zh }
    $f = Wait-OcrOperation ([Windows.Storage.StorageFile]::GetFileFromPathAsync($file.FullName)) ([Windows.Storage.StorageFile])
    $s = Wait-OcrOperation ($f.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
    try {
        $decoder = Wait-OcrOperation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
        $bmp = Wait-OcrOperation ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        try {
            $res = Wait-OcrOperation ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
        } finally { $bmp.Dispose() }
    } finally { $s.Dispose() }
    $words = foreach ($row in $res.Lines) {
        foreach ($word in $row.Words) {
            $b = $word.BoundingRect
            '{0},{1},{2},{3},{4}' -f $b.X,$b.Y,$b.Width,$b.Height,$word.Text
        }
    }
    [IO.File]::WriteAllLines($file.FullName+'.txt',[string[]]$words,[System.Text.UTF8Encoding]::new($false))
    Write-Output $file.Name
}
$proc = [Diagnostics.Process]::GetCurrentProcess()
Write-Output ('PeakMiB=' + [math]::Round($proc.PeakWorkingSet64/1MB,1))
