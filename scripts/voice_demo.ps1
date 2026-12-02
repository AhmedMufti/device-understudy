param([Parameter(Mandatory=$true)][string]$OutDir)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$shots = Get-Content -Raw -Encoding UTF8 (Join-Path $PSScriptRoot '../demo/edit.json') | ConvertFrom-Json
$out = [IO.Directory]::CreateDirectory($OutDir).FullName
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voice.SelectVoice('Microsoft Zira Desktop')
    $voice.Rate = 1
    for ($i = 0; $i -lt $shots.Count; $i++) {
        for ($j = 0; $j -lt $shots[$i].captions.Count; $j++) {
            $line = $shots[$i].captions[$j]
            $line = $line.Replace('QNX', 'Q N X').Replace('SSH', 'S S H').Replace('MIT', 'M I T')
            $line = $line.Replace('SHA-256', 'sha two fifty six').Replace('GOLD', 'gold').Replace('BLUE', 'blue')
            $voice.SetOutputToWaveFile((Join-Path $out ('voice-{0:D2}-{1}.wav' -f $i,$j)))
            $voice.Speak($line)
            $voice.SetOutputToNull()
        }
    }
} finally {
    $voice.Dispose()
}
