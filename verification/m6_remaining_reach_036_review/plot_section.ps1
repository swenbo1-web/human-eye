$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms.DataVisualization
Add-Type -AssemblyName System.Drawing
$data = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $PSScriptRoot 'WIND_SECTIONS.json') | ConvertFrom-Json
$chart = New-Object System.Windows.Forms.DataVisualization.Charting.Chart
$chart.Width = 1040
$chart.Height = 570
$chart.BackColor = 'White'
$font = New-Object System.Drawing.Font('Microsoft YaHei', 11)
$chart.AntiAliasing = 'All'
$title = $chart.Titles.Add('风持眼周同一条横向截线')
$title.Font = New-Object System.Drawing.Font('Microsoft YaHei', 18, [System.Drawing.FontStyle]::Bold)
$subtitle = $chart.Titles.Add('横跨 7 毫米，各稿用自己的两端连线作零线。纵轴单独放大，数值单位均为毫米。')
$subtitle.Font = $font
$area = $chart.ChartAreas.Add('surface')
$area.AxisX.Title = '离登记中心的横向距离（毫米）'
$area.AxisY.Title = '皮肤相对两端连线的高低（毫米）'
$area.AxisX.Minimum = -3.5
$area.AxisX.Maximum = 3.5
$area.AxisX.Interval = 0.5
$area.AxisY.Minimum = -0.8
$area.AxisY.Maximum = 0.2
$area.AxisY.Interval = 0.2
foreach ($axis in @($area.AxisX, $area.AxisY)) {
    $axis.MajorGrid.LineColor = [System.Drawing.ColorTranslator]::FromHtml('#e1e5e9')
    $axis.LabelStyle.Font = $font
    $axis.TitleFont = $font
    $axis.IsStartedFromZero = $false
    $axis.LineColor = 'LightSlateGray'
}
$legend = $chart.Legends.Add('series')
$legend.Docking = 'Bottom'
$legend.Alignment = 'Center'
$legend.Font = $font
foreach ($spec in @(
    @{ key = 'before'; caption = '修前'; color = '#677787'; dash = 'Dash' },
    @{ key = 'subtle'; caption = '已保存的轻微档'; color = '#077b74'; dash = 'Solid' }
)) {
    $series = $chart.Series.Add($spec.caption)
    $series.ChartType = 'Line'
    $series.Color = [System.Drawing.ColorTranslator]::FromHtml($spec.color)
    $series.BorderDashStyle = $spec.dash
    $series.BorderWidth = 4
    $section = $data.stages.($spec.key).sections.'Y_3.50mm_halfspan'
    foreach ($pair in $section.section_offset_mm_vs_own_endpoint_line_mm) {
        $i = $series.Points.AddXY([double]$pair[0], [double]$pair[1])
        if ([double]$pair[0] -eq 0) {
            $point = $series.Points[$i]
            $point.MarkerStyle = 'Circle'
            $point.MarkerSize = 9
            $point.Label = ('{0:N3}' -f [double]$pair[1])
            $point.Font = $font
            $point.LabelForeColor = $series.Color
            $point.LabelBackColor = 'White'
        }
    }
}
$chart.SaveImage((Join-Path $PSScriptRoot 'WIND_PROFILE.png'), 'Png')
$chart.Dispose()
$font.Dispose()
