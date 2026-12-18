"""Страница входа."""

LOGIN_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<title>Вход · Реестр закупок</title>
<script>__THEME_INIT__</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{
  min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;
  padding:20px;font-family:'Inter',system-ui,sans-serif;color:var(--text-primary);background:var(--bg-base);
  background-image:radial-gradient(1200px 600px at 10% -10%, var(--bg-g1), transparent 60%),
    radial-gradient(1000px 500px at 90% 0%, var(--bg-g2), transparent 60%);
  transition:background-color .25s var(--ease), color .25s var(--ease);
  position:relative;
}
.theme-fab{
  position:fixed;top:16px;right:16px;width:42px;height:42px;border-radius:11px;
  background:var(--hover-bg);border:1px solid var(--glass-border-strong);
  cursor:pointer;font-size:17px;display:flex;align-items:center;justify-content:center;
  color:var(--text-primary);transition:all .15s var(--ease);font-family:inherit;padding:0;
  z-index:100;
}
.theme-fab:hover{background:var(--hover-bg-strong);transform:scale(1.05)}
.theme-fab:active{transform:scale(.95)}
.card{
  width:100%;max-width:400px;padding:36px;border-radius:20px;
  background:var(--glass-bg);border:1px solid var(--glass-border-strong);
  backdrop-filter:blur(20px) saturate(150%);
  -webkit-backdrop-filter:blur(20px) saturate(150%);
  box-shadow:0 30px 80px -20px rgba(0,0,0,.4);
  position:relative;overflow:hidden;
  margin:auto; /* Гарантирует центрирование */
}
.card::before{
  content:'';position:absolute;top:0;left:0;right:0;height:1px;
  background:linear-gradient(90deg, transparent, rgba(99,102,241,.5), transparent);
}
.logo{
  width:48px;height:48px;border-radius:13px;
  background:linear-gradient(135deg,#6366f1,#8b5cf6);
  display:flex;align-items:center;justify-content:center;font-size:23px;
  margin-bottom:18px;color:#fff;
  box-shadow:0 12px 28px -8px rgba(99,102,241,.6), inset 0 1px 0 rgba(255,255,255,.2);
}
h1{font-size:18px;font-weight:700;margin-bottom:6px;letter-spacing:-.02em;color:var(--text-bright)}
.sub{font-size:12.5px;color:var(--text-secondary);margin-bottom:24px}
.err{
  background:rgba(239,68,68,.1);border:1px solid rgba(239,68,68,.3);
  color:#fca5a5;padding:11px 14px;border-radius:11px;font-size:12.5px;margin-bottom:18px;
}
[data-theme="light"] .err{color:#b91c1c}
label{display:block;font-size:12px;color:var(--text-secondary);margin-bottom:7px;font-weight:500}
input{
  width:100%;padding:12px 14px;border-radius:11px;font-size:13.5px;font-family:inherit;
  color:var(--text-primary);background:var(--input-bg);
  border:1px solid var(--input-border);outline:none;transition:all .15s var(--ease);
}
input:focus{
  border-color:var(--input-border-focus);
  box-shadow:0 0 0 4px rgba(99,102,241,.12);
}
.field{margin-bottom:16px}
button.submit{
  width:100%;padding:12px;border-radius:11px;border:none;cursor:pointer;
  font-family:inherit;font-size:13.5px;font-weight:600;color:#fff;
  background:linear-gradient(135deg,#6366f1,#8b5cf6);
  box-shadow:
    0 4px 16px -4px rgba(99,102,241,.5),
    0 1px 0 rgba(255,255,255,.2) inset;
  transition:all .15s var(--ease);
  -webkit-appearance:none;
}
button.submit:hover{filter:brightness(1.08);transform:translateY(-1px)}
button.submit:active{transform:translateY(0)}
.back{
  display:block;text-align:center;font-size:12px;color:var(--text-secondary);
  text-decoration:none;margin-top:18px;transition:color .15s var(--ease);
}
.back:hover{color:var(--text-primary)}

@media(max-width:480px){
  .card{padding:28px 22px}
  input{font-size:16px;padding:13px 15px} /* 16px защищает от зума на iOS */
  button.submit{padding:14px;font-size:14px}
}

/* ОЧЕНЬ ВАЖНО: этот блок должен быть ВНУТРИ тега <style> */
__DRAWER_CSS__
</style>
</head>
<body>
<script>__THEME_JS__</script>
<button class="theme-fab" onclick="toggleTheme()" title="Переключить тему">🎨</button>
<form method="POST" action="/login" class="card">
  <div class="logo">🔐</div>
  <h1>Вход в систему</h1>
  <p class="sub">Реестр закупок</p>
  __ERROR__
  <div class="field">
    <label>Логин</label>
    <input type="text" name="username" value="admin" required autocomplete="username" autofocus>
  </div>
  <div class="field">
    <label>Пароль</label>
    <input type="password" name="password" placeholder="••••••••" required autocomplete="current-password">
  </div>
  <button type="submit" class="submit">Войти</button>
  <a href="/" class="back">← Вернуться в реестр</a>
</form>
</body></html>"""
