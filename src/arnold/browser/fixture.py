"""Browser smoke test fixture HTML."""
HTML_FIXTURE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Arnold Browser Smoke Test</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            max-width: 600px;
            margin: 40px auto;
            padding: 20px;
            background-color: #171717;
            color: #ececec;
        }
        h1 { color: #ececec; margin-bottom: 20px; }
        .card {
            background-color: #212121;
            border-radius: 8px;
            padding: 24px;
            margin: 16px 0;
        }
        button {
            background-color: #10a37f;
            color: white;
            border: none;
            border-radius: 4px;
            padding: 10px 20px;
            font-size: 14px;
            cursor: pointer;
        }
        button:hover { background-color: #128c6e; }
        button:active { background-color: #0e8064; }
        #result {
            margin-top: 16px;
            padding: 12px;
            background-color: #1a1a1a;
            border-radius: 4px;
            display: none;
            color: #10a37f;
        }
    </style>
</head>
<body>
    <h1>Browser Smoke Test</h1>
    <div class="card">
        <p>Click the button to verify deterministic browser automation works.</p>
        <button id="action-btn">Show message</button>
        <div id="result"></div>
    </div>
    <script>
        document.getElementById('action-btn').addEventListener('click', function() {
            const result = document.getElementById('result');
            result.textContent = 'Success';
            result.style.display = 'block';
            document.title = 'Arnold Browser Smoke Test — Verified';
        });
    </script>
</body>
</html>
"""
