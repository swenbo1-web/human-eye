# Registered 7 mm transverse line. Windows' native chart library supplies axes and curves.
param([Parameter(Mandatory=$true)][string]$ReviewDirectory)
Add-Type -AssemblyName System.Windows.Forms.DataVisualization
Add-Type -AssemblyName System.Drawing
$folder = (Resolve-Path -LiteralPath $ReviewDirectory).Path
$local = Get-Content -LiteralPath (Join-Path $folder 'WIND_PRETRANSPLANT.json') -Encoding utf8 -Raw | ConvertFrom-Json
$measured = 'D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075/wind/reading_001'
$chart = New-Object System.Windows.Forms.DataVisualization.Charting.Chart
$chart.Width = 1450
$chart.Height = 780
$chart.BackColor = [Drawing.Color]::White
$area = New-Object System.Windows.Forms.DataVisualization.Charting.ChartArea 'main'
$chart.ChartAreas.Add($area)
$area.BackColor = [Drawing.Color]::White
$font = New-Object Drawing.Font 'Microsoft YaHei',14
foreach ($axis in @($area.AxisX,$area.AxisY)) {
    $axis.LabelStyle.Font = $font
    $axis.TitleFont = $font
    $axis.IsMarginVisible = $false
    $axis.MajorGrid.LineColor = [Drawing.ColorTranslator]::FromHtml('#e2e8f0')
    $axis.LineColor = [Drawing.ColorTranslator]::FromHtml('#64748b')
}
$area.AxisX.Minimum = -3.5
$area.AxisX.Maximum = 3.5
$area.AxisX.Interval = 0.5
$area.AxisX.Title = '沿眼下横线相对中心的位置（毫米）'
$area.AxisY.Title = '相对各自端点连线的凹深（毫米）'
$area.AxisY.Minimum = -0.25
$area.AxisY.Maximum = 0.75
$area.AxisY.Interval = 0.25
$area.AxisY.LabelStyle.Format = '0.00'
for ($tick=-7; $tick -le 7; $tick++) {
    $value=$tick/2.0
    [void]$area.AxisX.CustomLabels.Add($value-0.24,$value+0.24,$value.ToString('0.#'))
}
for ($tick=-1; $tick -le 3; $tick++) {
    $value=$tick/4.0
    [void]$area.AxisY.CustomLabels.Add($value-0.12,$value+0.12,$value.ToString('0.00'))
}
$heading = $chart.Titles.Add('风持右眼下，同一条 7 毫米横线')
$heading.Font = New-Object Drawing.Font 'Microsoft YaHei',23,([Drawing.FontStyle]::Bold)
$note = $chart.Titles.Add('每份表面各取两端连线为零。正值向内凹，负值向外凸。')
$note.Font = $font
$legend = New-Object System.Windows.Forms.DataVisualization.Charting.Legend 'drafts'
$legend.Docking = 'Bottom'
$legend.Alignment = 'Center'
$legend.Font = $font
$chart.Legends.Add($legend)
function Add-Curve($label,$color,$style,$xs,$ys) {
    $line = $chart.Series.Add($label)
    $line.ChartType = 'Line'
    $line.BorderWidth = 4
    $line.BorderDashStyle = $style
    $line.Color = [Drawing.ColorTranslator]::FromHtml($color)
    for ($n=0; $n -lt $xs.Count; $n++) { [void]$line.Points.AddXY([double]$xs[$n],[double]$ys[$n]) }
}
$records = $local.lines.registered_horizontal.stations
$x = @($records | ForEach-Object {$_.offset_mm})
$old = @($records | ForEach-Object {$_.old_x_mm_centered})
$section = @(for ($n=0;$n -lt $old.Count;$n++) { $old[0]+($old[-1]-$old[0])*$n/($old.Count-1)-$old[$n] })
Add-Curve '换眼前同侧存档' '#3D5264' 'Dash' $x $section
foreach ($stage in @(@('before','V21 修前','#AE4D22','Solid'),@('052','052 稿','#267482','DashDot'),@('068','068 稿','#7152A0','Solid'))) {
    $file = Join-Path (Join-Path $measured $stage[0]) 'READINGS.json'
    $obs = Get-Content -LiteralPath $file -Encoding utf8 -Raw | ConvertFrom-Json
    Add-Curve $stage[1] $stage[2] $stage[3] $x $obs.lines.registered_horizontal.target.sag_mm
}
$caption = $chart.Titles.Add('历史与现稿按同一画面位置取样。换眼重建过这一带，材料点尚未一一对应。')
$caption.Docking = 'Bottom'
$caption.Font = New-Object Drawing.Font 'Microsoft YaHei',12
$chart.SaveImage((Join-Path $folder 'WIND_SECTIONS.png'),'Png')
$chart.Dispose()
