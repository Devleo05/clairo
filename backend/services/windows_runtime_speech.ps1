# Built-in Windows PowerShell bridges the Windows Runtime voice catalog.
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$type = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
$streamType = [Windows.Media.SpeechSynthesis.SpeechSynthesisStream, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
$voices = @($type::AllVoices | Where-Object { $_.Language -like 'en-*' } |
    Sort-Object @{Expression = { $_.Language -ne 'en-IN' }}, DisplayName)
if ($request.mode -eq 'list') {
    $catalog = @($voices | ForEach-Object {
        @{id = ($_.Id -split '\\')[-1]; name = $_.DisplayName; locale = $_.Language; gender = [string]$_.Gender}
    })
    [Console]::Out.Write((ConvertTo-Json -InputObject $catalog -Compress))
    return
}
if ($request.voice_id) {
    $voices = @($voices | Where-Object { ($_.Id -split '\\')[-1] -ceq $request.voice_id })
}
if (!$voices.Count) { throw 'Requested English speech voice is unavailable' }
$speech = $type::new()
try {
    $speech.Voice = $voices[0]
    if ($speech.Voice.Id -cne $voices[0].Id) { throw 'Unexpected voice substitution' }
    $locale = $speech.Voice.Language
    $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    } | Select-Object -First 1
    $asTask = $asTask.MakeGenericMethod($streamType)
    $output = [Console]::OpenStandardOutput()
    $writer = [IO.BinaryWriter]::new($output)
    # Emit length-prefixed WAVs so the caller can use exact sample offsets for transcript cues.
    foreach ($segment in $request.segments) {
        $content = [System.Security.SecurityElement]::Escape($segment.spoken)
        if ($segment.topic_break) { $content = '<break time="360ms"/>' + $content }
        $markup = '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="' + $locale + '">' +
            $content + '</speak>'
        $task = $asTask.Invoke($null, @($speech.SynthesizeSsmlToStreamAsync($markup)))
        $stream = $task.GetAwaiter().GetResult()
        try {
            if ($stream.Size -gt 8MB) { throw 'Speech clip exceeds the demo size limit' }
            $writer.Write([int]$stream.Size)
            $inputStream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($stream)
            try { $inputStream.CopyTo($output) } finally { $inputStream.Dispose() }
        } finally { $stream.Dispose() }
    }
    $writer.Flush()
    $selected = @{name = $speech.Voice.DisplayName; id = ($speech.Voice.Id -split '\\')[-1]}
    $metadata = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject $selected -Compress)))
    [Console]::Error.WriteLine("DUCO_VOICE:" + $metadata)
} finally { $speech.Dispose() }
