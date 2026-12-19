param(
    [Parameter(Mandatory=$true)]
    [string]$PdfPath,
    [string]$PrinterName = 'EPSON WF-C5890 Series',
    [switch]$Duplex,
    [string]$OutputPdf = ''
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $PdfPath)) {
    throw "PDF bulunamadi: $PdfPath"
}

$RepoRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $RepoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) {
    throw "Python sanal ortami bulunamadi: $Python"
}

$ResolvedPdf = (Resolve-Path -LiteralPath $PdfPath).Path
$TempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("payda_print_" + [System.Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $TempDir | Out-Null

try {
    # Render every page at 300 DPI grayscale (optimal for monochrome A4 printing)
    $pyCode = @"
import json, sys, pymupdf
from pathlib import Path
pdf_path, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
doc = pymupdf.open(pdf_path)
pages = []
for i, page in enumerate(doc, 1):
    pix = page.get_pixmap(colorspace=pymupdf.csGRAY, dpi=300, alpha=False)
    png = out_dir / f'page_{i:03d}.png'
    pix.save(png)
    pages.append({'path': str(png), 'landscape': bool(page.rect.width > page.rect.height)})
doc.close()
print(json.dumps(pages))
"@
    $manifestJson = & $Python -c $pyCode $ResolvedPdf $TempDir
    if ($LASTEXITCODE -ne 0) {
        throw "PDF 300 DPI grayscale donusturme basarisiz."
    }
    $pages = $manifestJson | ConvertFrom-Json
    if (-not $pages -or $pages.Count -eq 0) {
        throw "PDF bos."
    }

    Add-Type -AssemblyName System.Drawing
    $doc = New-Object System.Drawing.Printing.PrintDocument
    $doc.DocumentName = [System.IO.Path]::GetFileNameWithoutExtension($ResolvedPdf)

    if ($OutputPdf) {
        $doc.PrinterSettings.PrinterName = 'Microsoft Print to PDF'
        $doc.PrinterSettings.PrintToFile = $true
        $outFull = [System.IO.Path]::GetFullPath($OutputPdf)
        $outParent = Split-Path -Parent $outFull
        if ($outParent -and -not (Test-Path -LiteralPath $outParent)) {
            New-Item -ItemType Directory -Path $outParent -Force | Out-Null
        }
        $doc.PrinterSettings.PrintFileName = $outFull
    } else {
        $doc.PrinterSettings.PrinterName = $PrinterName
        if (-not $doc.PrinterSettings.IsValid) {
            throw "Yazici bulunamadi veya gecersiz: $PrinterName"
        }
        if ($Duplex -and $doc.PrinterSettings.CanDuplex) {
            $doc.PrinterSettings.Duplex = [System.Drawing.Printing.Duplex]::Vertical
        }
    }

    $a4 = $doc.PrinterSettings.PaperSizes | Where-Object { $_.Kind -eq 'A4' } | Select-Object -First 1
    if ($a4) {
        $doc.DefaultPageSettings.PaperSize = $a4
    }
    $doc.DefaultPageSettings.Margins = New-Object System.Drawing.Printing.Margins(0, 0, 0, 0)
    $doc.OriginAtMargins = $false

    $script:pageIndex = 0
    $script:printPages = @($pages)

    $doc.add_QueryPageSettings({
        param($sender, $e)
        if ($script:pageIndex -lt $script:printPages.Count) {
            $e.PageSettings.Landscape = [bool]$script:printPages[$script:pageIndex].landscape
            if ($a4) { $e.PageSettings.PaperSize = $a4 }
        }
    })

    $doc.add_PrintPage({
        param($sender, $e)
        $entry = $script:printPages[$script:pageIndex]
        $img = [System.Drawing.Image]::FromFile($entry.path)
        try {
            $bounds = $e.PageBounds
            $e.Graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $e.Graphics.DrawImage($img, $bounds)
        } finally {
            $img.Dispose()
        }
        $script:pageIndex++
        $e.HasMorePages = ($script:pageIndex -lt $script:printPages.Count)
    })

    $doc.Print()
    $doc.Dispose()

    if ($OutputPdf) {
        Write-Host "Spooler kuru testi tamamlandi: $outFull ($($script:printPages.Count) sayfa)"
    } else {
        Write-Host "Yazdirma gonderildi: $PrinterName ($($script:printPages.Count) sayfa)"
    }
} finally {
    if (Test-Path -LiteralPath $TempDir) {
        Remove-Item -LiteralPath $TempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
