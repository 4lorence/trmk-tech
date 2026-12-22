"""Нейтральная форма входа без навигации и внешних ресурсов."""

LOGIN_HTML = """<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Вход</title><link rel="icon" href="data:,">
<style>
*{box-sizing:border-box}
body{margin:0;min-height:100vh;min-height:100svh;display:grid;place-items:center;
background:#f5f7fa;color:#202936;font:16px system-ui,sans-serif;padding:16px}
form{width:min(100%,360px);padding:28px;background:#fff;border-radius:16px;
border:1px solid #dfe4eb;box-shadow:0 10px 40px #18283a0a;display:grid;gap:18px}
label{display:grid;gap:7px;font-size:14px}
input,button{width:100%;min-width:0;font:16px system-ui;padding:12px;border-radius:10px;border:1px solid #adb8c7}
button{color:white;background:#315edb;cursor:pointer;border:none;font-weight:600}
:focus-visible{outline:3px solid #4673d8;outline-offset:2px}
p{margin:0;color:#a62339;font-size:14px}
@media(prefers-color-scheme:dark){
body{background:#0c1118;color:#eef3fc}form{background:#141b25;border-color:#354252}
input{background:#131a24;border-color:#53637a;color:white}button{background:#dee6f2;color:#182636}p{color:#ffa5a5}}
@media(max-width:480px){form{padding:22px;gap:16px}input,button{min-height:48px}}
@media(prefers-reduced-motion:no-preference){button{transition:background .15s,scale .15s}button:active{scale:.98}}
</style></head>
<body><form action="/login" method="post">
__ERROR__
<label>Логин<input name="username" autocomplete="username" required autofocus></label>
<label>Пароль<input name="password" type="password" autocomplete="current-password" required></label>
<button class="submit" type="submit">Войти</button>
</form></body></html>"""
