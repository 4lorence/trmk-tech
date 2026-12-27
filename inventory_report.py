"""Ведомости строятся по сохранённому снимку, без обращения к текущим остаткам."""

import io
import json
from collections import Counter
from html import escape

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from inventory import sort_key, key, read_draft, coverage
from stock_config import TECH

HEADERS = (
    "Наименование",
    "Раздел",
    "Ед.",
    "По учёту",
    "По факту",
    "Разница",
    "Результат",
)
STATES = ("Добавлено", "Удалено", "Изменено", "Без изменений")


def statement(record, draft=False):
    data = read_draft(record["payload"]) if draft else json.loads(record["payload"])
    kind, verified, total = coverage(data)
    checked = set(data.get("checked", []))
    pending = set(data.get("review", []))
    before, after = data["base"], data["items"]
    rows = []
    for i in dict.fromkeys([*before, *after]):
        a, b = before.get(i), after.get(i)
        r = b or a
        start = a["balance"] if a else 0
        end = b["balance"] if b else 0
        same_unit = not (a and b and a["unit"] != b["unit"])
        delta = round(end - start, 2) if same_unit else None
        status = (
            "Добавлено"
            if not a
            else "Удалено"
            if not b
            else "Изменено"
            if key(a) != key(b) or start != end
            else "Без изменений"
        )

        def field(k):
            if a and b and a[k] != b[k]:
                return f"{a[k]} → {b[k]}"
            return r[k]

        row = (field("name"), field("category"), field("unit"), start, end, delta, status)
        if draft or kind == "partial":
            check = ("Удалено" if not b else "Перепроверить" if i in pending else
                     "Проверено" if i in checked else "Не проверено")
            row += (check,)
        rows.append(row)
    rows.sort(key=lambda row: sort_key(row[0].split(" → ")[-1]))
    counts = Counter(r[6] for r in rows)
    stats = [("До", len(before)), ("После", len(after))] + [
        (s, counts[s]) for s in STATES
    ]
    deltas = [r[5] for r in rows if r[6] == "Изменено" and r[5] is not None]
    stats.extend(
        [
            ("Излишек", sum(d > 0 for d in deltas)),
            ("Недостача", sum(d < 0 for d in deltas)),
        ]
    )
    author = (
        data.get("author") or record["username"] or f"Пользователь №{record['owner']}"
    )
    if kind != "legacy":
        stats.append(("Проверено", f"{verified} из {total}"))
    if draft:
        return (f"Черновик инвентаризации №{record['id']} · Остатки не проведены",
                f"Версия {record['version']} · {author}", stats, rows)
    return (
        f"Сводная ведомость №{record['id']}" + {
            "partial": " · частичная сверка", "legacy": " · без отметок проверки",
            "empty": " · нет позиций", "full": " · полная сверка"}[kind],
        f"{record['finished']} · {author}",
        stats,
        rows,
    )


def excel(report, store=TECH, draft=False):
    title, meta, stats, rows = report
    with_check = draft or bool(rows and len(rows[0]) > len(HEADERS))
    wb = Workbook()
    ws = wb.active
    ws.title = store.title
    for line in (title, meta, "   ·   ".join(f"{k} {v}" for k, v in stats)):
        ws.append([line])
        ws.merge_cells(
            start_row=ws.max_row, end_row=ws.max_row, start_column=1, end_column=8 if with_check else 7
        )
    ws["A3"].alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[3].height = 36
    ws.append(HEADERS + (("Проверка",) if with_check else ()))
    for row in rows:
        ws.append(row)
    for line in ws:
        for cell in line:
            if isinstance(cell.value, str):
                cell.data_type = "s"
            if cell.row in (1, 4):
                cell.fill = PatternFill("solid", fgColor="193852")
                cell.font = Font(color="FFFFFF", bold=True)
            if cell.row >= 5:
                cell.alignment = Alignment(wrap_text=True, vertical="center")
    for col, w in zip("ABCDEFG", (48, 22, 14, 14, 14, 14, 22)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "D5"
    if with_check:
        ws.column_dimensions["H"].width = 22
    ws.auto_filter.ref = f"A4:{'H' if with_check else 'G'}{ws.max_row}"
    ws.print_title_rows = "1:4"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def page(report, records, current, store=TECH):
    title, meta, stats, rows = report
    columns = HEADERS + (("Проверка",) if rows and len(rows[0]) > len(HEADERS) else ())
    options = "".join(
        f'<option value="{r["id"]}" {"selected" if r["id"] == current else ""}>№{r["id"]} · {escape(r["finished"])}</option>'
        for r in records
    )
    metrics = "".join(f"<div>{k}<b>{v}</b></div>" for k, v in stats)
    lines = []
    for row in rows:
        cells = []
        for i, v in enumerate(row):
            value = "—" if v is None else str(v)
            if isinstance(v, (int, float)):
                value = (
                    format(v, "+.2f" if i == 5 and v else ".2f")
                    .rstrip("0")
                    .rstrip(".")
                    .replace(".", ",")
                )
            cells.append(f"<td>{escape(value)}</td>")
        lines.append(
            '<tr class="'
            + ("same" if row[6] == STATES[-1] else "changed")
            + '">'
            + "".join(cells)
            + "</tr>"
        )
    return f"""<!doctype html><html lang="ru"><meta charset="utf-8">
<script defer src="/static/js/activity.js?v=47"></script>
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} · {store.title}</title>
<style>
body{{font:15px system-ui;color:#183149;background:#f4f7fa;margin:3vw auto;padding:0 16px;max-width:1180px}}
nav,.metrics{{display:flex;flex-wrap:wrap;gap:10px;align-items:center}}
a,button,select{{color:#114c72;text-decoration:none;background:white;border:1px solid #ccd9e5;padding:10px;border-radius:8px;font:inherit;cursor:pointer}}
h1{{font-size:clamp(22px,4vw,32px);margin-bottom:6px}}
.metrics div{{background:white;padding:13px;border-radius:10px;flex:1;min-width:106px;white-space:nowrap}}
b{{display:block;font-size:23px;margin-top:6px}}
.wrap{{overflow:auto;margin:12px 0}}table{{border-collapse:collapse;width:100%;background:white}}
th,td{{padding:11px;text-align:left;border-bottom:1px solid #dae2eb;overflow-wrap:anywhere;min-width:70px}}
th{{background:#193852;color:white}}td:first-child{{min-width:170px}}
.changed td:last-child{{font-weight:650;color:#075d58}}.diff .same{{display:none}}
small{{display:block;margin:12px 0}}footer{{margin-top:42px}}
@page{{size:A4 landscape;margin:12mm}}
@media print{{nav,label{{display:none}}body{{background:white;font-size:10pt;padding:0;margin:0}}.wrap{{overflow:visible}}th,td{{color:black;background:white;min-width:0;padding:5px}}tr,footer{{break-inside:avoid}}}}
</style>
<nav><a href="{store.path}?tab=moves">← История движений</a>
<select aria-label="Выбрать ведомость" onchange="location.search='?number='+this.value">{options}</select>
<a href="?number={current}&xlsx=true">Скачать Excel</a><button onclick="window.print()">Печать / PDF</button></nav>
<h1>{title}</h1><p>{store.title} · {escape(meta)}</p><section class="metrics">{metrics}</section>
<p><label><input type="checkbox" id="changes"> Только изменения</label> <span id="shown">Все строки · {len(rows)}</span></p>
<div class="wrap"><table><thead><tr>{"".join("<th>" + v + "</th>" for v in columns)}</tr></thead><tbody>{"".join(lines)}</tbody></table></div>
<small>У непроверенных позиций указан остаток по учёту. Излишек и недостача указаны в позициях из числа изменённых. Стрелка показывает прежнее и новое значение. При смене единицы разница не рассчитывается. Итоги и Excel охватывают всю ведомость.</small>
<footer>Ответственный ____________________　 Проверил ____________________</footer>
<script>
document.getElementById('changes').onchange=function(){{
 document.body.classList.toggle('diff',this.checked);
 document.getElementById('shown').textContent=this.checked?'Изменённые строки · '+document.querySelectorAll('.changed').length:'Все строки · {len(rows)}';
}};
</script></html>"""
