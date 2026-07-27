<!DOCTYPE html>
<html lang="pl">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>AI Email Router</title>
    <script>window.APP_CONFIG = @json(['mailpitUrl' => config('gateway.mailpit_url')]);</script>
    @vite('resources/js/app.ts')
</head>
<body>
    <div id="app"></div>
</body>
</html>
