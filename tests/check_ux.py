"""UX contract on real routes and a temporary database; never uses live data."""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def run():
    from app import app
    from config import DB_NAME
    from security import pwd_context

    client = TestClient(app, follow_redirects=False)
    with sqlite3.connect(DB_NAME) as db:
        password = pwd_context.hash('test-only')
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (password,))
        db.execute("INSERT INTO users(username,password_hash,permissions) VALUES('Reader',?,'[\"menu.tasks\"]')",(password,))
        db.execute("INSERT INTO users(username,password_hash,permissions) VALUES('Terminal',?,'[\"kiosk\"]')",(password,))
        db.execute("INSERT INTO tasks(title,created_by,assigned_to,status) VALUES('Первая задача','admin','admin','progress')")
        db.execute("INSERT INTO tasks(title,created_by,assigned_to,status) VALUES('Вторая задача','admin','admin','todo')")
        db.execute("INSERT INTO info_articles(title,content,author,created_at,updated_at) VALUES('Исходная статья','Существующий текст','admin','2026-01-01','2026-01-01')")
        root_article = db.execute("SELECT id FROM info_articles WHERE title='Исходная статья'").fetchone()[0]
        task_id = db.execute("SELECT id FROM tasks WHERE title='Первая задача'").fetchone()[0]
    assert client.post('/login',data=dict(username='admin',password='test-only')).status_code==303
    requests=[]

    def serve(route):
        req=route.request
        url=urlsplit(req.url)
        if url.hostname!='ux.test':
            return route.abort()
        if url.path.startswith('/static/'):
            return route.fulfill(path=ROOT / url.path.lstrip('/'))
        requests.append((req.method,url.path))
        response=client.request(req.method,url.path+'?'+url.query,content=req.post_data_buffer,
                                headers={'content-type':req.headers.get('content-type','')})
        route.fulfill(status=response.status_code,content_type=response.headers.get('content-type'),
                      body=response.content,headers=dict(response.headers))

    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        context=browser.new_context(viewport=dict(width=1366,height=768));page=context.new_page()
        page.set_default_timeout(5000)
        page.route('**/*',serve)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        base='http://ux.test'
        page.goto(base+'/tasks')
        page.wait_for_selector('.task-card:visible')
        page.get_by_role('radio', name='В работе', exact=True).check()
        assert page.input_value('#taskFilter') == 'progress'
        assert page.locator('.task-card:visible').count()==1
        assert '1 из 2' in page.inner_text('#taskCount')
        page.fill('#taskSearch','Первая')
        assert page.locator('#taskSearch[data-filter-active]').count()==1
        page.goto(base+'/')
        page.goto(base+'/tasks')
        page.wait_for_selector('.task-card:visible')
        assert page.input_value('#taskSearch')=='Первая' and page.input_value('#taskFilter')=='progress'
        page.click('#taskReset')
        assert page.locator('.task-card:visible').count()==2
        page.click('.undo-filter .toast-btn')
        assert page.input_value('#taskFilter')=='progress'
        page.wait_for_function("Object.keys(localStorage).some(k=>k.endsWith('/tasks')&&JSON.parse(localStorage[k]).taskFilter==='progress')")
        # A new tab keeps display preferences, not another tab's search query or editor text.
        other=page.context.new_page()
        other.route('**/*',serve)
        other.goto(base+'/tasks')
        other.wait_for_selector('.task-card:visible')
        assert other.input_value('#taskSearch')==''
        assert other.input_value('#taskFilter')=='progress'
        other.close()
        page.click('#taskReset')
        page.click('.fab')
        page.fill('#taskTitle','Не сохранённая задача')
        page.click('#taskModal .btn-ghost')
        page.wait_for_selector('#workConfirm[open]')
        page.click('#workConfirm [value=cancel]')
        assert page.input_value('#taskTitle')=='Не сохранённая задача'
        page.click('#taskModal .btn-ghost')
        page.click('#workAccept')
        page.wait_for_selector('#taskModal',state='hidden')
        page.click('.fab')
        page.fill('#taskTitle','Единственная новая задача')
        page.evaluate("submitTask();submitTask()")
        page.wait_for_selector('#taskModal',state='hidden')
        page.wait_for_selector('.task-card:has-text("Единственная новая задача")')
        assert requests.count(('POST','/api/tasks'))==1
        field='textarea[data-task-note="'+str(task_id)+'"]'
        page.fill(field,'Сохранённое примечание')
        page.locator(field).blur()
        page.wait_for_function("(sel)=>document.querySelector(sel)?.dataset.saved==='Сохранённое примечание'",arg=field)
        page.locator('[data-task-id="'+str(task_id)+'"] button.status-done').click()
        page.wait_for_selector('[data-task-id="'+str(task_id)+'"][data-status=done]')
        assert page.input_value(field)=='Сохранённое примечание'
        page.goto(base+'/info')
        page.wait_for_selector('.sidebar-link')
        page.click('.sidebar-link')
        page.wait_for_selector('.article-title')
        page.evaluate('openEditor('+str(root_article)+')')
        page.wait_for_selector('#editContent')
        assert page.input_value('#editContent')=='Существующий текст'
        page.fill('#editTitle','Исправленное название')
        page.click('#tab-videos')
        page.wait_for_selector('#workConfirm[open]')
        page.click('#workConfirm [value=cancel]')
        assert page.input_value('#editContent')=='Существующий текст'
        page.evaluate('saveArticle('+str(root_article)+');saveArticle('+str(root_article)+')')
        page.wait_for_selector('.article-title:has-text("Исправленное название")')
        assert requests.count(('PATCH','/api/info/articles/'+str(root_article)))==1
        page.goto(base+'/')
        page.goto(base+'/info')
        page.wait_for_selector('.article-title:has-text("Исправленное название")')
        page.goto(base+'/documents')
        page.wait_for_selector('#emptyDoc',state='attached')
        page.fill('#docSearch','Несуществующая строка')
        page.click('#docReset')
        assert page.input_value('#docSearch')==''
        page.click('.undo-filter .toast-btn')
        assert page.input_value('#docSearch')=='Несуществующая строка'
        page.set_viewport_size(dict(width=320,height=568))
        page.goto(base+'/tasks')
        page.wait_for_selector('.task-card:visible')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        assert not errors,errors
        client.get('/logout')
        assert client.post('/login',data=dict(username='Reader',password='test-only')).status_code==303
        page.goto(base+'/tasks')
        assert page.input_value('#taskSearch')=='' and page.input_value('#taskFilter')==''
        client.get('/logout')
        assert client.post('/login',data=dict(username='Terminal',password='test-only')).headers['location']=='/kiosk'
        page.goto(base+'/kiosk')
        page.fill('#searchInput','несуществующая позиция')
        page.click('#resetFilters')
        assert page.input_value('#searchInput')==''
        browser.close()
    with sqlite3.connect(DB_NAME) as db:
        assert db.execute("SELECT COUNT(*) FROM tasks WHERE title='Единственная новая задача'").fetchone()==(1,)
        assert db.execute("SELECT title,content FROM info_articles WHERE id=?",(root_article,)).fetchone()==('Исправленное название','Существующий текст')
        assert db.execute("SELECT status,user_note FROM tasks WHERE id=?",(task_id,)).fetchone()==('done','Сохранённое примечание')
        assert db.execute("PRAGMA integrity_check").fetchone()==('ok',)
    print('OK: filter continuity, account isolation, undo, discard, duplicate protection, article content, task notes, kiosk reset and mobile')


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)
        run()
