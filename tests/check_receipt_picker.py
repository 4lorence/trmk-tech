"""Поиск изделий в общей форме приёмки. Временная база и локальный Chromium."""
import os

from playwright.sync_api import expect, sync_playwright
from check_print_receiving import SECTION, finish, login, prepare
from check_print_stock_browser import run_browser


def exercise(base):
    db = prepare()
    with db:
        db.executemany("""INSERT INTO print_models(title,category,material,tags,notes,updated)
                          VALUES(?,'Корпус',?,'','','now')""",
                       [('Держатель', 'PLA'), ('Держатель', 'PETG'), ('Съёмная крышка', 'ABS'),
                        ('Панель ' + 'А' * 110, '')] + [('Опора '+str(i), '') for i in range(20)])
    job = finish(db, 101, 'Plate 1', printer=2)
    admin = login('admin', base)
    errors = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))

        def open_page(width, height, theme, farm=False):
            ctx = browser.new_context(viewport=dict(width=width, height=height),
                                      is_mobile=width<800, has_touch=width<800)
            ctx.add_cookies([dict(name='session', value=admin.cookies['session'], url=base)])
            p = ctx.new_page()
            p.set_default_timeout(10000)
            p.on('pageerror', lambda e: errors.append(str(e)))
            p.goto(base+('/printers' if farm else SECTION+'&job='+str(job)))
            if farm:
                p.click('#farmPending')
            p.wait_for_selector('#receipt[open]')
            p.evaluate('theme=>document.documentElement.dataset.theme=theme', theme)
            return p

        def fits(p):
            # Список на одной вертикали с полем, внутри формы, вне шапки и подвала.
            assert p.evaluate("""() => {
              const input=document.querySelector('.model-input[aria-expanded=true]');
              const list=document.getElementById('receiptOptions'), box=list.getBoundingClientRect();
              const field=input.getBoundingClientRect();
              const area=document.querySelector('.receipt-scroll').getBoundingClientRect();
              return !input.list && Math.abs(box.left-field.left)<1 && Math.abs(box.width-field.width)<1 &&
                (box.bottom<=field.top || box.top>=field.bottom) && box.height>=42 &&
                box.top>=area.top && box.bottom<=area.bottom && list.scrollWidth<=list.clientWidth &&
                getComputedStyle(list).backgroundColor===getComputedStyle(input.closest('dialog')).backgroundColor;
            }""")

        for width, height, theme in [(320, 590, 'light'), (390, 844, 'dark'), (740, 360, 'light')]:
            p = open_page(width, height, theme)
            field = p.get_by_role('combobox', name='Изделие')
            field.tap()
            expect(p.locator('#receiptOptions').get_by_role('option')).to_have_count(26)
            fits(p)
            field.fill('панель')
            fits(p)
            field.fill('СЪЕМ')
            p.locator('#receiptOptions').get_by_role('option', name='Съёмная крышка').tap()
            expect(field).to_have_value('Съёмная крышка')
            expect(p.locator('.qty')).to_be_focused()
            expect(p.locator('#receiptOptions')).to_be_hidden()
            p.context.close()

        p = open_page(1366, 768, 'light', farm=True)
        fields, qty = p.locator('.model-input'), p.locator('.qty')
        field = fields.first
        menu = p.locator('#receiptOptions')
        expect(menu).to_be_hidden()
        field.click()
        fits(p)
        field.press('ArrowUp')
        expect(p.locator('#receiptOptions [aria-selected=true]')).to_be_in_viewport()
        field.press('Escape')
        expect(menu).to_be_hidden()
        expect(p.locator('#receipt')).to_be_visible()
        field.fill('нет совпадений')
        expect(menu).to_contain_text('Ничего не найдено')
        field.press('Enter')
        assert not field.evaluate('input=>input.validity.valid')
        field.fill('№ 1')
        expect(menu.get_by_role('option')).to_have_count(1)
        expect(menu).to_contain_text('Крепление')
        field.fill('держ')
        expect(menu.get_by_role('option')).to_have_count(2)
        field.press('ArrowDown')
        field.press('ArrowDown')
        expect(field).to_have_attribute('aria-activedescendant', 'receipt-model-4')
        field.press('Enter')
        expect(field).to_have_value('Держатель · №4')
        expect(qty.first).to_be_focused()
        qty.first.fill('7')
        field.click()
        expect(menu.get_by_role('option', selected=True)).to_contain_text('PETG · №4')
        qty.first.click()
        expect(menu).to_be_hidden()

        p.click('#addLine')
        fields.last.fill('pLa №3')
        expect(menu.get_by_role('option')).to_have_count(1)
        fits(p)
        menu.get_by_role('option').click()
        expect(fields.last).to_have_value('Держатель · №3')
        expect(fields.first).to_have_value('Держатель · №4')
        qty.last.fill('2')
        field.click()
        fits(p)
        expect(menu.get_by_role('option', selected=True)).to_contain_text('PETG · №4')
        field.press('Tab')
        expect(menu).to_be_hidden()
        expect(qty.first).to_have_value('7')
        assert not db.execute("SELECT 1 FROM print_batches").fetchone()
        p.click('#accept')
        expect(p.locator('#receipt')).to_be_hidden()
        assert db.execute("SELECT model_id,qty FROM print_batches WHERE job_id=? ORDER BY model_id",
                          (job,)).fetchall() == [(3, 2), (4, 7)]
        assert not errors, errors
        browser.close()
    db.close()
    print('OK: receipt picker, themes, touch, keyboard, search, duplicate titles, separate lines and quantities')


if __name__ == '__main__':
    run_browser(exercise)
