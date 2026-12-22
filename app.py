import csv
import io
import json
import random
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'market.db'
PRODUCTS = [
    ('HM-101', 'Термокружка 450 мл', 510, 1190),
    ('HM-102', 'Набор контейнеров', 710, 1390),
    ('HM-103', 'Органайзер для кухни', 340, 899),
    ('HM-104', 'Весы электронные', 780, 1190),
    ('HM-105', 'Бутылка спортивная', 280, 790),
    ('HM-106', 'Кофейник стеклянный', 980, 2190),
    ('HM-107', 'Форма для выпечки', 410, 690),
    ('HM-108', 'Набор полотенец', 490, 1290),
]


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS products(sku TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sales(
            day TEXT, market TEXT, sku TEXT REFERENCES products,
            qty INTEGER, revenue INTEGER, cost INTEGER, fee INTEGER,
            delivery INTEGER, ads INTEGER, PRIMARY KEY(day,market,sku));
    """)
    if db.execute('SELECT 1 FROM sales LIMIT 1').fetchone():
        return
    rng = random.Random(17)
    today = date.today()
    with db:
        for sku, name, cost, price in PRODUCTS:
            db.execute('INSERT OR IGNORE INTO products VALUES (?,?)', (sku, name))
            for i in range(90):
                for market, rate in [('Ozon', 18), ('Wildberries', 21)]:
                    qty = rng.randint(2, 22) + (90-i)//12
                    revenue = qty * (price - rng.randrange(80))
                    db.execute('INSERT INTO sales VALUES (?,?,?,?,?,?,?,?,?)', (
                        (today-timedelta(days=i)).isoformat(), market, sku, qty,
                        revenue, cost*qty, revenue*rate//100,
                        qty*rng.randint(60, 130), revenue*rng.randint(3, 12)//100))


def report(db, params):
    first, last = db.execute('SELECT min(day), max(day) FROM sales').fetchone()
    end = date.fromisoformat(params.get('end', last))
    start = date.fromisoformat(params['start']) if params.get('start') else end-timedelta(days=29)
    market = params.get('market', '')
    if start > end or market not in ('', 'Ozon', 'Wildberries'):
        raise ValueError
    rows = db.execute("""
        SELECT day, sku, name, qty, revenue, cost, fee, delivery, ads,
               revenue-cost-fee-delivery-ads AS profit
        FROM sales JOIN products USING(sku)
        WHERE day BETWEEN ? AND ? AND (?='' OR market=?)
        ORDER BY day, sku
    """, (start.isoformat(), end.isoformat(), market, market))
    products, days, total = {}, {}, {}
    for row in rows:
        item = products.setdefault(row['sku'], dict(sku=row['sku'], name=row['name']))
        day = days.setdefault(row['day'], {})
        for group in (item, day, total):
            for key in row.keys()[3:]:
                group[key] = group.get(key, 0) + row[key]
    for group in [total, *products.values()]:
        group['margin'] = round(group['profit']*100/group['revenue'], 2) if group.get('revenue') else None
    return dict(first=first, last=last, start=str(start), end=str(end), total=total,
                days=days, products=sorted(products.values(), key=lambda p: -p['profit']))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == '/':
            body = (ROOT/'index.html').read_bytes()
            mime = 'text/html'
        elif url.path in ('/api/report', '/report.csv'):
            try:
                with closing(sqlite3.connect(DB)) as db:
                    db.row_factory = sqlite3.Row
                    data = report(db, dict((k,v[0]) for k,v in parse_qs(url.query).items()))
            except ValueError:
                return self.send_error(400, 'Invalid period or marketplace')
            if url.path.endswith('.csv'):
                out = io.StringIO()
                writer = csv.writer(out, delimiter=';')
                writer.writerow(['SKU','Товар','Штук','Выручка','Себестоимость','Комиссия',
                                 'Логистика','Реклама','Прибыль','Маржа %'])
                for p in data['products']:
                    writer.writerow([p[k] for k in 'sku name qty revenue cost fee delivery ads profit'.split()]
                                    + [str(p['margin']).replace('.', ',') if p['margin'] is not None else ''])
                body, mime = out.getvalue().encode('utf-8-sig'), 'text/csv'
            else:
                body, mime = json.dumps(data).encode(), 'application/json'
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', mime+'; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    with closing(sqlite3.connect(DB)) as connection:
        initialize(connection)
    server = ThreadingHTTPServer(('127.0.0.1', 8080), Handler)
    print('http://127.0.0.1:8080', flush=True)
    server.serve_forever()
