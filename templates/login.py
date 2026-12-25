"""Нейтральная форма входа без навигации и внешних ресурсов."""

from templates.shared import DESIGN_TOKENS

LOGIN_HTML = """<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Вход</title><link rel="icon" href="data:,">
<script>document.documentElement.dataset.theme=matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'</script>
<style>""" + DESIGN_TOKENS + """
*{box-sizing:border-box}
body{margin:0;min-height:100vh;min-height:100svh;display:grid;place-items:center;
background:var(--bg-base);color:var(--text-primary);font:16px var(--font-sans);padding:16px}
form{width:min(100%,360px);padding:28px;background:var(--surface-0);border-radius:var(--radius-lg);
border:1px solid var(--border-color);box-shadow:var(--shadow-md);display:grid;gap:18px}
h1{font-size:22px;letter-spacing:-.025em;line-height:1.2;margin:0;font-weight:650}
label{display:grid;gap:7px;font-size:14px;color:var(--text-secondary)}
input,button{width:100%;min-width:0;min-height:var(--touch);font:16px var(--font-sans);padding:12px;border-radius:var(--radius-sm);border:1px solid var(--border-focus)}
input{color:var(--text-primary);background:var(--surface-0)}
button{color:var(--primary-ink);background:var(--primary);cursor:pointer;border:none;font-weight:600}
button:hover{background:var(--primary-hover)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
p{margin:0;color:var(--danger);font-size:14px}
@media(max-width:480px){form{padding:22px;gap:16px}input,button{min-height:48px}}
@media(prefers-reduced-motion:no-preference){button{transition:background .15s}}
</style></head>
<body><form action="/login" method="post">
<h1>Вход</h1>
__ERROR__
<label>Логин<input name="username" autocomplete="username" required autofocus></label>
<label>Пароль<input name="password" type="password" autocomplete="current-password" required></label>
<button class="submit" type="submit">Войти</button>
</form></body></html>"""
