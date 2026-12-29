"""Read-only reports of kiosk and phone issues from ТЭЧ. Archived movements remain historical facts."""
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache

from fastapi import HTTPException

from config import REPORT_TZ

# У каждого источника свой частичный индекс по дате.
KIOSK = "((operation='out' AND month_label='Киоск (планшет)') OR (operation='out' AND month_label='С телефона'))"
ISSUE = "COALESCE(issue_id,-id)"
DAY = timedelta(days=1)


def _utc(value):
    return value.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def _fold(value):
    return value.casefold().replace("ё", "е")


def _local_day(value):
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc).astimezone(REPORT_TZ).date().isoformat()


class WarehouseReport:
    def __init__(self, db, days, recipient, start_date, end_date):
        self.db = db
        self.recipient = recipient
        now = datetime.now(timezone.utc)
        today = now.astimezone(REPORT_TZ).date()
        start, end = None, today
        if start_date or end_date:
            try:
                start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
                if start > end or start.year < 2 or end.year > 9998:
                    raise ValueError
            except ValueError:
                raise HTTPException(422, 'Некорректный диапазон дат')
            days = 0
        elif days not in (0, 1, 7, 30, 90, 365):
            raise HTTPException(422, 'Некорректный период')
        elif days:
            start = today - (days - 1) * DAY

        self.days = days
        # The 24-hour option rolls. Longer periods count local calendar days incl. today.
        lower = now - DAY if days == 1 else datetime.combine(start, time.min, REPORT_TZ) if start else None
        upper = datetime.combine(end + DAY, time.min, REPORT_TZ)
        self.start = lower.astimezone(REPORT_TZ).date().isoformat() if lower else None
        self.end = end.isoformat()
        self.period = KIOSK + ' AND created_at < :upper'
        self.params = {'upper': _utc(upper), 'person': recipient}
        if lower:
            self.period += ' AND created_at >= :lower'
            self.params['lower'] = _utc(lower)
        self.source = " FROM tech_warehouse_moves WHERE " + self.period
        if recipient:
            self.source += ' AND user_name=:person'

    def rows(self, sql, **params):
        return [dict(row) for row in self.db.execute(sql, {**self.params, **params})]

    def summary(self, include_items):
        # A single read snapshot avoids inconsistent counters during a simultaneous issue.
        if not self.db.in_transaction:
            self.db.execute('BEGIN')
        self.db.create_function('report_day', 1, lru_cache(maxsize=256)(_local_day))
        recipients = self.rows(f"""SELECT user_name AS recipient, COUNT(DISTINCT {ISSUE}) AS issues,
            COUNT(*) AS lines, MAX(created_at) AS last_issue, SUM(issue_id IS NULL) AS ungrouped
            {self.source} GROUP BY user_name ORDER BY issues DESC,user_name""")
        names = ([r['user_name'] for r in self.rows(
            "SELECT DISTINCT user_name FROM tech_warehouse_moves WHERE " + self.period)]
            if self.recipient else [r['recipient'] for r in recipients])
        summary = {k: sum(row[k] for row in recipients) for k in ('issues', 'lines', 'ungrouped')}
        summary['recipients'] = len(recipients)
        quantities = self.rows(f"""SELECT user_name AS recipient,unit,ROUND(SUM(qty),2) AS quantity
            {self.source} GROUP BY user_name,unit ORDER BY user_name,unit""")
        totals = {}
        for row in quantities:
            unit = row['unit']
            totals[unit] = totals.get(unit, 0) + row['quantity']
        daily = self.rows(f"""SELECT report_day(created_at) AS day,COUNT(DISTINCT {ISSUE}) AS issues
            {self.source} GROUP BY day ORDER BY day""")
        if include_items:
            result = self.items('', 1, 100)
            count = result['total']
        else:
            count = self.rows(f'''SELECT COUNT(*) AS n FROM (
                SELECT 1 {self.source} GROUP BY name,category,unit)''')[0]['n']
        return dict(days=self.days, recipient=self.recipient, summary=summary, recipients=recipients,
                    names=names, unique_items=count, recipient_units=quantities,
                    units=[dict(unit=k,quantity=round(v,2)) for k,v in totals.items()],
                    items=result['items'] if include_items else [], daily=daily,
                    start=self.start or (daily[0]['day'] if daily else self.end), end=self.end,
                    categories=self.rows(f"""SELECT category,unit,ROUND(SUM(qty),2) AS quantity
                        {self.source} GROUP BY category,unit ORDER BY category,unit"""))

    def items(self, q, page, size):
        if not 1 <= page <= 100000 or size not in (20, 50, 100):
            raise HTTPException(422, 'Некорректная страница или размер')
        term = _fold(q.strip())
        self.db.create_function('report_fold', 1, _fold)
        # Match the entire set of distinct positions before pagination.
        having = " HAVING instr(report_fold(name || ' ' || category), :term)>0" if term else ""
        grouped = self.source + ' GROUP BY name,category,unit' + having
        rows = self.rows(f"""SELECT name,category,unit,ROUND(SUM(qty),2) AS quantity,
            COUNT(DISTINCT {ISSUE}) AS issues,COUNT(*) OVER() AS total {grouped}
            ORDER BY issues DESC,name,category,unit LIMIT :size OFFSET :offset""",
            term=term,size=size,offset=(page-1)*size)
        total = rows[0]['total'] if rows else 0
        if not rows and page > 1:
            total = self.rows(f'SELECT COUNT(*) AS n FROM (SELECT name,category {grouped})',term=term)[0]['n']
        for row in rows:
            del row['total']
        return dict(items=rows,total=total,page=page,more=page*size<total)

    def history(self, page):
        if not 1 <= page <= 100000:
            raise HTTPException(422, "Некорректная страница")
        # Page the baskets first. Join the lines of the first twenty in one query.
        rows = self.rows(f"""WITH groups AS (
            SELECT {ISSUE} AS issue, user_name AS recipient, MAX(created_at) AS stamp, COUNT(*) AS lines
            {self.source} GROUP BY issue,user_name ORDER BY stamp DESC,issue DESC,recipient LIMIT 21 OFFSET :offset
        ), selected AS (
            SELECT *, (SELECT COUNT(*) FROM groups)>20 AS more FROM groups
            ORDER BY stamp DESC,issue DESC,recipient LIMIT 20
        )
        SELECT g.*,name,category,unit,qty FROM selected g JOIN tech_warehouse_moves
            ON {ISSUE}=g.issue AND user_name=g.recipient
        WHERE {self.period} ORDER BY stamp DESC,g.issue DESC,g.recipient,id""",offset=(page-1)*20)
        result = {}
        for row in rows:
            key = row['issue'], row['recipient']
            if key not in result:
                result[key] = dict(issue=key[0],recipient=key[1],date=row['stamp'],lines=row['lines'],items=[])
            result[key]['items'].append({k:row[k] for k in ('name','category','unit','qty')})
        return dict(items=list(result.values()),more=bool(rows and rows[0]['more']),page=page)
