"""Общая оболочка TRMK: навигация, темы и базовые компоненты."""
from hashlib import sha256
from pathlib import Path
from utils import _esc
from security import user_can

ICONS = {
    "menu": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 5h18M3 12h18M3 19h18"/></svg>',
    "trash": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M9 6V3h6v3m-9 0 1 15h10l1-15m-8 4v7m4-7v7"/></svg>',
    "link": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 14l4-4m-7 1-2 2a4 4 0 0 0 6 6l3-3m-4-8 3-3a4 4 0 0 1 6 6l-2 2"/></svg>',
    "video": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 5h12v14H3zM15 10l6-4v12l-6-4"/></svg>',
    "key": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4a5 5 0 1 1-1 8L5 20H2v-4l8-8a5 5 0 0 1 4-4M6 13l3 3m7-9h.1"/></svg>',
    "printer": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="3"/><path d="M7 17h10M12 7v5m-3 0h6m-4 3h2"/></svg>',
    "models": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"><path d="M12 2 3 7v10l9 5 9-5V7L12 2ZM3 7l9 5 9-5M12 12v10M8 16l-2-1v-3M16 16l2-1v-3"/></svg>',
    "unit": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 21V8l9-5 9 5v13H3ZM7 21V11h10v10M7 14h10M7 17h10"/></svg>',
    "stats": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20V10m8 10V4m8 16v-7"/></svg>',
    "edit": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m15 5 4 4M4 20l5-1L21 7l-4-4L5 15z"/></svg>',
    "arrow": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 18 18 6M6 6h12v12"/></svg>',
    "bell": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8a6 6 0 0 0-12 0c0 6-3 7-3 9h18c0-2-3-3-3-9M10 21h4"/></svg>',
    "plus": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5v14M5 12h14"/></svg>',
    "history": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11a9 9 0 1 1 2 7M3 4v7h6M12 7v5l3 2"/></svg>',
    "download": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/></svg>',
    "upload": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 15V3m-5 5 5-5 5 5M4 16v4h16v-4"/></svg>',
    "compact": '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16M4 12h10M4 19h16m-2-10 3 3-3 3"/></svg>',
    "home": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>',
    "search": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>',
    "registry": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="8" height="4" x="8" y="2" rx="1" ry="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M12 11h4"/><path d="M12 16h4"/><path d="M8 11h.01"/><path d="M8 16h.01"/></svg>',
    "warehouse": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/></svg>',
    "akb": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 7h1a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2h-2"/><path d="M6 7H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h1"/><path d="m11 7-3 5h4l-3 5"/><line x1="22" x2="22" y1="11" y2="13"/></svg>',
    "documents": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/></svg>',
    "tasks": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 11 12 14 22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>',
    "info": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>',
    "admin": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/></svg>',
    "logout": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" x2="9" y1="12" y2="12"/></svg>',
    "theme": '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/><circle cx="12" cy="12" r="4"/></svg>',
}

# Inline tokens are available immediately, also for the isolated kiosk and login.
DESIGN_TOKENS = (Path(__file__).resolve().parents[1] / "static" / "design-tokens.css").read_text(encoding="utf-8")
DRAWER_CSS = DESIGN_TOKENS + r"""
html { background: var(--bg-base); scroll-behavior: smooth; }
body { font-family: var(--font-sans); color: var(--text-primary); background-color: var(--bg-base); transition: background-color 0.3s var(--ease), color 0.3s var(--ease); padding-bottom: 70px; -webkit-font-smoothing: antialiased; -moz-osx-font-smoothing: grayscale; }
@media(min-width: 761px) { body { padding-bottom: 20px; } }

::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--surface-2); border-radius: 4px; }
::-webkit-scrollbar-thumb:hover { background: var(--text-muted); }

.tabular { font-variant-numeric: tabular-nums; font-feature-settings: "tnum"; font-family: var(--font-mono); }
.glass { background: rgba(17, 17, 19, 0.7); backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px); border: 1px solid var(--border-color); border-radius: var(--radius-lg); box-shadow: var(--shadow-md); }
[data-theme="light"] .glass { background: rgba(255, 255, 255, 0.85); }

@keyframes shimmer { 0% { background-position: -200% 0; } 100% { background-position: 200% 0; } }
.skeleton { background: linear-gradient(90deg, var(--surface-1) 25%, var(--surface-2) 50%, var(--surface-1) 75%); background-size: 200% 100%; animation: shimmer 2s infinite linear; border-radius: var(--radius-sm); }
.skeleton-text { height: 14px; margin-bottom: 8px; border-radius: 4px; }
.skeleton-title { height: 20px; margin-bottom: 12px; width: 50%; border-radius: 4px; }
.skeleton-card { padding: 16px; border: 1px solid var(--border-color); border-radius: var(--radius-md); margin-bottom: 12px; }
.skeleton-row { height: 48px; margin-bottom: 2px; border-radius: 0; }

.burger { background: transparent; border: 1px solid var(--border-color); border-radius: var(--radius-sm); width: 36px; height: 36px; display: flex; align-items: center; justify-content: center; cursor: pointer; color: var(--text-primary); font-size: 16px; transition: var(--transition); flex-shrink: 0; padding: 0; }
.burger:hover { background: var(--surface-2); border-color: var(--border-focus); }

.drawer { position: fixed; top: 0; left: 0; bottom: 0; width: 280px; max-width: 86vw; background: rgba(17, 17, 19, 0.95); backdrop-filter: blur(20px); border-right: 1px solid var(--border-color); transform: translateX(-100%); transition: transform 0.4s var(--ease); z-index: 80; display: flex; flex-direction: column; box-shadow: var(--shadow-lg); }
[data-theme="light"] .drawer { background: rgba(255, 255, 255, 0.95); }
body.drawer-open .drawer { transform: translateX(0); }
.drawer-overlay { position: fixed; inset: 0; background: rgba(0,0,0,0.5); backdrop-filter: blur(4px); opacity: 0; pointer-events: none; transition: opacity 0.3s var(--ease); z-index: 70; }
body.drawer-open .drawer-overlay { opacity: 1; pointer-events: auto; }

.drawer-head { display: flex; align-items: center; gap: 12px; padding: 24px 20px 20px; border-bottom: 1px solid var(--border-color); }
.drawer-logo { width: 38px; height: 38px; border-radius: var(--radius-md); background: var(--text-primary); color: var(--bg-base); display: flex; align-items: center; justify-content: center; font-size: 18px; flex-shrink: 0; box-shadow: var(--shadow-sm); }
.drawer-title { font-size: 15px; font-weight: 600; color: var(--text-primary); letter-spacing: -0.02em; }
.drawer-sub { font-size: 11px; color: var(--text-secondary); margin-top: 2px; }
.drawer-close { margin-left: auto; background: transparent; border: none; color: var(--text-secondary); font-size: 18px; cursor: pointer; padding: 4px; transition: var(--transition); border-radius: var(--radius-sm); }
.drawer-close:hover { color: var(--text-primary); background: var(--surface-2); }

.drawer-nav { padding: 16px 12px; display: flex; flex-direction: column; gap: 4px; flex: 1; overflow-y: auto; }
.drawer-group { padding: 16px 12px 8px; font-size: 10px; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.08em; }
.drawer-link { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: var(--radius-sm); color: var(--text-secondary); text-decoration: none; font-size: 13.5px; font-weight: 500; transition: var(--transition); border: none; background: transparent; cursor: pointer; position: relative; }
.drawer-link:hover { background: var(--surface-1); color: var(--text-primary); }
.drawer-link.active { background: var(--surface-2); color: var(--text-primary); font-weight: 600; }
.drawer-link.active::before { content: ''; position: absolute; left: 0; top: 10px; bottom: 10px; width: 3px; background: var(--accent); border-radius: 0 4px 4px 0; box-shadow: 0 0 8px var(--accent-glow); }
.drawer-icon { width: 18px; display: flex; justify-content: center; opacity: 0.7; }
.drawer-link.active .drawer-icon { opacity: 1; color: var(--accent); }

.drawer-divider { height: 1px; background: var(--border-color); margin: 12px 12px; }
.drawer-theme-btn { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: var(--radius-sm); color: var(--text-secondary); font-size: 13.5px; font-weight: 500; background: transparent; border: none; cursor: pointer; transition: var(--transition); }
.drawer-theme-btn:hover { background: var(--surface-1); color: var(--text-primary); }

.drawer-foot { padding: 16px; padding-bottom: calc(16px + env(safe-area-inset-bottom, 0px)); border-top: 1px solid var(--border-color); background: var(--surface-1); }
.drawer-user-name { font-size: 13px; font-weight: 600; color: var(--text-primary); margin-bottom: 12px; display: flex; align-items: center; gap: 8px; }
.drawer-admin-btn { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; padding: 10px; border-radius: var(--radius-sm); font-size: 13px; font-weight: 600; text-decoration: none; transition: var(--transition); background: var(--text-primary); color: var(--bg-base); border: 1px solid transparent; }
.drawer-admin-btn:hover { opacity: 0.9; transform: translateY(-1px); }
.drawer-admin-btn.logout { background: transparent; color: var(--danger); border-color: var(--border-color); }
.drawer-admin-btn.logout:hover { background: var(--danger-glow); border-color: rgba(239,68,68,0.3); }

.bottom-nav { display: none; position: fixed; bottom: 0; left: 0; right: 0; background: rgba(9,9,11,0.8); backdrop-filter: blur(20px); border-top: 1px solid var(--border-color); z-index: 60; padding-bottom: env(safe-area-inset-bottom, 0px); }
[data-theme="light"] .bottom-nav { background: rgba(255,255,255,0.85); }
@media(max-width: 760px) {
  .bottom-nav { display: flex; justify-content: space-around; align-items: center; height: 64px; }
  .bottom-nav-item { display: flex; flex-direction: column; align-items: center; justify-content: center; text-decoration: none; color: var(--text-secondary); font-size: 10px; font-weight: 500; flex: 1; height: 100%; gap: 4px; transition: var(--transition); }
  .bottom-nav-item.active { color: var(--accent); font-weight: 600; }
  .bottom-nav-icon { display: flex; justify-content: center; }
}

.btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 8px 14px; border-radius: var(--radius-sm); font-size: 13px; font-weight: 500; font-family: inherit; cursor: pointer; text-decoration: none; border: 1px solid transparent; transition: var(--transition); white-space: nowrap; outline: none; }
.btn:active { transform: scale(0.97); }
.btn-primary { background: var(--primary); color: var(--primary-ink); border: 1px solid rgba(255,255,255,0.1); box-shadow: 0 4px 12px -2px var(--accent-glow), inset 0 1px 0 rgba(255,255,255,0.2); }
.btn-primary:hover { filter: brightness(1.1); box-shadow: 0 6px 16px -2px var(--accent-glow), inset 0 1px 0 rgba(255,255,255,0.2); transform: translateY(-1px); }
.btn-ghost { background: var(--surface-1); color: var(--text-primary); border-color: var(--border-color); }
.btn-ghost:hover { background: var(--surface-2); border-color: var(--border-focus); }
.btn-danger { background: transparent; color: var(--danger); border-color: rgba(239,68,68,0.3); }
.btn-danger:hover { background: var(--danger-glow); }
.btn-sm { padding: 4px 10px; font-size: 11.5px; border-radius: 6px; }

.input, .select, .search { width: 100%; background: var(--surface-0); border: 1px solid var(--border-color); color: var(--text-primary); border-radius: var(--radius-sm); padding: 9px 12px; font-size: 13px; font-family: inherit; outline: none; transition: var(--transition); box-shadow: inset 0 1px 2px rgba(0,0,0,0.05); }
.input:focus, .select:focus, .search:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-glow); }
.select { appearance: none; cursor: pointer; background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%23a1a1aa' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'/%3E%3C/svg%3E"); background-repeat: no-repeat; background-position: right 10px center; padding-right: 28px; }

.chip { display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px; border-radius: var(--radius-full); font-size: 11px; font-weight: 600; border: 1px solid transparent; letter-spacing: 0.02em; }
.chip-low { background: var(--surface-1); color: var(--text-secondary); border-color: var(--border-color); }
.chip-med { --tone: var(--accent); }
.chip-high { --tone: var(--warning); }
.chip-crit { --tone: var(--danger); }
.chip-med, .chip-high, .chip-crit {
  color: var(--tone);
  background: color-mix(in srgb, currentColor 8%, transparent);
  border-color: color-mix(in srgb, currentColor 24%, transparent);
}

input[type="checkbox"] { appearance: auto; accent-color: var(--primary); width: 18px; height: 18px; border: 1.5px solid var(--text-muted); border-radius: 4px; cursor: pointer; position: relative; transition: var(--transition); background: var(--surface-0); flex-shrink: 0; margin: 0; }
input[type="checkbox"]:checked { accent-color: var(--primary); }


.fab { position: fixed; bottom: calc(80px + env(safe-area-inset-bottom, 0px)); right: 20px; width: 56px; height: 56px; border-radius: 20px; background: var(--text-primary); color: var(--bg-base); display: flex; align-items: center; justify-content: center; font-size: 24px; box-shadow: var(--shadow-lg), inset 0 1px 0 rgba(255,255,255,0.2); cursor: pointer; z-index: 50; transition: all 0.3s cubic-bezier(0.34, 1.56, 0.64, 1); border: none; outline: none; }
@media(min-width: 761px) { .fab { bottom: 24px; right: 24px; } }
.fab:hover { transform: translateY(-4px) scale(1.05); box-shadow: 0 16px 40px -8px rgba(0,0,0,0.6); }
.fab:active { transform: scale(0.95); }

.toasts { position: fixed; top: 16px; right: 16px; z-index: 200; display: flex; flex-direction: column; gap: 8px; pointer-events: none; }
.toast { background: rgba(17, 17, 19, 0.9); backdrop-filter: blur(12px); border: 1px solid var(--border-color); color: var(--text-primary); padding: 12px 16px; border-radius: var(--radius-md); font-size: 13px; font-weight: 500; min-width: 280px; max-width: 340px; box-shadow: var(--shadow-lg); transform: translateY(-20px) scale(0.95); opacity: 0; transition: all 0.4s var(--ease); pointer-events: auto; display: flex; align-items: flex-start; gap: 10px; position: relative; overflow: hidden; }
[data-theme="light"] .toast { background: rgba(255, 255, 255, 0.95); }
.toast.show { transform: translateY(0) scale(1); opacity: 1; }
.toast.success { border-left: 3px solid var(--success); }
.toast.error { border-left: 3px solid var(--danger); }
.toast.info { border-left: 3px solid var(--accent); }
.toast-progress { position: absolute; bottom: 0; left: 0; height: 2px; background: currentColor; opacity: 0.3; width: 100%; transform-origin: left; animation: toastProgress 3.2s linear forwards; }
@keyframes toastProgress { from { transform: scaleX(1); } to { transform: scaleX(0); } }
.toast-close { margin-left: auto; background: transparent; border: none; color: var(--text-muted); font-size: 16px; cursor: pointer; padding: 0 0 0 8px; line-height: 1; transition: var(--transition); }
.toast-close:hover { color: var(--text-primary); }

.modal-overlay { display: none; position: fixed; inset: 0; background: rgba(0,0,0,0.6); backdrop-filter: blur(8px); z-index: 150; align-items: center; justify-content: center; padding: 20px; }
.modal-overlay.show { display: flex; }
.modal { width: 100%; max-width: 480px; padding: 24px; border-radius: var(--radius-lg); background: rgba(17, 17, 19, 0.95); backdrop-filter: blur(20px); border: 1px solid var(--border-color); box-shadow: var(--shadow-lg); animation: modalIn 0.3s cubic-bezier(0.16, 1, 0.3, 1); }
[data-theme="light"] .modal { background: rgba(255,255,255,0.95); }
@keyframes modalIn { from { opacity: 0; transform: scale(0.95) translateY(20px); } to { opacity: 1; transform: scale(1) translateY(0); } }
.modal h3 { font-size: 18px; font-weight: 600; color: var(--text-primary); margin-bottom: 20px; letter-spacing: -0.02em; }
.modal-field { margin-bottom: 16px; }
.modal-field label { display: block; font-size: 12px; color: var(--text-secondary); margin-bottom: 8px; font-weight: 500; }
.modal-btns { display: flex; gap: 12px; justify-content: flex-end; margin-top: 24px; }
.modal-row-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }

.search-modal-content { max-width: 600px; padding: 0; overflow: hidden; align-items: flex-start; margin-top: 10vh; border: 1px solid var(--border-focus); }
.search-header { padding: 16px; border-bottom: 1px solid var(--border-color); display: flex; align-items: center; gap: 12px; }
.search-header input { border: none; background: transparent; font-size: 18px; outline: none; color: var(--text-primary); width: 100%; font-family: inherit; }
.search-results { max-height: 400px; overflow-y: auto; padding: 8px; }
.search-result-item { display: flex; justify-content: space-between; align-items: center; padding: 12px; text-decoration: none; border-radius: var(--radius-sm); transition: var(--transition); color: var(--text-primary); }
.search-result-item:hover { background: var(--surface-1); }

@media(max-width: 760px) {
  .toast { min-width: auto; width: 100%; }
  .modal { padding: 20px; }
  .modal-btns { flex-direction: column-reverse; }
  .modal-btns .btn { width: 100%; justify-content: center; min-height: 44px; }
  .modal-row-2 { grid-template-columns: 1fr; }
}
"""

THEME_INIT_SCRIPT = "(function(){try{var t=localStorage.getItem('theme')||'dark';document.documentElement.dataset.theme=t==='auto'?(matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'):t;}catch(e){}})();"
THEME_JS = ""
DRAWER_JS = ""

MARK = '<svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true"><rect width="36" height="36" rx="10" fill="#42e5c4"/><path d="M7 9h24l-3 5H17l-7 13H5l7-13H5zM21 17h6l-6 10h-6z" fill="#102238"/></svg>'

def install_head(kiosk=False):
    manifest = 'kiosk.webmanifest' if kiosk else 'manifest.json'
    app = 'kiosk' if kiosk else 'tech'
    return f"""
<link rel="manifest" href="/static/{manifest}?v=23">
<link rel="icon" type="image/png" href="/pwa/{app}-192.png">
<link rel="apple-touch-icon" href="/pwa/{app}-192.png">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
""" + INSTALL_SCRIPT


INSTALL_SCRIPT = """
<script>
(() => {
  let promptEvent;
  const button = () => document.getElementById('installApp');
  const ready = () => {
    if (button()) button().hidden = !promptEvent || matchMedia('(display-mode: standalone)').matches;
  };
  window.addEventListener('beforeinstallprompt', event => {
    event.preventDefault();
    promptEvent = event;
    ready();
  });
  window.addEventListener('appinstalled', () => { promptEvent = null; ready(); });
  document.addEventListener('DOMContentLoaded', () => {
    ready();
    button()?.addEventListener('click', async () => {
      if (!promptEvent) return;
      const event = promptEvent;
      promptEvent = null;
      ready();
      try { await event.prompt(); }
      catch { alert('Откройте меню Chrome и выберите установку приложения.'); }
    });
  });
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js', {scope:'/'}).then(async () => {
      const old = await navigator.serviceWorker.getRegistration('/static/');
      if (old?.active?.scriptURL === location.origin + '/static/sw.js') await old.unregister();
    }).catch(console.error);
  }
})();
</script>
<style>#installApp[hidden]{display:none!important}</style>
"""


STATIC = Path(__file__).resolve().parents[1] / "static"
MOBILE_START = (STATIC / "js" / "mobile-start.js").read_text(encoding="utf-8")

# Только общие ресурсы оболочки. Новое содержимое получает новый URL при запуске.
UI_ASSETS = {
    "/static/" + name: "v=" + sha256((STATIC / name).read_bytes()).hexdigest()[:16]
    for name in (
        "fonts/fonts.css", "workspace.css", "mobile.css", "design-system.css",
        "notifications.css", "mobile-glass.css", "js/workspace.js", "js/app.js",
        "js/activity.js", "js/notifications.js", "js/mobile-glass.js", "js/sheets.js", "interaction.css",
        "desktop.css", "js/desktop.js",
    )
}


# Подсказка браузеру при касании разрешённой ссылки. Только стили, без данных страницы.
SECTION_CSS = {
    'dashboard': 'overview', 'registry': 'registry', 'tech_warehouse': 'stock',
    'warehouse': 'stock', 'akb': 'akb', 'documents': 'documents',
    'models': 'models', 'printers': 'printers', 'admin': 'admin',
}
STYLE_VERSIONS = {
    "/static/" + name + ".css": "v=" + sha256((STATIC / (name + ".css")).read_bytes()).hexdigest()[:16]
    for name in set(SECTION_CSS.values())
}
CACHED_ASSETS = {**UI_ASSETS, **STYLE_VERSIONS}


def _asset_tag(path: str, version: str) -> str:
    if path.endswith(".css"):
        media = ' media="screen"' if path.endswith("/mobile-glass.css") else ""
        if path.endswith("/desktop.css"):
            media = ' media="screen and (min-width:1100px)"'
        return f'<link rel="stylesheet" href="{path}?{version}"{media}>\n'
    # workUI нужен в том числе встроенным скриптам шаблонов.
    defer = "" if path.endswith("/workspace.js") else " defer"
    return f'<script src="{path}?{version}"{defer}></script>\n'


PWA_HEAD = install_head() + """
<script>try { if(localStorage.getItem('compactRail')==='1')document.documentElement.classList.add('compact-rail'); else if (localStorage.getItem('autoRail') === '1') document.documentElement.classList.add('auto-rail'); } catch {}</script>
""" + "".join(_asset_tag(path, version) for path, version in UI_ASSETS.items()) + """
<script>
  window.addEventListener('pageshow', event => { if (event.persisted) location.reload(); });
</script>
"""

# Диалог сразу в разметке, чтобы ферма отслеживала открытие и закрытие
# так же, как у других окон, и сразу возобновляла предпросмотр камер.
GLASS_SETTINGS_HTML = """
<dialog id="glassSettings" aria-labelledby="glassTitle">
  <h2 id="glassTitle">Оформление</h2>
  <fieldset><legend>Вид панелей на этом устройстве</legend>
    <label><input type="radio" name="material" value="liquid">Жидкое стекло</label>
    <label><input type="radio" name="material" value="matte">Матовое стекло</label>
    <label><input type="radio" name="material" value="classic">Классический</label>
  </fieldset>
  <label><input type="checkbox" name="motion">Плавные переходы</label>
  <p role="status"></p><button type="button" class="btn btn-primary">Готово</button>
</dialog>
"""

SEARCH_MODAL_HTML = """
<div id="searchModal" class="modal-overlay" onclick="if(event.target===this)closeSearch()">
  <div class="modal search-modal-content" role="dialog" aria-modal="true" aria-label="Поиск по сайту">
    <div class="search-header">
      <label class="find-field">""" + ICONS['search'] + """
        <input type="search" enterkeyhint="search" id="globalSearchInput" aria-label="Поиск по сайту" placeholder="Поиск по сайту" autocomplete="off">
      </label>
      <button type="button" class="search-cancel" aria-label="Закрыть поиск" onclick="closeSearch()">Отмена</button>
    </div>
    <div class="find-filters">
      <select id="searchScopes" aria-label="Где искать"></select>
      <a class="search-all" hidden>Все результаты →</a>
    </div>
    <nav id="quickSections" aria-label="Быстрый переход" hidden></nav>
    <div class="search-results" id="searchResults" aria-live="polite"></div>
  </div>
</div>
"""

def inject_pwa(html: str) -> str:
    # Avoid duplicate aria-label on templates that already name the burger.
    import re
    def menu_button(match):
        tag = match.group(1)
        for key, value in (("aria-label", "Меню"), ("aria-controls", "drawer"), ("aria-expanded", "false")):
            if key + "=" not in tag:
                tag += f' {key}="{value}"'
        return tag + ">" + ICONS["menu"]
    html = re.sub(r'(<button[^>]*onclick="toggleDrawer\(\)"[^>]*)>☰', menu_button, html)
    # Сканируем только заголовок, даже когда запрошена вся таблица склада.
    head, sep, body = html.partition("</head>")
    for path, version in STYLE_VERSIONS.items():
        head = head.replace(f'href="{path}"', f'href="{path}?{version}"', 1)
    html = head + PWA_HEAD + sep + body
    html = html.replace("</body>", SEARCH_MODAL_HTML + GLASS_SETTINGS_HTML + "</body>")
    return html

def build_drawer(current_user, active_page: str = "main") -> str:
    is_admin = bool(current_user and current_user.get("role") == "admin")
    is_auth = bool(current_user)

    if current_user:
        btn = f'<a href="/logout" class="drawer-admin-btn logout">{ICONS["logout"]} <span>Выйти</span></a>'
    else: btn = '<a href="/login" class="drawer-admin-btn">Войти</a>'

    links = ""
    if is_auth:
        links += '<div class="drawer-group">Основное</div>'
        if user_can(current_user, "menu.dashboard"):
            links += f'<a href="/" class="drawer-link {"active" if active_page == "dashboard" else ""}" aria-label="Главная" title="Главная"><span class="drawer-icon">{ICONS["home"]}</span><span>Главная</span></a>'
        links += f'<button class="drawer-link {"active" if active_page == "search" else ""}" aria-label="Поиск по сайту" title="Поиск по сайту" onclick="openSearch()"><span class="drawer-icon">{ICONS["search"]}</span><span>Поиск <kbd>Ctrl K</kbd></span></button>'
        links += f'<button type="button" class="drawer-link notice-trigger" data-notice-open aria-label="Уведомления" title="Уведомления"><span class="drawer-icon">{ICONS["bell"]}<b class="notice-badge" hidden></b></span><span>Уведомления</span></button>'
        links += '<div class="drawer-group">Учёт</div>'
    
    if not is_auth:
        links += '<div class="drawer-group">Реестр</div>'

    if user_can(current_user, "menu.registry"):
        links += f'<a href="/registry" class="drawer-link {"active" if active_page == "registry" else ""}" aria-label="Закупки" title="Закупки"><span class="drawer-icon">{ICONS["registry"]}</span><span>Закупки</span></a>'

    if is_auth:
        if user_can(current_user, "menu.warehouse"):
            links += f'<a href="/uchet/warehouse" class="drawer-link {"active" if active_page == "warehouse" else ""}" aria-label="Склад" title="Склад"><span class="drawer-icon">{ICONS["unit"]}</span><span>Склад</span></a>'
        if user_can(current_user, "menu.tech_warehouse"):
            links += f'<a href="/uchet/tech-warehouse" class="drawer-link {"active" if active_page == "tech_warehouse" else ""}" aria-label="Склад ТЭЧ" title="Склад ТЭЧ"><span class="drawer-icon">{ICONS["warehouse"]}</span><span>Склад ТЭЧ</span></a>'
        if user_can(current_user, "menu.akb"):
            links += f'<a href="/uchet/akb" class="drawer-link {"active" if active_page == "akb" else ""}" aria-label="АКБ" title="АКБ"><span class="drawer-icon">{ICONS["akb"]}</span><span>АКБ</span></a>'
        if user_can(current_user, "menu.documents"):
            links += f'<a href="/documents" class="drawer-link {"active" if active_page == "documents" else ""}" aria-label="Документы" title="Документы"><span class="drawer-icon">{ICONS["documents"]}</span><span>Документы</span></a>'
        if user_can(current_user, "menu.models"):
            links += f'<a href="/models" class="drawer-link {"active" if active_page == "models" else ""}" aria-label="3D-модели" title="3D-модели"><span class="drawer-icon">{ICONS["models"]}</span><span>3D-модели</span></a>'
        if user_can(current_user, "menu.printers"):
            links += f'<a href="/printers" class="drawer-link {"active" if active_page == "printers" else ""}" aria-label="Ферма 3D-печати" title="Ферма 3D-печати"><span class="drawer-icon">{ICONS["printer"]}</span><span>Ферма 3D-печати</span></a>'
        if user_can(current_user, "menu.tasks"):
            links += f'<a href="/tasks" class="drawer-link {"active" if active_page == "tasks" else ""}" aria-label="Задачи" title="Задачи"><span class="drawer-icon">{ICONS["tasks"]}</span><span>Задачи</span></a>'
        if user_can(current_user, "menu.info"):
            links += f'<a href="/info" class="drawer-link {"active" if active_page == "info" else ""}" aria-label="База знаний" title="База знаний"><span class="drawer-icon">{ICONS["info"]}</span><span>База знаний</span></a>'

    if is_admin:
        links += '<div class="drawer-group">Администрирование</div>'
        links += f'<a href="/admin" class="drawer-link {"active" if active_page == "admin" else ""}" aria-label="Админ-панель" title="Админ-панель"><span class="drawer-icon">{ICONS["admin"]}</span><span>Админ-панель</span></a>'

    links += '<div class="drawer-divider"></div>'
    links += f"""<button class="drawer-theme-btn" id="installApp" hidden title="Установить TRMK TECH">
        <span class="drawer-icon">{ICONS['download']}</span><span>Установить</span></button>
        <button class="drawer-theme-btn" onclick="toggleTheme()" title="Сменить тему">
        <span class="drawer-icon">{ICONS['theme']}</span><span id="themeLabel">Тёмная тема</span></button>
        <button class="drawer-theme-btn rail-compact"><span class="drawer-icon">{ICONS['compact']}</span>
        <span>Компактное меню</span></button>"""

    user_block = ""
    if current_user:
        avatar = f'<b class="avatar">{_esc(current_user["username"][:1].upper())}</b>'
        if current_user.get("has_avatar"):
            avatar = '<img class="avatar" alt="" src="/api/profile/photo">'
        user_block = f'<div class="drawer-user-name">{avatar} <span>{_esc(current_user["username"])}</span></div>'

    account = int((current_user or {}).get("id") or 0)
    create_unit = user_can(current_user, "menu.warehouse") and user_can(current_user, "warehouse.create")
    create_tech = user_can(current_user, "menu.tech_warehouse") and user_can(current_user, "tech_warehouse.edit")
    draw = f"""
    <script data-account="{account}">{MOBILE_START}</script>
    <button class="rail-edge" aria-label="Открыть меню" aria-controls="drawer" aria-expanded="false"><span>›</span></button>
    <aside class="drawer" id="drawer" data-account="{account}" data-area="{active_page}" aria-label="Навигация"
           {"data-create-unit" if create_unit else ""} {"data-create-tech" if create_tech else ""}>
      <div class="drawer-head">
        {MARK}
        <div class="drawer-title">TRMK<span>TECH</span></div>
        <button class="rail-pin" aria-label="Скрыть меню" title="Скрыть меню">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
            <rect x="2" y="4" width="20" height="16" rx="3"/><path d="M9 4v16M17 9l-3 3 3 3"/>
          </svg>
        </button>
        <button aria-label="Закрыть меню" class="drawer-close" onclick="toggleDrawer()">✕</button>
      </div>
      <nav class="drawer-nav">{links}</nav>
      <div class="drawer-foot">{user_block}{btn}</div>
    </aside>
    <div class="drawer-overlay" onclick="toggleDrawer()"></div>
    """

    shortcuts = [
        ("dashboard", "/", "home", "Главная"),
        ("registry", "/registry", "registry", "Закупки"),
        ("tech_warehouse", "/uchet/tech-warehouse", "warehouse", "ТЭЧ"),
        ("tasks", "/tasks", "tasks", "Задачи"),
        ("warehouse", "/uchet/warehouse", "unit", "Склад"),
        ("akb", "/uchet/akb", "akb", "АКБ"),
        ("documents", "/documents", "documents", "Документы"),
        ("models", "/models", "models", "3D-модели"),
        ("info", "/info", "info", "Знания"),
    ]
    allowed = [row for row in shortcuts if user_can(current_user, "menu." + row[0])][:4]
    bottom = ""
    slot = len(allowed)  # «Ещё» для разделов вне первых четырёх.
    for index, (section, href, icon, label) in enumerate(allowed):
        if section == active_page:
            slot = index
        active = "active" if section == active_page else ""
        bottom += f'<a href="{href}" class="bottom-nav-item {active}"><span class="bottom-nav-icon">{ICONS[icon]}</span>{label}</a>'
    more = "active" if slot == len(allowed) else ""
    for section, href in [(key, url) for key, url, *_ in shortcuts] + [('printers','/printers'), ('admin','/admin')]:
        if section not in SECTION_CSS:
            continue
        path = "/static/" + SECTION_CSS[section] + ".css"
        anchor = f'<a href="{href}"'
        hint = f'{anchor} data-style="{path}?{STYLE_VERSIONS[path]}"'
        draw = draw.replace(anchor, hint)
        bottom = bottom.replace(anchor, hint)
    draw = draw.replace('class="drawer-link active"', 'class="drawer-link active" aria-current="page"')
    bottom = bottom.replace('class="bottom-nav-item active"', 'class="bottom-nav-item active" aria-current="page"')
    return draw + f"""<nav class="bottom-nav" aria-label="Быстрый доступ" style="--slots:{len(allowed) + 1};--slot:{slot}">
        {bottom}<button class="bottom-nav-item {more}" aria-controls="drawer" aria-expanded="false" onclick="toggleDrawer()"><span class="bottom-nav-icon">•••</span>Ещё<b class="notice-badge" hidden></b></button>
    </nav><script>window.trmkMobile?.dockBadge()</script>
    <div class="section-start" aria-hidden="true"></div>
    <script>
      if (window.trmkMobile?.mobile.matches) {{
        const start = document.currentScript.previousElementSibling;
        start.textContent = document.querySelector('#drawer .drawer-link.active')?.title || document.title;
      }}
    </script>"""
