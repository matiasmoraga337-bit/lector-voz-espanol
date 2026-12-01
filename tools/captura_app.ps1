# Captura la ventana principal de la app en marcha -> docs\captura.png
# Uso: powershell -ExecutionPolicy Bypass -File tools\captura_app.ps1 [-Ejecutable ruta]
# Sin -Ejecutable, lanza la app con el python del venv; con él, prueba el .exe empaquetado.

param(
    [string]$Ejecutable = ""
)

Add-Type -AssemblyName System.Windows.Forms, System.Drawing

Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32 {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
}
"@

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$outDir = Join-Path $repo "docs"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

if ($Ejecutable -ne "") {
    $proceso = Start-Process -FilePath $Ejecutable -WorkingDirectory $repo -PassThru
} else {
    $python = Join-Path $repo ".venv\Scripts\python.exe"
    $proceso = Start-Process -FilePath $python -ArgumentList "-m", "src.app" -WorkingDirectory $repo -PassThru
}

try {
    # esperar a que exista la ventana (en onefile la ventana la tiene un proceso hijo)
    $h = [IntPtr]::Zero
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Milliseconds 500
        if ($Ejecutable -ne "") {
            $conVentana = Get-Process -Name "LectorVozEspanol" -ErrorAction SilentlyContinue |
                Where-Object { $_.MainWindowHandle -ne 0 }
            if ($conVentana) { $h = $conVentana[0].MainWindowHandle; break }
        } else {
            if ($proceso.HasExited) { throw "La app terminó antes de poder capturar." }
            $proceso.Refresh()
            if ($proceso.MainWindowHandle -ne 0) { $h = $proceso.MainWindowHandle; break }
        }
    }
    if ($h -eq [IntPtr]::Zero) { throw "No se encontró la ventana de la app." }

    Start-Sleep -Milliseconds 3000  # dejar que carguen las voces y el tema
    [Win32]::SetForegroundWindow($h) | Out-Null
    Start-Sleep -Milliseconds 700

    $rect = New-Object Win32+RECT
    [Win32]::GetWindowRect($h, [ref]$rect) | Out-Null
    $ancho = $rect.Right - $rect.Left
    $alto = $rect.Bottom - $rect.Top

    $bmp = New-Object System.Drawing.Bitmap($ancho, $alto)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($rect.Left, $rect.Top, 0, 0, $bmp.Size)
    $salida = Join-Path $outDir "captura.png"
    $bmp.Save($salida, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Output "CAPTURA_OK $salida"
}
finally {
    Get-Process -Name "LectorVozEspanol" -ErrorAction SilentlyContinue | Stop-Process -Force
    if (-not $proceso.HasExited) { Stop-Process -Id $proceso.Id -Force }
}
