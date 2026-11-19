# Render the board to PNG for review: .\render.ps1 top|bottom|layer:<name> [dpi] [name]
param([string]$What = "top", [int]$Dpi = 260, [string]$Name = "")
$k = if ($env:KICAD_CLI) { $env:KICAD_CLI } else { "kicad-cli" }
$prj = if ($env:PCB_PROJECT) { $env:PCB_PROJECT } else { (Get-Location).Path }
$layers = switch -Regex ($What) {
    "^top$"    { "F.Cu,F.SilkS,F.Courtyard,Edge.Cuts,F.Mask" }
    "^topfab$" { "F.Fab,F.SilkS,F.Courtyard,Edge.Cuts,F.Cu" }
    "^bottom$" { "B.Cu,B.SilkS,B.Courtyard,Edge.Cuts" }
    "^layer:(.+)$" { "$($Matches[1]),Edge.Cuts" }
    default    { $What }
}
if (-not $Name) { $Name = ($What -replace "[^a-zA-Z0-9]", "_") }
New-Item -ItemType Directory -Force "$prj\renders" | Out-Null
$pdf = "$prj\renders\$Name.pdf"
$mirror = @()
if ($What -eq "bottom") { $mirror = @("--mirror") }
& $k pcb export pdf --mode-single --scale 0 --layers $layers @mirror -o $pdf "$prj\$(if ($env:PCB_NAME) { $env:PCB_NAME } else { "board" }).kicad_pcb" | Out-Null
pdftoppm -r $Dpi -png -singlefile $pdf "$prj\renders\$Name"
Write-Output "$prj\renders\$Name.png"
